package com.mediflow.record.messaging;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.mediflow.record.Topics;
import com.mediflow.record.exception.PermanentProcessingException;
import com.mediflow.record.service.ExtractionResultService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.stereotype.Component;

/**
 * Kafka 消费者。注意：本类故意不加 @Transactional——
 * 业务事务在 ExtractionResultService 里；永久错误导致回滚后，这里再用新事务标记 FAILED。
 */
@Component
public class RecordEventListener {

    private static final Logger log = LoggerFactory.getLogger(RecordEventListener.class);

    private final ExtractionResultService service;
    private final ObjectMapper mapper;

    public RecordEventListener(ExtractionResultService service, ObjectMapper mapper) {
        this.service = service;
        this.mapper = mapper;
    }

    /**
     * 抽取成功的结果。
     * 永久错误（数据非法）→ 标记 FAILED，不重试；
     * 其他异常（如数据库暂时不可用）→ 向上抛出，由 DefaultErrorHandler 重试 3 次，仍失败进 record.extracted.DLT。
     */
    @KafkaListener(topics = Topics.RECORD_EXTRACTED)
    public void onExtracted(String message) {
        JsonNode event = parse(message);
        if (event == null) {
            return;
        }
        try {
            service.applyExtracted(event);
        } catch (PermanentProcessingException e) {
            log.error("病历抽取结果非法：{}", e.getMessage());
            service.markFailed(event.path("recordId").asLong(0), e.getMessage());
        }
    }

    /** 抽取服务重试耗尽后的死信：标记对应病历为 FAILED，让医生知道需要人工处理 */
    @KafkaListener(topics = Topics.RECORD_CREATED_DLQ)
    public void onDeadLetter(String message) {
        JsonNode event = parse(message);
        if (event == null) {
            return;
        }
        long recordId = event.path("original").path("recordId").asLong(0);
        service.markFailed(recordId, "自动抽取失败：" + event.path("error").asText("未知原因"));
    }

    /** 解析 JSON；格式错误的消息无法识别病历，记录后丢弃（不重试，重试也没用） */
    private JsonNode parse(String message) {
        try {
            return mapper.readTree(message);
        } catch (JsonProcessingException e) {
            log.error("收到非法 JSON 消息，已丢弃");
            return null;
        }
    }
}