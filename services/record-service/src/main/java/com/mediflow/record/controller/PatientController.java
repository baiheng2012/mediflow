package com.mediflow.record.controller;

import com.mediflow.record.dto.Dtos.RecordView;
import com.mediflow.record.dto.Dtos.TimelineItem;
import com.mediflow.record.service.RecordService;
import org.springframework.web.bind.annotation.*;

import java.util.List;

/** 以患者为维度的查询：病历列表、健康时间线、指标时间序列 */
@RestController
@RequestMapping("/api/patients/{patientId}")
public class PatientController {

    private final RecordService recordService;

    public PatientController(RecordService recordService) {
        this.recordService = recordService;
    }

    /** GET /api/patients/{id}/records  病历列表 */
    @GetMapping("/records")
    public List<RecordView> records(@PathVariable Long patientId,
                                    @RequestHeader("X-User-Id") Long userId,
                                    @RequestHeader("X-User-Role") String role) {
        return recordService.listRecords(patientId, userId, role);
    }

    /** GET /api/patients/{id}/timeline  健康时间线（按时间倒序） */
    @GetMapping("/timeline")
    public List<TimelineItem> timeline(@PathVariable Long patientId,
                                       @RequestHeader("X-User-Id") Long userId,
                                       @RequestHeader("X-User-Role") String role) {
        return recordService.timeline(patientId, userId, role);
    }

    /** GET /api/patients/{id}/observations?code=1558-6  某指标的时间序列（按时间正序） */
    @GetMapping("/observations")
    public List<TimelineItem> observations(@PathVariable Long patientId,
                                           @RequestParam String code,
                                           @RequestHeader("X-User-Id") Long userId,
                                           @RequestHeader("X-User-Role") String role) {
        return recordService.observations(patientId, code, userId, role);
    }
}