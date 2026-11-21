package com.mediflow.user.exception;

import lombok.Getter;
import org.springframework.http.HttpStatus;

/** 业务异常，携带 HTTP 状态码 */
@Getter
public class BizException extends RuntimeException {
    private final HttpStatus status;

    public BizException(HttpStatus status, String message) {
        super(message);
        this.status = status;
    }
}
