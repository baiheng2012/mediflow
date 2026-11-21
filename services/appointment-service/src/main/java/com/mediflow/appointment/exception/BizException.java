package com.mediflow.appointment.exception;

import lombok.Getter;
import org.springframework.http.HttpStatus;

/** 业务异常：携带 HTTP 状态码和提示信息，由全局异常处理器统一转成 JSON 响应 */
@Getter
public class BizException extends RuntimeException {
    private final HttpStatus status;

    public BizException(HttpStatus status, String message) {
        super(message);
        this.status = status;
    }
}