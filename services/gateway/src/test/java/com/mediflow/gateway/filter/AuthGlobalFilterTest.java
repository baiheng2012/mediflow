package com.mediflow.gateway.filter;

import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import org.junit.jupiter.api.Test;
import org.springframework.cloud.gateway.filter.GatewayFilterChain;
import org.springframework.mock.http.server.reactive.MockServerHttpRequest;
import org.springframework.mock.web.server.MockServerWebExchange;
import org.springframework.web.server.ServerWebExchange;
import reactor.core.publisher.Mono;

import javax.crypto.SecretKey;
import java.nio.charset.StandardCharsets;
import java.util.Date;
import java.util.concurrent.atomic.AtomicReference;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * 网关鉴权过滤器单元测试：不启动 Spring、不需要下游服务。
 * 用一个"假的下一环"记录请求是否被转发、转发时带了什么头。
 */
class AuthGlobalFilterTest {

    private static final String SECRET = "mediflow-dev-secret-key-change-me-0123456789";
    private static final SecretKey KEY = Keys.hmacShaKeyFor(SECRET.getBytes(StandardCharsets.UTF_8));
    private final AuthGlobalFilter filter = new AuthGlobalFilter(SECRET);

    /** 过滤器执行结果：original 用来看网关自己返回的状态码，forwarded 是传给下游的请求（被拒绝时为 null） */
    private record Result(MockServerWebExchange original, ServerWebExchange forwarded) {
        int status() {
            return original.getResponse().getStatusCode().value();
        }

        String header(String name) {
            return forwarded.getRequest().getHeaders().getFirst(name);
        }
    }

    private Result run(MockServerHttpRequest request) {
        MockServerWebExchange exchange = MockServerWebExchange.from(request);
        AtomicReference<ServerWebExchange> forwarded = new AtomicReference<>();
        GatewayFilterChain chain = ex -> {
            forwarded.set(ex);
            return Mono.empty();
        };
        filter.filter(exchange, chain).block();
        return new Result(exchange, forwarded.get());
    }

    private String token(SecretKey key, String userId, String role, long expiresInMs) {
        long now = System.currentTimeMillis();
        return Jwts.builder().subject(userId).claim("role", role)
                .issuedAt(new Date(now - 120_000)).expiration(new Date(now + expiresInMs))
                .signWith(key).compact();
    }

    private String valid(String userId, String role) {
        return token(KEY, userId, role, 60_000);
    }

    @Test
    void missingTokenIsRejectedWith401() {
        Result r = run(MockServerHttpRequest.get("/api/appointments").build());
        assertThat(r.status()).isEqualTo(401);
        assertThat(r.forwarded()).isNull();
    }

    @Test
    void garbageTokenIsRejected() {
        Result r = run(MockServerHttpRequest.get("/api/appointments")
                .header("Authorization", "Bearer not-a-jwt").build());
        assertThat(r.status()).isEqualTo(401);
    }

    @Test
    void tokenSignedWithWrongKeyIsRejected() {
        SecretKey other = Keys.hmacShaKeyFor("another-secret-key-another-secret-key-12345".getBytes(StandardCharsets.UTF_8));
        Result r = run(MockServerHttpRequest.get("/api/appointments")
                .header("Authorization", "Bearer " + token(other, "3", "PATIENT", 60_000)).build());
        assertThat(r.status()).isEqualTo(401);
    }

    @Test
    void expiredTokenIsRejected() {
        Result r = run(MockServerHttpRequest.get("/api/appointments")
                .header("Authorization", "Bearer " + token(KEY, "3", "PATIENT", -60_000)).build());
        assertThat(r.status()).isEqualTo(401);
    }

    @Test
    void validTokenIsForwardedWithTrustedIdentityHeaders() {
        Result r = run(MockServerHttpRequest.get("/api/appointments")
                .header("Authorization", "Bearer " + valid("3", "PATIENT")).build());
        assertThat(r.forwarded()).isNotNull();
        assertThat(r.header("X-User-Id")).isEqualTo("3");
        assertThat(r.header("X-User-Role")).isEqualTo("PATIENT");
    }

    @Test
    void forgedIdentityHeadersAreOverwrittenByTokenClaims() {
        Result r = run(MockServerHttpRequest.get("/api/appointments")
                .header("Authorization", "Bearer " + valid("3", "PATIENT"))
                .header("X-User-Id", "999").header("X-User-Role", "ADMIN").build());
        assertThat(r.header("X-User-Id")).isEqualTo("3");
        assertThat(r.header("X-User-Role")).isEqualTo("PATIENT");
    }

    @Test
    void forgedHeadersAreStrippedOnWhitelistedPaths() {
        Result r = run(MockServerHttpRequest.post("/api/auth/login")
                .header("X-User-Id", "999").header("X-User-Role", "ADMIN").build());
        assertThat(r.forwarded()).isNotNull();                // 白名单放行
        assertThat(r.header("X-User-Id")).isNull();           // 但伪造头被清除
        assertThat(r.header("X-User-Role")).isNull();
    }

    @Test
    void patientCannotCreateSchedules() {
        Result r = run(MockServerHttpRequest.post("/api/schedules")
                .header("Authorization", "Bearer " + valid("3", "PATIENT")).build());
        assertThat(r.status()).isEqualTo(403);
        assertThat(r.forwarded()).isNull();
    }

    @Test
    void doctorAndAdminCanCreateSchedules() {
        for (String role : new String[]{"DOCTOR", "ADMIN"}) {
            Result r = run(MockServerHttpRequest.post("/api/schedules")
                    .header("Authorization", "Bearer " + valid("1", role)).build());
            assertThat(r.forwarded()).as(role).isNotNull();
        }
    }
}