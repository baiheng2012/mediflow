package com.mediflow.record.service;

import ca.uhn.fhir.context.FhirContext;
import ca.uhn.fhir.parser.IParser;
import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.mediflow.record.Topics;
import com.mediflow.record.dto.Dtos.CreateRecordRequest;
import com.mediflow.record.dto.Dtos.RecordView;
import com.mediflow.record.dto.Dtos.TimelineItem;
import com.mediflow.record.entity.FhirResourceEntity;
import com.mediflow.record.entity.MedicalRecord;
import com.mediflow.record.entity.OutboxEvent;
import com.mediflow.record.entity.RecordStatus;
import com.mediflow.record.exception.BizException;
import com.mediflow.record.repository.FhirResourceRepository;
import com.mediflow.record.repository.MedicalRecordRepository;
import com.mediflow.record.repository.OutboxEventRepository;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.Resource;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import com.mediflow.record.dto.Dtos.LatestObservation;

import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/** 病历的创建与查询。写操作用发件箱保证"入库"和"发事件"的一致性。 */
@Service
public class RecordService {

    private final MedicalRecordRepository recordRepo;
    private final FhirResourceRepository resourceRepo;
    private final OutboxEventRepository outboxRepo;
    private final ObjectMapper mapper;
    private final FhirContext fhir;

    public RecordService(MedicalRecordRepository recordRepo, FhirResourceRepository resourceRepo,
                         OutboxEventRepository outboxRepo, ObjectMapper mapper, FhirContext fhir) {
        this.recordRepo = recordRepo;
        this.resourceRepo = resourceRepo;
        this.outboxRepo = outboxRepo;
        this.mapper = mapper;
        this.fhir = fhir;
    }

    // ------------------------------------------------------------ 权限
    /** 医生和管理员为"员工"，可访问任何患者数据 */
    public static boolean isStaff(String role) {
        return "DOCTOR".equals(role) || "ADMIN".equals(role);
    }

    public static void requireStaff(String role) {
        if (!isStaff(role)) {
            throw new BizException(HttpStatus.FORBIDDEN, "无权限：仅医生或管理员可操作");
        }
    }

    /** 患者只能访问自己的数据，员工不受限 */
    public static void checkPatientAccess(Long patientId, Long userId, String role) {
        if (isStaff(role)) {
            return;
        }
        if (!"PATIENT".equals(role) || !patientId.equals(userId)) {
            throw new BizException(HttpStatus.FORBIDDEN, "无权访问该患者的数据");
        }
    }

    // ------------------------------------------------------------ 写
    /**
     * 提交病历：同一个事务里写 medical_record(PENDING) 和 outbox_event(record.created)。
     * 请求立即返回（202），抽取在后台异步完成。
     * TODO（后续改进）：校验 patientId 确实存在且角色为 PATIENT（需要调用 user-service）。
     */
    @Transactional
    public MedicalRecord create(CreateRecordRequest req, Long authorId) {
        if (req.recordedAt() != null && req.recordedAt().isAfter(Instant.now().plus(1, ChronoUnit.DAYS))) {
            throw new BizException(HttpStatus.BAD_REQUEST, "recordedAt 不能是未来时间");
        }
        MedicalRecord r = new MedicalRecord();
        r.setPatientId(req.patientId());
        r.setAuthorId(authorId);
        r.setContent(req.content().trim());
        r.setRecordedAt(req.recordedAt() != null ? req.recordedAt() : Instant.now());
        r.setStatus(RecordStatus.PENDING);
        MedicalRecord saved = recordRepo.save(r);

        Map<String, Object> event = new LinkedHashMap<>();
        event.put("eventId", UUID.randomUUID().toString());
        event.put("recordId", saved.getId());
        event.put("patientId", saved.getPatientId());
        // 截断到毫秒：FHIR dateTime 和 Python 端都能稳妥解析
        event.put("recordedAt", saved.getRecordedAt().truncatedTo(ChronoUnit.MILLIS).toString());
        event.put("text", saved.getContent());
        outboxRepo.save(OutboxEvent.of(Topics.RECORD_CREATED, String.valueOf(saved.getPatientId()), toJson(event)));
        return saved;
    }

