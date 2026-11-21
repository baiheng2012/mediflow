package com.mediflow.appointment.entity;

import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

import java.time.LocalDate;

/**
 * 排班/号源实体：对应表 schedule。
 * 一行 = 某位医生在某天某时段的一批号源。
 * 例：内科 张医生 2026-11-20 上午，总号数 10，剩余 7。
 */
@Entity
@Table(name = "schedule")
@Getter
@Setter
@NoArgsConstructor
public class Schedule {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)   // 主键自增
    private Long id;

    @Column(name = "doctor_name", nullable = false, length = 50)
    private String doctorName;

    @Column(name = "department", nullable = false, length = 50)
    private String department;        // 科室，分诊 Agent 推荐科室后会按它查询

    @Column(name = "schedule_date", nullable = false)
    private LocalDate scheduleDate;

    @Column(name = "time_slot", nullable = false, length = 20)
    private String timeSlot;          // 时段，如 "上午" / "下午"

    @Column(name = "total_quota", nullable = false)
    private Integer totalQuota;       // 总号数

    @Column(name = "remaining_quota", nullable = false)
    private Integer remainingQuota;   // 剩余号数（数据库侧的最终准确值）
}