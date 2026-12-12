package com.mediflow.record.config;

import com.mediflow.record.Topics;
import org.apache.kafka.clients.admin.NewTopic;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.kafka.config.TopicBuilder;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.kafka.listener.DeadLetterPublishingRecoverer;
import org.springframework.kafka.listener.DefaultErrorHandler;
import org.springframework.util.backoff.FixedBackOff;

@Configuration
public class KafkaConfig {

    /**
     * 消费出错时的统一策略：间隔 1 秒重试 3 次，仍失败则把消息转发到 "<原topic>.DLT"，然后继续消费后面的消息。
     * 没有它，一条"毒消息"会反复失败卡住整个分区。
     * Spring Boot 会自动把这个 Bean 装配到所有 @KafkaListener 的容器上。
     */
    @Bean
    public DefaultErrorHandler kafkaErrorHandler(KafkaTemplate<String, String> template) {
        return new DefaultErrorHandler(new DeadLetterPublishingRecoverer(template), new FixedBackOff(1000L, 3L));
    }

    // ---- 启动时自动创建 topic（已存在则忽略）----
    @Bean
    public NewTopic recordCreatedTopic() {
        return TopicBuilder.name(Topics.RECORD_CREATED).partitions(3).replicas(1).build();
    }

    @Bean
    public NewTopic recordExtractedTopic() {
        return TopicBuilder.name(Topics.RECORD_EXTRACTED).partitions(3).replicas(1).build();
    }

    /** 死信 topic 的分区数必须不少于原 topic，否则转发会失败 */
    @Bean
    public NewTopic recordExtractedDlt() {
        return TopicBuilder.name(Topics.RECORD_EXTRACTED + ".DLT").partitions(3).replicas(1).build();
    }

    @Bean
    public NewTopic recordCreatedDlqTopic() {
        return TopicBuilder.name(Topics.RECORD_CREATED_DLQ).partitions(1).replicas(1).build();
    }

    @Bean
    public NewTopic fhirUpdatedTopic() {
        return TopicBuilder.name(Topics.FHIR_UPDATED).partitions(3).replicas(1).build();
    }
}