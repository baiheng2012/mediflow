package com.mediflow.user.service;

import com.mediflow.user.dto.AuthDtos.LoginRequest;
import com.mediflow.user.dto.AuthDtos.LoginResponse;
import com.mediflow.user.dto.AuthDtos.RegisterRequest;
import com.mediflow.user.dto.AuthDtos.UserInfo;
import com.mediflow.user.entity.Role;
import com.mediflow.user.entity.User;
import com.mediflow.user.exception.BizException;
import com.mediflow.user.repository.UserRepository;
import com.mediflow.user.security.JwtUtil;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;

import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/** 认证逻辑单元测试：仓库用 Mockito 替身，不连数据库 */
class AuthServiceTest {

    private final UserRepository repo = mock(UserRepository.class);
    private final PasswordEncoder encoder = new BCryptPasswordEncoder();
    private final JwtUtil jwt = new JwtUtil("mediflow-dev-secret-key-change-me-0123456789", 120);
    private final AuthService service = new AuthService(repo, encoder, jwt);

    @Test
    void registerAlwaysCreatesPatientWithHashedPassword() {
        when(repo.existsByUsername("alice")).thenReturn(false);
        when(repo.save(any(User.class))).thenAnswer(inv -> inv.getArgument(0));

        UserInfo info = service.register(new RegisterRequest("alice", "secret1"));

        ArgumentCaptor<User> saved = ArgumentCaptor.forClass(User.class);
        verify(repo).save(saved.capture());
        assertThat(info.role()).isEqualTo("PATIENT");                       // 公开注册只能是患者，防越权
        assertThat(saved.getValue().getPasswordHash()).isNotEqualTo("secret1");   // 不存明文
        assertThat(encoder.matches("secret1", saved.getValue().getPasswordHash())).isTrue();
    }

    @Test
    void duplicateUsernameIsRejected() {
        when(repo.existsByUsername("alice")).thenReturn(true);
        assertThatThrownBy(() -> service.register(new RegisterRequest("alice", "secret1")))
                .isInstanceOf(BizException.class).hasMessage("用户名已存在");
    }

    @Test
    void wrongPasswordAndUnknownUserGiveTheSameMessage() {
        User u = new User();
        u.setId(1L);
        u.setUsername("bob");
        u.setPasswordHash(encoder.encode("right"));
        u.setRole(Role.PATIENT);
        when(repo.findByUsername("bob")).thenReturn(Optional.of(u));
        when(repo.findByUsername("nobody")).thenReturn(Optional.empty());

        // 两种失败提示完全一致，攻击者无法借此探测用户名是否存在
        assertThatThrownBy(() -> service.login(new LoginRequest("bob", "wrong")))
                .isInstanceOf(BizException.class).hasMessage("用户名或密码错误");
        assertThatThrownBy(() -> service.login(new LoginRequest("nobody", "x")))
                .isInstanceOf(BizException.class).hasMessage("用户名或密码错误");
    }

    @Test
    void successfulLoginReturnsBearerToken() {
        User u = new User();
        u.setId(1L);
        u.setUsername("bob");
        u.setPasswordHash(encoder.encode("right"));
        u.setRole(Role.PATIENT);
        when(repo.findByUsername("bob")).thenReturn(Optional.of(u));

        LoginResponse r = service.login(new LoginRequest("bob", "right"));

        assertThat(r.tokenType()).isEqualTo("Bearer");
        assertThat(r.token().split("\\.")).hasSize(3);
        assertThat(r.user().username()).isEqualTo("bob");
    }
}