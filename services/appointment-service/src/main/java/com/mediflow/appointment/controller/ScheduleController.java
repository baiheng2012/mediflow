package com.mediflow.appointment.controller;

import com.mediflow.appointment.dto.Dtos.CreateScheduleRequest;
import com.mediflow.appointment.entity.Schedule;
import com.mediflow.appointment.service.ScheduleService;
import jakarta.validation.Valid;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.web.bind.annotation.*;

import java.time.LocalDate;
import java.util.List;

/** 号源接口：创建排班、查询号源 */
@RestController
@RequestMapping("/api/schedules")
public class ScheduleController {

    private final ScheduleService scheduleService;

    public ScheduleController(ScheduleService scheduleService) {
        this.scheduleService = scheduleService;
    }

    /** POST /api/schedules  创建排班（后续会限制为管理员） */
    @PostMapping
    public Schedule create(@Valid @RequestBody CreateScheduleRequest req) {
        return scheduleService.create(req);
    }

    /** GET /api/schedules?department=内科&date=2026-11-20  按科室+日期查号源 */
    @GetMapping
    public List<Schedule> list(@RequestParam String department,
                               @RequestParam @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate date) {
        return scheduleService.list(department, date);
    }
}