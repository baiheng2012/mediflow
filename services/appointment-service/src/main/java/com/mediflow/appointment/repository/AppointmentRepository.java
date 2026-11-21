package com.mediflow.appointment.repository;

import com.mediflow.appointment.entity.Appointment;
import com.mediflow.appointment.entity.AppointmentStatus;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.Optional;

public interface AppointmentRepository extends JpaRepository<Appointment, Long> {

    /** 查某患者对某号源是否已有记录（含已取消的） */
    Optional<Appointment> findByScheduleIdAndPatientId(Long scheduleId, Long patientId);

    /** 查某患者的全部预约，按创建时间倒序 */
    List<Appointment> findByPatientIdOrderByCreatedAtDesc(Long patientId);

    /** 查某号源下指定状态的预约（Redis 预热时用，加载已预约患者集合） */
    List<Appointment> findByScheduleIdAndStatus(Long scheduleId, AppointmentStatus status);
}