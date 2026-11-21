package com.mediflow.user.config;

import com.mediflow.user.entity.Role;
import com.mediflow.user.entity.User;
import com.mediflow.user.repository.UserRepository;
import org.springframework.boot.CommandLineRunner;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.security.crypto.password.PasswordEncoder;

/**
 * 启动时初始化演示账号（仅当不存在时才创建）。
 * 演示用，弱密码仅限本地，生产环境应移除或改为从环境变量读取。
 */
@Configuration
public class DataInitializer {

    @Bean
    CommandLineRunner seedUsers(UserRepository repo, PasswordEncoder encoder) {
        return args -> {
            seed(repo, encoder, "admin", "admin123", Role.ADMIN);
            seed(repo, encoder, "doctor1", "doctor123", Role.DOCTOR);
        };
    }

    private void seed(UserRepository repo, PasswordEncoder encoder,
                      String username, String rawPassword, Role role) {
        if (!repo.existsByUsername(username)) {
            User u = new User();
            u.setUsername(username);
            u.setPasswordHash(encoder.encode(rawPassword));
            u.setRole(role);
            repo.save(u);
        }
    }
}
