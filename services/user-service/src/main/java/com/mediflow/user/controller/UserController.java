package com.mediflow.user.controller;

import com.mediflow.user.dto.AuthDtos.UserInfo;
import com.mediflow.user.service.AuthService;
import org.springframework.web.bind.annotation.*;

/** 用户信息接口 */
@RestController
@RequestMapping("/api/users")
public class UserController {

    private final AuthService authService;

    public UserController(AuthService authService) {
        this.authService = authService;
    }

    /**
     * GET /api/users/me 查询当前登录用户。
     * X-User-Id 是网关校验 token 后写入的请求头，本服务不再解析 token。
     */
    @GetMapping("/me")
    public UserInfo me(@RequestHeader("X-User-Id") Long userId) {
        return authService.getById(userId);
    }
}
