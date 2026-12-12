package com.mediflow.record.exception;

/**
 * 永久性处理错误：数据本身有问题（FHIR 格式非法、患者不一致等），重试也不会成功。
 * 监听器捕获后把病历标为 FAILED；而数据库抖动等"临时错误"不用此异常，交给 Kafka 重试。
 */
public class PermanentProcessingException extends RuntimeException {
    public PermanentProcessingException(String message) {
        super(message);
    }
}