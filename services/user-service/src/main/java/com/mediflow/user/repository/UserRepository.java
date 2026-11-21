package com.mediflow.user.repository;

import com.mediflow.user.entity.User;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.Optional;

public interface UserRepository extends JpaRepository<User, Long> {

    /** 按用户名查询（登录用） */
    Optional<User> findByUsername(String username);

    /** 用户名是否已存在（注册用） */
    boolean existsByUsername(String username);
}
