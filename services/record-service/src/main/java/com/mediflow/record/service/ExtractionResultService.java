package com.mediflow.record.service;

import ca.uhn.fhir.context.FhirContext;
import ca.uhn.fhir.parser.DataFormatException;
import ca.uhn.fhir.parser.IParser;
import ca.uhn.fhir.parser.StrictErrorHandler;
import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.mediflow.record.Topics;
import com.mediflow.record.entity.FhirResourceEntity;
import com.mediflow.record.entity.MedicalRecord;
import com.mediflow.record.entity.OutboxEvent;
import com.mediflow.record.entity.RecordStatus;
import com.mediflow.record.exception.PermanentProcessingException;
import com.mediflow.record.repository.FhirResourceRepository;
import com.mediflow.record.repository.MedicalRecordRepository;
import com.mediflow.record.repository.OutboxEventRepository;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.CodeableConcept;
import org.hl7.fhir.r4.model.Coding;
import org.hl7.fhir.r4.model.Condition;
import org.hl7.fhir.r4.model.MedicationRequest;
import org.hl7.fhir.r4.model.Observation;
import org.hl7.fhir.r4.model.Quantity;
import org.hl7.fhir.r4.model.Resource;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Instant;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 处理抽取结果：严格解析 FHIR Bundle → 校验 → 入库 → 标记 PROCESSED → 通过发件箱发布 fhir.updated。
 * 整个 applyExtracted 在一个事务内：任何一步失败都会整体回滚，不会留下半截数据。
 */
@Service
public class ExtractionResultService {

    private static final Logger log = LoggerFactory.getLogger(ExtractionResultService.class);

    private final MedicalRecordRepository recordRepo;
    private final FhirResourceRepository resourceRepo;
    private final OutboxEventRepository outboxRepo;
    private final FhirContext fhir;
    private final ObjectMapper mapper;

    public ExtractionResultService(MedicalRecordRepository recordRepo, FhirResourceRepository resourceRepo,
                                   OutboxEventRepository outboxRepo, FhirContext fhir, ObjectMapper mapper) {
        this.recordRepo = recordRepo;
        this.resourceRepo = resourceRepo;
        this.outboxRepo = outboxRepo;
        this.fhir = fhir;
        this.mapper = mapper;
    }

    /**
     * 应用一条 record.extracted 事件。
     * 幂等：已 PROCESSED 的直接跳过；重放时先清掉该病历旧资源再写入。
     * 数据非法时抛 PermanentProcessingException（由监听器标记 FAILED）。
     */
    @Transactional
    public void applyExtracted(JsonNode event) {
        long recordId = event.path("recordId").asLong(0);
        MedicalRecord rec = recordRepo.findById(recordId).orElse(null);
        if (rec == null) {
            log.warn("收到未知病历 {} 的抽取结果，已忽略", recordId);
            return;
        }
        if (rec.getStatus() == RecordStatus.PROCESSED) {
            log.info("病历 {} 已处理过，幂等跳过", recordId);
            return;
        }

        JsonNode bundleNode = event.get("bundle");
        if (bundleNode == null || bundleNode.isNull()) {
            throw new PermanentProcessingException("消息缺少 bundle");
        }

        // ① HAPI 严格解析：出现未知字段/非法结构直接抛异常（默认宽松模式会静默忽略，容易掩盖问题）
        Bundle bundle;
        try {
            IParser parser = fhir.newJsonParser();
            parser.setParserErrorHandler(new StrictErrorHandler());
            bundle = parser.parseResource(Bundle.class, mapper.writeValueAsString(bundleNode));
        } catch (DataFormatException | JsonProcessingException e) {
            throw new PermanentProcessingException("FHIR 解析失败：" + e.getMessage());
        }

        // ② 逐个资源校验并入库（先清旧数据，保证与本次抽取结果一致）
        resourceRepo.purgeByRecordId(recordId);
        List<String> observationCodes = new ArrayList<>();
        int count = 0;
        for (Bundle.BundleEntryComponent entry : bundle.getEntry()) {
            FhirResourceEntity e = toEntity(entry.getResource(), rec);
            if (e == null) {
                continue;     // 不支持的资源类型，忽略
            }
            resourceRepo.save(e);
            count++;
            if ("Observation".equals(e.getResourceType()) && e.getCode() != null) {
                observationCodes.add(e.getCode());
            }
        }

        // ③ 更新状态，并在同一事务里写发件箱事件（供风险预测服务消费）
        rec.setStatus(RecordStatus.PROCESSED);
        rec.setFailureReason(null);
        rec.setProcessedAt(Instant.now());
        recordRepo.save(rec);

        Map<String, Object> out = new LinkedHashMap<>();
        out.put("patientId", rec.getPatientId());
        out.put("recordId", rec.getId());
        out.put("observationCodes", observationCodes);
        out.put("resourceCount", count);
        try {
            outboxRepo.save(OutboxEvent.of(Topics.FHIR_UPDATED, String.valueOf(rec.getPatientId()),
                    mapper.writeValueAsString(out)));
        } catch (JsonProcessingException e) {
            throw new IllegalStateException("事件序列化失败", e);
        }
        log.info("病历 {} 处理完成，入库 {} 个 FHIR 资源", recordId, count);
    }

