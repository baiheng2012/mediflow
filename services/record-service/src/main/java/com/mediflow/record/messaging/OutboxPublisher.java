package com.mediflow.record.messaging;

import com.mediflow.record.entity.OutboxEvent;
import com.mediflow.record.repository.OutboxEventRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

import java.time.Instant;
import java.util.List;
import java.util.concurrent.TimeUnit;

/**
 * 发件箱投递器：每秒扫描未投递的事件并发送到 Kafka。
 *
 * 语义：至少一次（at-least-once）。极端情况下"已发送但标记失败"会导致重复发送，
 *       所以所有消费者都必须幂等（本项目已做到）。
 * 顺序：按 id 升序逐条发送，某条失败就停止本轮（不跳过），保证先产生的事件先到。
 * 限制：当前假设只有一个 record-service 实例；多实例需要加行锁（SELECT ... FOR UPDATE SKIP LOCKED）。
 */
@Component
public class OutboxPublisher {

    private static final Logger log = LoggerFactory.getLogger(OutboxPublisher.class);

    private final OutboxEventRepository repo;
    private final KafkaTemplate<String, String> kafka;

    public OutboxPublisher(OutboxEventRepository repo, KafkaTemplate<String, String> kafka) {
        this.repo = repo;
        this.kafka = kafka;
    }

    @Scheduled(fixedDelay = 1000)     // 上一轮结束后等 1 秒再开始下一轮
    @Transactional
    public void publishPending() {
        List<OutboxEvent> events = repo.findTop50ByPublishedAtIsNullOrderByIdAsc();
        for (OutboxEvent e : events) {
            try {
                // 同步等待 broker 确认，确认后才标记已投递
                kafka.send(e.getTopic(), e.getEventKey(), e.getPayload()).get(10, TimeUnit.SECONDS);
                e.setPublishedAt(Instant.now());      // 事务提交时自动更新到数据库
            } catch (InterruptedException ie) {
                Thread.currentThread().interrupt();
                return;
            } catch (Exception ex) {
                log.warn("发件箱事件 {} 投递失败，下一轮重试：{}", e.getId(), ex.getMessage());
                return;       // 保持顺序：这条没发出去，后面的也不发
            }
        }
    }
}