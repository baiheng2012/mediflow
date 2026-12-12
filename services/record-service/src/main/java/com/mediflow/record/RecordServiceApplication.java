package com.mediflow.record;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.scheduling.annotation.EnableScheduling;

/**
 * 病历服务启动类。
 * @EnableScheduling：开启 @Scheduled，发件箱投递任务依赖它。
 */
@SpringBootApplication
@EnableScheduling
public class RecordServiceApplication {
    public static void main(String[] args) {
        SpringApplication.run(RecordServiceApplication.class, args);
    }
}