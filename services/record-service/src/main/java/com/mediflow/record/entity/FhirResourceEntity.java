package com.mediflow.record.entity;

import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

import java.time.Instant;

/**
 * 存储的 FHIR 资源（Condition / Observation / MedicationRequest）。
 * 设计：完整资源 JSON 存在 resource_json；同时把常用查询字段（编码、数值、时间）拆成列，
 * 这样既保留了标准格式，又能高效做"某患者某指标的时间序列"查询（第 5 步风险预测要用）。
 */
@Entity
@Table(name = "fhir_resource", indexes = {
        @Index(name = "idx_fhir_patient_time", columnList = "patient_id,effective_at"),
        @Index(name = "idx_fhir_patient_code", columnList = "patient_id,code"),
        @Index(name = "idx_fhir_record", columnList = "record_id")})
@Getter
@Setter
@NoArgsConstructor
public class FhirResourceEntity {

    /** FHIR 逻辑 ID（UUID 字符串，由 extractor 确定性生成，所以重复处理是幂等的） */
    @Id
    @Column(length = 64)
    private String id;

    @Column(name = "resource_type", nullable = false, length = 30)
    private String resourceType;

    @Column(name = "patient_id", nullable = false)
    private Long patientId;

    @Column(name = "record_id", nullable = false)
    private Long recordId;

    /** 分类：symptom / diagnosis / medication / vital-signs / laboratory / exam */
    @Column(length = 30)
    private String category;

    /** 标准编码（LOINC / ICD-10），没有映射到则为空 */
    @Column(length = 50)
    private String code;

    @Column(name = "code_system", length = 100)
    private String codeSystem;

    /** 展示名称（原文名称，用药则包含剂量） */
    @Column(nullable = false, length = 200)
    private String display;

    @Column(name = "effective_at", nullable = false)
    private Instant effectiveAt;

    /** Observation 的数值（已换算为规范单位） */
    @Column(name = "value_number")
    private Double valueNumber;

    @Column(length = 30)
    private String unit;

    @Column(name = "resource_json", nullable = false, columnDefinition = "text")
    private String resourceJson;
}