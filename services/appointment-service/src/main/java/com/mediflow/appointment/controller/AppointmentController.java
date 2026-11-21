package com.mediflow.appointment.controller;

import com.mediflow.appointment.dto.Dtos.BookRequest;
import com.mediflow.appointment.entity.Appointment;
import com.mediflow.appointment.service.AppointmentService;
import jakarta.validation.Valid;
import org.springframework.web.bind.annotation.*;

import java.util.List;

/** 预约接口。用户身份统一从网关注入的 X-User-Id 请求头读取。 */
@RestController
@RequestMapping("/api/appointments")
public class AppointmentController {

    private final AppointmentService appointmentService;

    public AppointmentController(AppointmentService appointmentService) {
        this.appointmentService = appointmentService;
    }

    /** POST /api/appointments  当前登录用户挂号 */
    @PostMapping
    public Appointment book(@Valid @RequestBody BookRequest req,
                            @RequestHeader("X-User-Id") Long userId) {
        return appointmentService.book(req.scheduleId(), userId);
    }

    /** DELETE /api/appointments/{id}  取消自己的预约 */
    @DeleteMapping("/{id}")
    public Appointment cancel(@PathVariable Long id,
                              @RequestHeader("X-User-Id") Long userId) {
        return appointmentService.cancel(id, userId);
    }

    /** GET /api/appointments  查询我自己的预约 */
    @GetMapping
    public List<Appointment> mine(@RequestHeader("X-User-Id") Long userId) {
        return appointmentService.listByPatient(userId);
    }
}