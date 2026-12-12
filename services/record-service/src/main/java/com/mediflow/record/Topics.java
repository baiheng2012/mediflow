package com.mediflow.record;

/** Kafka topic 名称常量（与 Python 端 app/config.py 保持一致） */
public final class Topics {
    private Topics() {}

    /** 新病历（record-service → extractor） */
    public static final String RECORD_CREATED = "record.created";
    /** 抽取结果，含 FHIR Bundle（extractor → record-service） */
    public static final String RECORD_EXTRACTED = "record.extracted";
    /** 抽取多次失败的死信（extractor → record-service） */
    public static final String RECORD_CREATED_DLQ = "record.created.dlq";
    /** FHIR 数据已更新（record-service → 风险预测服务，第 5 步） */
    public static final String FHIR_UPDATED = "fhir.updated";
}