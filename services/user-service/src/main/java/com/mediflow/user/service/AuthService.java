package com.mediflow.user.service;

import com.mediflow.user.dto.AuthDtos.*;
import com.mediflow.user.entity.Role;
import com.mediflow.user.entity.User;
import com.mediflow.user.exception.BizException;
import com.mediflow.user.repository.UserRepository;
import com.mediflow.user.security.JwtUtil;
import org.springframework.http.HttpStatus;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** 认证服务：注册、登录、查询用户信息 */
@Service
public class AuthService {

    private final UserRepository userRepo;
    private final PasswordEncoder encoder;
    private final JwtUtil jwtUtil;

    public AuthService(UserRepository userRepo, PasswordEncoder encoder, JwtUtil jwtUtil) {
        this.userRepo = userRepo;
        this.encoder = encoder;
        this.jwtUtil = jwtUtil;
    }

    /**
     * 患者自助注册。
     * 公开注册接口只能创建 PATIENT，防止有人自己注册成 ADMIN（越权）。
     * 医生和管理员由系统初始化或管理员创建。
     */
    @Transactional
    public UserInfo register(RegisterRequest req) {
        if (userRepo.existsByUsername(req.username())) {
            throw new BizException(HttpStatus.CONFLICT, "用户名已存在");
        }
        User u = new User();
        u.setUsername(req.username());
        u.setPasswordHash(encoder.encode(req.password()));   // 哈希后再存
        u.setRole(Role.PATIENT);
        return toInfo(userRepo.save(u));
    }

    /**
     * 登录。
     * 用户不存在和密码错误返回同一条提示，避免攻击者借此探测哪些用户名存在。
     */
    public LoginResponse login(LoginRequest req) {
        User u = userRepo.findByUsername(req.username())
                .orElseThrow(() -> new BizException(HttpStatus.UNAUTHORIZED, "用户名或密码错误"));
        if (!encoder.matches(req.password(), u.getPasswordHash())) {
            throw new BizException(HttpStatus.UNAUTHORIZED, "用户名或密码错误");
        }
        return new LoginResponse(jwtUtil.generate(u), "Bearer", jwtUtil.expireSeconds(), toInfo(u));
    }

    /** 按 ID 查询当前用户信息 */
    public UserInfo getById(Long id) {
        return userRepo.findById(id).map(this::toInfo)
                .orElseThrow(() -> new BizException(HttpStatus.NOT_FOUND, "用户不存在"));
    }

    private UserInfo toInfo(User u) {
        return new UserInfo(u.getId(), u.getUsername(), u.getRole().name());
    }
}