    private String toJson(Object o) {
        try {
            return mapper.writeValueAsString(o);
        } catch (JsonProcessingException e) {
            throw new IllegalStateException("事件序列化失败", e);
        }
    }

    // ------------------------------------------------------------ 读
    public static RecordView view(MedicalRecord r, List<TimelineItem> items) {
        return new RecordView(r.getId(), r.getPatientId(), r.getStatus().name(), r.getFailureReason(),
                r.getContent(), r.getRecordedAt(), r.getCreatedAt(), r.getProcessedAt(), items);
    }

    private static TimelineItem toItem(FhirResourceEntity e) {
        return new TimelineItem(e.getRecordId(), e.getResourceType(), e.getCategory(), e.getCode(),
                e.getDisplay(), e.getValueNumber(), e.getUnit(), e.getEffectiveAt());
    }

    private MedicalRecord load(Long id, Long userId, String role) {
        MedicalRecord r = recordRepo.findById(id)
                .orElseThrow(() -> new BizException(HttpStatus.NOT_FOUND, "病历不存在"));
        checkPatientAccess(r.getPatientId(), userId, role);
        return r;
    }

    /** 单份病历详情（含抽取出的结构化条目） */
    public RecordView getRecord(Long id, Long userId, String role) {
        MedicalRecord r = load(id, userId, role);
        List<TimelineItem> items = resourceRepo.findByRecordId(id).stream().map(RecordService::toItem).toList();
        return view(r, items);
    }

    /** 某份病历的 FHIR Bundle（标准格式 JSON，可交给任何支持 FHIR 的系统） */
    public String getFhirBundle(Long id, Long userId, String role) {
        load(id, userId, role);
        IParser parser = fhir.newJsonParser().setPrettyPrint(true);
        Bundle bundle = new Bundle();
        bundle.setType(Bundle.BundleType.COLLECTION);
        for (FhirResourceEntity e : resourceRepo.findByRecordId(id)) {
            Resource res = (Resource) parser.parseResource(e.getResourceJson());
            bundle.addEntry().setFullUrl("urn:uuid:" + e.getId()).setResource(res);
        }
        return parser.encodeResourceToString(bundle);
    }

    /** 某患者的病历列表（不含结构化条目） */
    public List<RecordView> listRecords(Long patientId, Long userId, String role) {
        checkPatientAccess(patientId, userId, role);
        return recordRepo.findByPatientIdOrderByRecordedAtDesc(patientId).stream()
                .map(r -> view(r, List.of())).toList();
    }

    /** 某患者的健康时间线（跨病历，按时间倒序） */
    public List<TimelineItem> timeline(Long patientId, Long userId, String role) {
        checkPatientAccess(patientId, userId, role);
        return resourceRepo.findByPatientIdOrderByEffectiveAtDesc(patientId).stream()
                .map(RecordService::toItem).toList();
    }

    /** 某患者某指标（LOINC 编码）的时间序列，按时间正序 */
    public List<TimelineItem> observations(Long patientId, String code, Long userId, String role) {
        checkPatientAccess(patientId, userId, role);
        return resourceRepo.findByPatientIdAndCodeOrderByEffectiveAtAsc(patientId, code).stream()
                .map(RecordService::toItem).toList();
    }

    /**
     * 某患者每个指标（按 LOINC 编码）的最新值。
     * 因为结果按时间倒序，putIfAbsent 保留的就是每个编码最先出现的（最新的）一条。
     * 注意：会读取该患者全部 Observation；数据量大了需要改成数据库层的 DISTINCT ON 查询。
     */
    public Map<String, LatestObservation> latestObservations(Long patientId) {
        Map<String, LatestObservation> out = new LinkedHashMap<>();
        for (FhirResourceEntity e : resourceRepo
                .findByPatientIdAndResourceTypeOrderByEffectiveAtDescRecordIdDesc(patientId, "Observation")) {
            if (e.getCode() == null || e.getValueNumber() == null) {
                continue;   // 没有标准编码或没有数值的不参与预测
            }
            out.putIfAbsent(e.getCode(), new LatestObservation(e.getValueNumber(), e.getUnit(), e.getEffectiveAt()));
        }
        return out;
    }


}