    /** 标记失败（只有 PENDING 状态才会改，不会覆盖已成功的结果）。独立事务。 */
    @Transactional
    public void markFailed(long recordId, String reason) {
        recordRepo.findById(recordId).ifPresent(r -> {
            if (r.getStatus() == RecordStatus.PENDING) {
                r.setStatus(RecordStatus.FAILED);
                r.setFailureReason(reason == null ? "未知原因" : reason.substring(0, Math.min(reason.length(), 500)));
                r.setProcessedAt(Instant.now());
                recordRepo.save(r);
                log.warn("病历 {} 标记为 FAILED：{}", recordId, r.getFailureReason());
            }
        });
    }

    // ------------------------------------------------------------ 资源 → 实体
    /** 把一个 FHIR 资源转成存储实体；不支持的类型返回 null；数据非法抛 PermanentProcessingException */
    private FhirResourceEntity toEntity(Resource res, MedicalRecord rec) {
        String id = res.getIdElement().getIdPart();
        if (id == null || id.isBlank()) {
            throw new PermanentProcessingException("资源缺少 id");
        }
        String expectedSubject = "Patient/" + rec.getPatientId();

        FhirResourceEntity e = new FhirResourceEntity();
        e.setId(id);
        e.setPatientId(rec.getPatientId());
        e.setRecordId(rec.getId());
        e.setEffectiveAt(rec.getRecordedAt());      // 默认用病历时间，Observation 有自己的时间则覆盖

        if (res instanceof Condition c) {
            checkSubject(c.getSubject().getReference(), expectedSubject);
            e.setResourceType("Condition");
            e.setCategory(c.getCategoryFirstRep().getCodingFirstRep().getCode());
            fillCode(e, c.getCode());
        } else if (res instanceof Observation o) {
            checkSubject(o.getSubject().getReference(), expectedSubject);
            e.setResourceType("Observation");
            e.setCategory(o.getCategoryFirstRep().getCodingFirstRep().getCode());
            fillCode(e, o.getCode());
            if (o.hasEffectiveDateTimeType() && o.getEffectiveDateTimeType().getValue() != null) {
                e.setEffectiveAt(o.getEffectiveDateTimeType().getValue().toInstant());
            }
            if (o.hasValueQuantity() && o.getValueQuantity().hasValue()) {
                Quantity q = o.getValueQuantity();
                e.setValueNumber(q.getValue().doubleValue());
                e.setUnit(q.getCode() != null ? q.getCode() : q.getUnit());
            }
        } else if (res instanceof MedicationRequest m) {
            checkSubject(m.getSubject().getReference(), expectedSubject);
            e.setResourceType("MedicationRequest");
            e.setCategory("medication");
            String name = m.hasMedicationCodeableConcept() ? m.getMedicationCodeableConcept().getText() : null;
            String dose = m.hasDosageInstruction() ? m.getDosageInstructionFirstRep().getText() : null;
            String display = (name == null ? "(未命名药物)" : name) + (dose == null || dose.isBlank() ? "" : " " + dose);
            e.setDisplay(truncate(display, 200));
        } else {
            return null;
        }
        // 重新序列化（规范化）后存储，而不是原样存消息里的 JSON
        e.setResourceJson(fhir.newJsonParser().encodeResourceToString(res));
        return e;
    }

    /** 关键校验：资源必须属于这份病历对应的患者，防止抽取服务（或被篡改的消息）把数据挂到别人名下 */
    private void checkSubject(String actual, String expected) {
        if (!expected.equals(actual)) {
            throw new PermanentProcessingException("资源 subject 不匹配：期望 " + expected + "，实际 " + actual);
        }
    }

    private void fillCode(FhirResourceEntity e, CodeableConcept cc) {
        Coding coding = cc.getCodingFirstRep();
        e.setCode(coding.getCode());
        e.setCodeSystem(coding.getSystem());
        String text = cc.hasText() ? cc.getText() : coding.getDisplay();
        e.setDisplay(truncate(text == null || text.isBlank() ? "(未命名)" : text, 200));
    }

    private String truncate(String s, int max) {
        return s.length() <= max ? s : s.substring(0, max);
    }
}