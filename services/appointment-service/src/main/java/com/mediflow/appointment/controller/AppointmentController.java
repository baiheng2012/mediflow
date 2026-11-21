package com.mediflow.appointment.controller;

import com.mediflow.appointment.dto.Dtos.BookRequest;
import com.mediflow.appointment.entity.Appointment;
import com.mediflow.appointment.service.AppointmentService;
import jakarta.validation.Valid;
import org.springframework.web.bind.annotation.*;

import java.util.List;

/** 预约接口：挂号、取消、查询我的预约 */
@RestController
@RequestMapping("/api/appointments")
public class AppointmentController {

    private final AppointmentService appointmentService;

    public AppointmentController(AppointmentService appointmentService) {
        this.appointmentService = appointmentService;
    }

    /** POST /api/appointments  挂号 */
    @PostMapping
    public Appointment book(@Valid @RequestBody BookRequest req) {
        return appointmentService.book(req.scheduleId(), req.patientId());
    }

    /** DELETE /api/appointments/{id}  取消预约 */
    @DeleteMapping("/{id}")
    public Appointment cancel(@PathVariable Long id) {
        return appointmentService.cancel(id);
    }

    /** GET /api/appointments?patientId=1  查询某患者的预约 */
    @GetMapping
    public List<Appointment> list(@RequestParam Long patientId) {
        return appointmentService.listByPatient(patientId);
    }
}