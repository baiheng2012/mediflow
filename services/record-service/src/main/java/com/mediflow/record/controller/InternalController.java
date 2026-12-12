package com.mediflow.record.controller;

import com.mediflow.record.dto.Dtos.LatestObservation;
import com.mediflow.record.exception.BizException;
import com.mediflow.record.service.RecordService;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Map;

/**
 * 内部接口：仅供其他微服务调用，网关没有配置 /internal/** 路由，所以外部访问不到。
 * 纵深防御：即使有人绕过网关直连 8083，没有共享令牌也会被拒绝。
 */
@RestController
@RequestMapping("/internal/patients")
public class InternalController {

    private final RecordService recordService;
    private final String token;

    public InternalController(RecordService recordService, @Value("${internal.token}") String token) {
        this.recordService = recordService;
        this.token = token;
    }

    /** GET /internal/patients/{id}/latest-observations  每个指标编码的最新值 */
    @GetMapping("/{patientId}/latest-observations")
    public Map<String, LatestObservation> latest(
            @PathVariable Long patientId,
            @RequestHeader(value = "X-Internal-Token", required = false) String given) {
        // MessageDigest.isEqual 是常量时间比较，避免通过响应时间差猜令牌
        if (given == null || !MessageDigest.isEqual(
                token.getBytes(StandardCharsets.UTF_8), given.getBytes(StandardCharsets.UTF_8))) {
            throw new BizException(HttpStatus.FORBIDDEN, "内部接口，禁止访问");
        }
        return recordService.latestObservations(patientId);
    }
}