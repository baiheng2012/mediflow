"""
Kafka 工作进程：消费 record.created → 抽取 → 发布 record.extracted（失败 3 次进死信队列）。

可靠性策略：
  · 手动提交 offset：结果成功发布到 Kafka 之后才提交 → 至少一次处理（Java 侧幂等消费，重复无害）
  · 单条消息最多尝试 MAX_ATTEMPTS 次，指数退避；仍失败则发布到死信 topic，然后继续处理下一条
  · 非法消息（不是 JSON、缺字段）不重试，直接进死信
  · 日志里只记录 recordId，不记录病历原文（隐私）
  · 如果连"发布到 Kafka"都失败，进程会退出，重启后从上次提交的 offset 继续，不会丢消息
"""
import json
import logging
import time

from confluent_kafka import Consumer, Producer

from app.config import settings
from app.fhir_mapper import build_bundle
from app.llm_extractor import LLMExtractor, build_extractor
from prometheus_client import Counter, start_http_server
EXTRACT_TOTAL = Counter("mediflow_extract_total", "病历抽取结果", ["result"])   # ok / failed / invalid
logger = logging.getLogger("worker")


def process_event(event: dict, extractor: LLMExtractor) -> dict:
    """
    纯函数：处理一条 record.created 事件，返回要发布的 record.extracted 事件。
    不接触 Kafka，便于单元测试。
    """
    record_id = int(event["recordId"])
    patient_id = int(event["patientId"])
    text = str(event["text"]).strip()
    if not text:
        raise ValueError("病历文本为空")
    if len(text) > settings.max_text_chars:
        raise ValueError(f"病历文本过长（>{settings.max_text_chars} 字符）")

    extracted = extractor.extract(text)
    bundle, warnings = build_bundle(record_id, patient_id, str(event["recordedAt"]), extracted)
    return {"recordId": record_id, "patientId": patient_id, "status": "OK",
            "bundle": bundle, "warnings": warnings, "model": settings.llm_model}


class Publisher:
    """同步发布：produce + flush，失败抛异常"""

    def __init__(self, bootstrap: str):
        self._p = Producer({"bootstrap.servers": bootstrap, "acks": "all", "enable.idempotence": True})

    def send(self, topic: str, key, value: dict) -> None:
        errors: list = []

        def on_delivery(err, _msg):
            if err is not None:
                errors.append(err)

        self._p.produce(topic, key=str(key), value=json.dumps(value, ensure_ascii=False).encode("utf-8"),
                        on_delivery=on_delivery)
        remaining = self._p.flush(10)
        if remaining > 0 or errors:
            raise RuntimeError(f"发布到 {topic} 失败：{errors or '超时'}")


def handle_message(raw: bytes, extractor: LLMExtractor, publisher: Publisher) -> None:
    """处理一条 Kafka 消息（含重试与死信）。正常返回即表示这条消息"处理完毕"，可以提交 offset。"""
    # ① 格式校验：非法消息不重试
    try:
        event = json.loads(raw)
        for k in ("recordId", "patientId", "recordedAt", "text"):
            if k not in event:
                raise ValueError(f"缺少字段 {k}")
    except (ValueError, TypeError) as e:
        logger.error("非法消息，进入死信：%s", e)
        publisher.send(settings.topic_dlq, "invalid",
                       {"original": {}, "error": f"消息格式非法：{e}", "attempts": 0})
        EXTRACT_TOTAL.labels("invalid").inc()
        return

    record_id = event["recordId"]
    # ② 带重试的处理
    last_err: Exception | None = None
    for attempt in range(1, settings.max_attempts + 1):
        try:
            result = process_event(event, extractor)
            publisher.send(settings.topic_out, event["patientId"], result)
            EXTRACT_TOTAL.labels("ok").inc()
            logger.info("record %s 抽取完成（%d 个资源，%d 条警告）", record_id,
                        len(result["bundle"]["entry"]), len(result["warnings"]))
            return
        except Exception as e:                      # noqa: BLE001  这里就是要兜住所有错误
            last_err = e
            logger.warning("record %s 第 %d/%d 次失败：%s", record_id, attempt, settings.max_attempts, e)
            if attempt < settings.max_attempts:
                time.sleep(min(2 ** attempt, 10))   # 退避 2s、4s…

    # ③ 用尽次数：进死信（不含病历原文）
    publisher.send(settings.topic_dlq, event["patientId"], {
        "original": {"recordId": event["recordId"], "patientId": event["patientId"]},
        "error": str(last_err)[:300], "attempts": settings.max_attempts})
    EXTRACT_TOTAL.labels("failed").inc()
    logger.error("record %s 已送入死信队列", record_id)


def run() -> None:
    start_http_server(8002)      # 在 8002 端口暴露 /metrics    
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    extractor = build_extractor()
    publisher = Publisher(settings.kafka_bootstrap)
    consumer = Consumer({
        "bootstrap.servers": settings.kafka_bootstrap,
        "group.id": settings.group_id,
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,                # 手动提交
        "max.poll.interval.ms": 900000,             # 单条处理（含重试）最长 15 分钟，避免被踢出消费组
    })
    consumer.subscribe([settings.topic_in])
    logger.info("extractor 启动：topic=%s model=%s", settings.topic_in, settings.llm_model)
    try:
        while True:
            msg = consumer.poll(1.0)
            if msg is None:
                continue
            if msg.error():
                logger.error("Kafka 错误：%s", msg.error())
                continue
            handle_message(msg.value(), extractor, publisher)
            consumer.commit(message=msg, asynchronous=False)    # 处理完才提交
    except KeyboardInterrupt:
        logger.info("收到中断信号，退出")
    finally:
        consumer.close()


if __name__ == "__main__":
    run()
