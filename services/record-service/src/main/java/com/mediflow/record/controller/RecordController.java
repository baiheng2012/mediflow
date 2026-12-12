package com.mediflow.record.controller;

import com.mediflow.record.dto.Dtos.CreateRecordRequest;
import com.mediflow.record.dto.Dtos.RecordView;
import com.mediflow.record.service.RecordService;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;

import java.util.List;

/**
 * 病历接口。用户身份来自网关写入的 X-User-Id / X-User-Role 头。
 */
@RestController
@RequestMapping("/api/records")
public class RecordController {

    private final RecordService recordService;

    public RecordController(RecordService recordService) {
        this.recordService = recordService;
    }

    /** POST /api/records  医生提交病历。返回 202：已受理，抽取在后台进行，稍后查询状态 */
    @PostMapping
    @ResponseStatus(HttpStatus.ACCEPTED)
    public RecordView create(@Valid @RequestBody CreateRecordRequest req,
                             @RequestHeader("X-User-Id") Long userId,
                             @RequestHeader("X-User-Role") String role) {
        RecordService.requireStaff(role);
        return RecordService.view(recordService.create(req, userId), List.of());
    }

    /** GET /api/records/{id}  病历详情（状态 + 原文 + 结构化条目） */
    @GetMapping("/{id}")
    public RecordView get(@PathVariable Long id,
                          @RequestHeader("X-User-Id") Long userId,
                          @RequestHeader("X-User-Role") String role) {
        return recordService.getRecord(id, userId, role);
    }

    /** GET /api/records/{id}/fhir  该病历的 FHIR R4 Bundle（标准 JSON） */
    @GetMapping(value = "/{id}/fhir", produces = "application/fhir+json")
    public String fhir(@PathVariable Long id,
                       @RequestHeader("X-User-Id") Long userId,
                       @RequestHeader("X-User-Role") String role) {
        return recordService.getFhirBundle(id, userId, role);
    }
}