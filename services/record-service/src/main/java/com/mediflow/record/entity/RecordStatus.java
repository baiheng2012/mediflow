package com.mediflow.record.entity;

/** 病历处理状态：待处理 → 已处理 / 失败 */
public enum RecordStatus {
    PENDING,
    PROCESSED,
    FAILED
}