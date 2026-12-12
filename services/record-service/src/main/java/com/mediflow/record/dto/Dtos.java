package com.mediflow.record.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

import java.time.Instant;
import java.util.List;

public final class Dtos {
    private Dtos() {}

    /** 提交病历请求。recordedAt 可选：补录历史病历时指定就诊时间，不传则为当前时间 */
    public record CreateRecordRequest(
            @NotNull Long patientId,
            @NotBlank @Size(max = 5000) String content,
            Instant recordedAt) {}

    /** 时间线/资源条目（Condition、Observation、MedicationRequest 统一展示） */
    public record TimelineItem(
            Long recordId, String resourceType, String category, String code,
            String display, Double value, String unit, Instant effectiveAt) {}

    /** 病历视图：状态 + 原文 + 抽取出的结构化条目 */
    public record RecordView(
            Long id, Long patientId, String status, String failureReason, String content,
            Instant recordedAt, Instant createdAt, Instant processedAt, List<TimelineItem> items) {}

    /** 某指标的最新值（供风险预测服务使用） */
    public record LatestObservation(Double value, String unit, Instant effectiveAt) {}
}