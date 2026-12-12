"""
Kafka 消费线程：订阅 fhir.updated，每条事件触发一次风险评估。
可靠性：手动提交 offset（处理完才提交）；单条最多重试 3 次，仍失败则记录错误并跳过，
        避免一条坏消息卡住整个分区。评估是幂等的（按 record_id 覆盖），重复消费无害。
"""
import logging
import threading
import time

from confluent_kafka import Consumer

from app.config import settings
from app.service import process_event

logger = logging.getLogger(__name__)


class FhirUpdatedConsumer(threading.Thread):
    def __init__(self, get_bundle):
        super().__init__(daemon=True, name="fhir-updated-consumer")
        self._get_bundle = get_bundle          # 每次取最新模型（支持热更新）
        self._stop_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()

    def _handle(self, raw: bytes) -> None:
        for attempt in range(1, 4):
            try:
                process_event(raw, self._get_bundle())
                return
            except Exception as e:     # noqa: BLE001
                logger.warning("评估失败（%d/3）：%s", attempt, str(e)[:200])
                time.sleep(2 * attempt)
        logger.error("事件多次评估失败，已跳过")

    def run(self) -> None:
        consumer = Consumer({
            "bootstrap.servers": settings.kafka_bootstrap, "group.id": settings.group_id,
            "auto.offset.reset": "earliest", "enable.auto.commit": False})
        consumer.subscribe([settings.topic_in])
        logger.info("risk 消费者启动：topic=%s", settings.topic_in)
        try:
            while not self._stop_event.is_set():
                msg = consumer.poll(1.0)
                if msg is None:
                    continue
                if msg.error():
                    logger.error("Kafka 错误：%s", msg.error())
                    continue
                self._handle(msg.value())
                consumer.commit(message=msg, asynchronous=False)
        finally:
            consumer.close()