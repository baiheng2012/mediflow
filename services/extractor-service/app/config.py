"""配置：全部来自环境变量，没设置就用默认值。"""
import os
from dataclasses import dataclass


def _env(name: str, default: str) -> str:
    return os.getenv(name, default)


@dataclass(frozen=True)
class Settings:
    # ---- Kafka ----
    kafka_bootstrap: str = _env("KAFKA_BOOTSTRAP", "localhost:9092")
    group_id: str = _env("KAFKA_GROUP_ID", "extractor-service")
    topic_in: str = "record.created"        # 消费：新病历
    topic_out: str = "record.extracted"     # 生产：抽取结果（FHIR Bundle）
    topic_dlq: str = "record.created.dlq"   # 生产：多次失败的死信

    # ---- LLM（与分诊服务共用同一个本地模型，Ollama 不用重复加载）----
    llm_base_url: str = _env("LLM_BASE_URL", "http://localhost:11434/v1")
    llm_api_key: str = _env("LLM_API_KEY", "ollama")
    llm_model: str = _env("LLM_MODEL", "qwen2.5:7b")
    llm_timeout: float = float(_env("LLM_TIMEOUT", "180"))

    # ---- 处理策略 ----
    max_attempts: int = int(_env("MAX_ATTEMPTS", "3"))      # 单条消息最多尝试次数，超过进死信
    max_text_chars: int = int(_env("MAX_TEXT_CHARS", "5000"))


settings = Settings()
