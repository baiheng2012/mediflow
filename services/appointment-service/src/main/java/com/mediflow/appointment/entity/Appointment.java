package com.mediflow.appointment.entity;

import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

import java.time.LocalDateTime;

/**
 * 预约记录实体：对应表 appointment。
 * 唯一约束 (schedule_id, patient_id)：数据库层面保证同一患者对同一号源只有一条记录，
 * 是 Redis 判重之外的最后一道防线。
 * 取消后再次预约，复用同一行（把状态改回 BOOKED），所以不会违反唯一约束。
 */
@Entity
@Table(name = "appointment",
        uniqueConstraints = @UniqueConstraint(name = "uk_schedule_patient",
                columnNames = {"schedule_id", "patient_id"}))
@Getter
@Setter
@NoArgsConstructor
public class Appointment {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "schedule_id", nullable = false)
    private Long scheduleId;          // 微服务风格：只存 ID，不做 JPA 关联映射，便于以后拆库

    @Column(name = "patient_id", nullable = false)
    private Long patientId;

    @Enumerated(EnumType.STRING)      // 以字符串存库，可读性好，不怕枚举顺序变化
    @Column(name = "status", nullable = false, length = 20)
    private AppointmentStatus status;

    @Column(name = "created_at", nullable = false)
    private LocalDateTime createdAt;

    /** 首次保存前自动填充创建时间 */
    @PrePersist
    void onCreate() {
        if (createdAt == null) {
            createdAt = LocalDateTime.now();
        }
    }
}