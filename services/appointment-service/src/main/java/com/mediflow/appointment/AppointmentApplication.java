package com.mediflow.appointment;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

/**
 * 预约服务启动类。
 * @SpringBootApplication = 配置类 + 自动配置 + 组件扫描（扫描本包及子包下的 @Service/@Controller 等）
 */
@SpringBootApplication
public class AppointmentApplication {
    public static void main(String[] args) {
        SpringApplication.run(AppointmentApplication.class, args);
    }
}