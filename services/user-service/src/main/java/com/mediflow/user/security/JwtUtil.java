package com.mediflow.user.security;

import com.mediflow.user.entity.User;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import javax.crypto.SecretKey;
import java.nio.charset.StandardCharsets;
import java.util.Date;

/**
 * JWT 签发工具。
 * token 结构：header.payload.signature
 *   payload 里放：sub(用户ID)、role(角色)、iat(签发时间)、exp(过期时间)
 *   signature 由密钥签名，篡改 payload 会导致验签失败。
 * 注意：payload 只是 Base64 编码，不是加密，任何人都能解码查看，所以不要放密码等敏感信息。
 */
@Component
public class JwtUtil {

    private final SecretKey key;
    private final long expireMillis;

    public JwtUtil(@Value("${jwt.secret}") String secret,
                   @Value("${jwt.expire-minutes}") long expireMinutes) {
        // HS256 要求密钥至少 256 bit（32 字节），不够 jjwt 会直接抛异常
        this.key = Keys.hmacShaKeyFor(secret.getBytes(StandardCharsets.UTF_8));
        this.expireMillis = expireMinutes * 60 * 1000;
    }

    /** 为指定用户签发 token */
    public String generate(User user) {
        long now = System.currentTimeMillis();
        return Jwts.builder()
                .subject(String.valueOf(user.getId()))
                .claim("role", user.getRole().name())
                .issuedAt(new Date(now))
                .expiration(new Date(now + expireMillis))
                .signWith(key)   // 根据密钥长度自动选择 HS256
                .compact();
    }

    /** token 有效期（秒），用于返回给前端 */
    public long expireSeconds() {
        return expireMillis / 1000;
    }
}
