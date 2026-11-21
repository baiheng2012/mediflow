package com.mediflow.gateway.filter;

import io.jsonwebtoken.Claims;
import io.jsonwebtoken.JwtException;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.cloud.gateway.filter.GatewayFilterChain;
import org.springframework.cloud.gateway.filter.GlobalFilter;
import org.springframework.core.Ordered;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.server.reactive.ServerHttpRequest;
import org.springframework.stereotype.Component;
import org.springframework.web.server.ServerWebExchange;
import reactor.core.publisher.Mono;

import javax.crypto.SecretKey;
import java.nio.charset.StandardCharsets;
import java.util.List;

/**
 * 全局鉴权过滤器：对经过网关的每个请求执行。
 * 职责：1) 清除伪造的内部头  2) 验证 JWT  3) 粗粒度角色校验  4) 把用户身份写入请求头转发给下游
 */
@Component
public class AuthGlobalFilter implements GlobalFilter, Ordered {

    /** 下游服务读取用户身份用的请求头 */
    private static final String HEADER_USER_ID = "X-User-Id";
    private static final String HEADER_USER_ROLE = "X-User-Role";

    /** 白名单：不需要 token 即可访问（注册、登录） */
    private static final List<String> WHITE_LIST = List.of("/api/auth/register", "/api/auth/login");

    private final SecretKey key;

    public AuthGlobalFilter(@Value("${jwt.secret}") String secret) {
        this.key = Keys.hmacShaKeyFor(secret.getBytes(StandardCharsets.UTF_8));
    }

    @Override
    public Mono<Void> filter(ServerWebExchange exchange, GatewayFilterChain chain) {
        ServerHttpRequest request = exchange.getRequest();
        String path = request.getURI().getPath();

        // ① 无论是否白名单，先把客户端自带的 X-User-* 头删掉，防止伪造身份
        ServerHttpRequest.Builder builder = request.mutate().headers(h -> {
            h.remove(HEADER_USER_ID);
            h.remove(HEADER_USER_ROLE);
        });

        // 白名单：直接放行（此时已清除了伪造头）
        if (WHITE_LIST.contains(path)) {
            return chain.filter(exchange.mutate().request(builder.build()).build());
        }

        // ② 取出并校验 token，格式：Authorization: Bearer xxxxx
        String auth = request.getHeaders().getFirst("Authorization");
        if (auth == null || !auth.startsWith("Bearer ")) {
            return reject(exchange, HttpStatus.UNAUTHORIZED, "缺少或格式错误的 Authorization 头");
        }
        Claims claims;
        try {
            // 验签 + 检查过期。签名不对、已过期、格式错误都会抛 JwtException
            claims = Jwts.parser().verifyWith(key).build()
                    .parseSignedClaims(auth.substring(7)).getPayload();
        } catch (JwtException | IllegalArgumentException e) {
            return reject(exchange, HttpStatus.UNAUTHORIZED, "token 无效或已过期");
        }
        String userId = claims.getSubject();
        String role = claims.get("role", String.class);

        // ③ 粗粒度权限：创建排班只允许管理员和医生
        if (request.getMethod() == HttpMethod.POST && path.startsWith("/api/schedules")
                && !("ADMIN".equals(role) || "DOCTOR".equals(role))) {
            return reject(exchange, HttpStatus.FORBIDDEN, "无权限：仅医生或管理员可创建排班");
        }

        // ④ 写入可信的身份头，转发给下游
        builder.header(HEADER_USER_ID, userId).header(HEADER_USER_ROLE, role);
        return chain.filter(exchange.mutate().request(builder.build()).build());
    }

    /** 直接在网关返回 JSON 错误，不再转发 */
    private Mono<Void> reject(ServerWebExchange exchange, HttpStatus status, String message) {
        var response = exchange.getResponse();
        response.setStatusCode(status);
        response.getHeaders().setContentType(MediaType.APPLICATION_JSON);
        String json = "{\"code\":" + status.value() + ",\"message\":\"" + message + "\"}";
        var buffer = response.bufferFactory().wrap(json.getBytes(StandardCharsets.UTF_8));
        return response.writeWith(Mono.just(buffer));
    }

    /** 数值越小越先执行；设为负数保证在路由转发之前执行 */
    @Override
    public int getOrder() {
        return -100;
    }
}
