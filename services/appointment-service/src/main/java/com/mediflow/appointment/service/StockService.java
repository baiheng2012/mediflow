package com.mediflow.appointment.service;

import org.springframework.core.io.ClassPathResource;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.script.DefaultRedisScript;
import org.springframework.stereotype.Service;

import java.util.Collection;
import java.util.List;

/**
 * Redis 号源库存服务：封装所有对 Redis 的操作，业务层不直接碰 Redis。
 * 每个号源在 Redis 里有两个 key：
 *   schedule:stock:{id}   → 剩余号数（String）
 *   schedule:booked:{id}  → 已预约患者集合（Set）
 */
@Service
public class StockService {

    // Lua 脚本返回码（与 reserve.lua 对应）
    public static final long OK = 1;
    public static final long ALREADY_BOOKED = -1;
    public static final long SOLD_OUT = -2;
    public static final long NOT_INIT = -3;

    private final StringRedisTemplate redis;
    private final DefaultRedisScript<Long> reserveScript;
    private final DefaultRedisScript<Long> releaseScript;

    public StockService(StringRedisTemplate redis) {
        this.redis = redis;
        // 启动时加载 Lua 脚本；Spring 会自动缓存脚本的 SHA1，后续用 EVALSHA 调用，省带宽
        this.reserveScript = new DefaultRedisScript<>();
        this.reserveScript.setLocation(new ClassPathResource("lua/reserve.lua"));
        this.reserveScript.setResultType(Long.class);

        this.releaseScript = new DefaultRedisScript<>();
        this.releaseScript.setLocation(new ClassPathResource("lua/release.lua"));
        this.releaseScript.setResultType(Long.class);
    }

    private String stockKey(Long scheduleId) {
        return "schedule:stock:" + scheduleId;
    }

    private String bookedKey(Long scheduleId) {
        return "schedule:booked:" + scheduleId;
    }

    /**
     * 初始化/预热某号源的 Redis 数据。
     * 使用 setIfAbsent：key 已存在则不覆盖，避免并发预热时把已扣减的库存重置。
     *
     * @param remaining         数据库中的剩余号数
     * @param bookedPatientIds  数据库中已预约（BOOKED）的患者 ID
     */
    public void init(Long scheduleId, int remaining, Collection<Long> bookedPatientIds) {
        redis.opsForValue().setIfAbsent(stockKey(scheduleId), String.valueOf(remaining));
        if (bookedPatientIds != null && !bookedPatientIds.isEmpty()) {
            String[] ids = bookedPatientIds.stream().map(String::valueOf).toArray(String[]::new);
            redis.opsForSet().add(bookedKey(scheduleId), ids);   // SADD 幂等
        }
    }

    /**
     * 尝试预约（原子扣减）。
     * @return OK / ALREADY_BOOKED / SOLD_OUT / NOT_INIT
     */
    public long reserve(Long scheduleId, Long patientId) {
        Long r = redis.execute(reserveScript,
                List.of(stockKey(scheduleId), bookedKey(scheduleId)),
                String.valueOf(patientId));
        return r == null ? NOT_INIT : r;
    }

    /** 释放号源（取消预约或补偿回滚），幂等 */
    public void release(Long scheduleId, Long patientId) {
        redis.execute(releaseScript,
                List.of(stockKey(scheduleId), bookedKey(scheduleId)),
                String.valueOf(patientId));
    }
}