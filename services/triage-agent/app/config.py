"""
配置模块：所有可变参数从环境变量读取，没设置就用默认值。
换模型只需要改环境变量，例如：LLM_MODEL=qwen2.5:3b uvicorn app.main:app
"""
import os
from dataclasses import dataclass


def _env(name: str, default: str) -> str:
    """读取环境变量，不存在则返回默认值"""
    return os.getenv(name, default)


@dataclass(frozen=True)
class Settings:
    # ---- LLM（OpenAI 兼容协议，Ollama 和大多数云端服务都支持）----
    llm_base_url: str = _env("LLM_BASE_URL", "http://localhost:11434/v1")
    llm_api_key: str = _env("LLM_API_KEY", "ollama")   # Ollama 不校验，但 SDK 要求非空
    llm_model: str = _env("LLM_MODEL", "qwen2.5:7b")
    llm_temperature: float = float(_env("LLM_TEMPERATURE", "0.2"))  # 越低越稳定，分诊场景不需要创造性
    llm_timeout: float = float(_env("LLM_TIMEOUT", "120"))          # 秒，首次加载模型可能较慢

    # ---- 下游 ----
    gateway_url: str = _env("GATEWAY_URL", "http://localhost:8080")

    # ---- Agent ----
    max_tool_steps: int = int(_env("MAX_TOOL_STEPS", "5"))  # 单次用户消息内，LLM 最多循环几轮，防止死循环


settings = Settings()
