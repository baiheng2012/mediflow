package com.mediflow.record.config;

import ca.uhn.fhir.context.FhirContext;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
public class FhirConfig {
    /**
     * FhirContext 创建开销很大（要加载整套 R4 模型，约 1-2 秒），官方要求全局单例。
     * 它是线程安全的；但 IParser 不保证线程安全，所以每次使用时从它新建 parser。
     */
    @Bean
    public FhirContext fhirContext() {
        return FhirContext.forR4();
    }
}