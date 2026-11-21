package com.mediflow.user.controller;

import com.mediflow.user.dto.AuthDtos.*;
import com.mediflow.user.service.AuthService;
import jakarta.validation.Valid;
import org.springframework.web.bind.annotation.*;

/** 认证接口。这两个接口在网关里是白名单，不需要 token。 */
@RestController
@RequestMapping("/api/auth")
public class AuthController {

    private final AuthService authService;

    public AuthController(AuthService authService) {
        this.authService = authService;
    }

    /** POST /api/auth/register 患者注册 */
    @PostMapping("/register")
    public UserInfo register(@Valid @RequestBody RegisterRequest req) {
        return authService.register(req);
    }

    /** POST /api/auth/login 登录，返回 JWT */
    @PostMapping("/login")
    public LoginResponse login(@Valid @RequestBody LoginRequest req) {
        return authService.login(req);
    }
}
