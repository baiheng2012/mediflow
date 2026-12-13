package com.mediflow.user.security;

import com.mediflow.user.entity.Role;
import com.mediflow.user.entity.User;
import io.jsonwebtoken.Claims;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import io.jsonwebtoken.security.WeakKeyException;
import org.junit.jupiter.api.Test;

import java.nio.charset.StandardCharsets;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class JwtUtilTest {

    private static final String SECRET = "mediflow-dev-secret-key-change-me-0123456789";

    @Test
    void tokenCarriesUserIdAndRoleAndIsVerifiableWithSameKey() {
        JwtUtil util = new JwtUtil(SECRET, 120);
        User u = new User();
        u.setId(7L);
        u.setRole(Role.DOCTOR);

        Claims c = Jwts.parser().verifyWith(Keys.hmacShaKeyFor(SECRET.getBytes(StandardCharsets.UTF_8)))
                .build().parseSignedClaims(util.generate(u)).getPayload();

        assertThat(c.getSubject()).isEqualTo("7");
        assertThat(c.get("role", String.class)).isEqualTo("DOCTOR");
        assertThat(c.getExpiration()).isAfter(c.getIssuedAt());
    }

    @Test
    void expireSecondsMatchesConfiguredMinutes() {
        assertThat(new JwtUtil(SECRET, 120).expireSeconds()).isEqualTo(7200);
    }

    @Test
    void tooShortSecretIsRejectedAtStartup() {
        assertThatThrownBy(() -> new JwtUtil("short", 1)).isInstanceOf(WeakKeyException.class);
    }
}