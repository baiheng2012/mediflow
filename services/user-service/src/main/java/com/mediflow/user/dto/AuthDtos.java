package com.mediflow.user.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

/** 认证相关的请求/响应对象 */
public final class AuthDtos {
    private AuthDtos() {}

    /**
     * 注册请求。用户名限定为字母数字下划线，
     * 因为用户信息后续会放进 HTTP 请求头，非 ASCII 字符会有编码问题。
     */
    public record RegisterRequest(
            @NotBlank
            @Pattern(regexp = "^[a-zA-Z0-9_]{3,30}$", message = "用户名需为3-30位字母、数字或下划线")
            String username,
            @NotBlank
            @Size(min = 6, max = 50, message = "密码长度需为6-50位")
            String password) {}

    /** 登录请求 */
    public record LoginRequest(@NotBlank String username, @NotBlank String password) {}

    /** 对外展示的用户信息（不含密码） */
    public record UserInfo(Long id, String username, String role) {}

    /** 登录响应：token + 过期秒数 + 用户信息 */
    public record LoginResponse(String token, String tokenType, long expiresInSeconds, UserInfo user) {}
}
