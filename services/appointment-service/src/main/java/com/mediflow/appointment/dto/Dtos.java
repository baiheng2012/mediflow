package com.mediflow.appointment.dto;

import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;

import java.time.LocalDate;

/**
 * 请求体定义（DTO = 数据传输对象）。
 * 用 record 简化书写；校验注解在 Controller 加了 @Valid 后生效。
 */
public final class Dtos {
    private Dtos() {}

    /** 创建排班请求 */
    public record CreateScheduleRequest(
            @NotBlank String doctorName,
            @NotBlank String department,
            @NotNull LocalDate scheduleDate,
            @NotBlank String timeSlot,
            @NotNull @Min(1) Integer totalQuota) {}

    /** 预约请求（第 2 步接入 JWT 后，patientId 会改为从 token 中获取） */
    /**public record BookRequest(
            @NotNull Long scheduleId,
            @NotNull Long patientId) {}*/
        /** 预约请求：患者身份来自网关写入的 X-User-Id 头，不再由前端传入 */
    public record BookRequest(@NotNull Long scheduleId) {}


}