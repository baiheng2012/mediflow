package com.mediflow.record.entity;

import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

import java.time.Instant;

/**
 * 发件箱事件（Transactional Outbox 模式）。
 * 业务数据和事件在同一个数据库事务里写入 → 要么都成功要么都失败；
 * 再由 OutboxPublisher 异步投递到 Kafka，投递成功后标记 published_at。
 */
@Entity
@Table(name = "outbox_event",
        indexes = @Index(name = "idx_outbox_unpublished", columnList = "published_at"))
@Getter
@Setter
@NoArgsConstructor
public class OutboxEvent {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(nullable = false, length = 100)
    private String topic;

    /** Kafka 消息 key（同一患者用同一个 key，保证落在同一分区、有序） */
    @Column(name = "event_key", nullable = false, length = 100)
    private String eventKey;

    @Column(nullable = false, columnDefinition = "text")
    private String payload;

    @Column(name = "created_at", nullable = false)
    private Instant createdAt;

    /** 为空表示尚未投递 */
    @Column(name = "published_at")
    private Instant publishedAt;

    public static OutboxEvent of(String topic, String key, String payload) {
        OutboxEvent e = new OutboxEvent();
        e.topic = topic;
        e.eventKey = key;
        e.payload = payload;
        e.createdAt = Instant.now();
        return e;
    }
}