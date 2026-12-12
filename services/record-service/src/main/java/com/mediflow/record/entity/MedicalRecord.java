package com.mediflow.record.entity;

import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

import java.time.Instant;

/** 原始病历（非结构化文本）。结构化结果存在 fhir_resource 表。 */
@Entity
@Table(name = "medical_record",
        indexes = @Index(name = "idx_record_patient", columnList = "patient_id"))
@Getter
@Setter
@NoArgsConstructor
public class MedicalRecord {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "patient_id", nullable = false)
    private Long patientId;

    /** 录入病历的医生（来自网关注入的 X-User-Id） */
    @Column(name = "author_id", nullable = false)
    private Long authorId;

    /** 病历原文（不用 text 作列名，避免与 SQL 类型名混淆） */
    @Column(name = "content", nullable = false, columnDefinition = "text")
    private String content;

    /** 病历对应的就诊时间；补录历史病历时可由医生指定，时间线按它排序 */
    @Column(name = "recorded_at", nullable = false)
    private Instant recordedAt;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private RecordStatus status;

    @Column(name = "failure_reason", length = 500)
    private String failureReason;

    @Column(name = "created_at", nullable = false)
    private Instant createdAt;

    @Column(name = "processed_at")
    private Instant processedAt;

    @PrePersist
    void onCreate() {
        if (createdAt == null) {
            createdAt = Instant.now();
        }
    }
}