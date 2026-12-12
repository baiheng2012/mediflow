"""
LLM 抽取器：调用模型 → 解析 JSON → pydantic 校验 → 失败则带着错误信息让模型重试一次。
LLM 通过 complete_json() 接口注入，测试时可以换成假对象，不需要启动 Ollama。
"""
import json
import logging
import re

from openai import OpenAI
from pydantic import ValidationError

from app.config import settings
from app.prompts import build_messages
from app.schema import ExtractedRecord

logger = logging.getLogger(__name__)


class ExtractionError(Exception):
    """模型多次输出都不符合要求"""


class OpenAIJsonLLM:
    """OpenAI 兼容接口（Ollama/云端皆可），要求模型输出 JSON 对象"""

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float):
        # max_retries=1：SDK 自带的网络重试只留 1 次，业务层的重试由 worker 控制
        self._client = OpenAI(base_url=base_url, api_key=api_key, timeout=timeout, max_retries=1)
        self._model = model

    def complete_json(self, messages: list[dict]) -> str:
        resp = self._client.chat.completions.create(
            model=self._model, messages=messages,
            temperature=0,                                  # 抽取任务要确定性，不要创造性
            response_format={"type": "json_object"},
        )
        return resp.choices[0].message.content or ""


def parse_json_loosely(raw: str) -> dict:
    """容错解析：去掉 ```json 围栏，截取第一个 { 到最后一个 } 之间的内容"""
    s = raw.strip()
    s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.I)
    s = re.sub(r"\s*```$", "", s)
    start, end = s.find("{"), s.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("输出中没有 JSON 对象")
    return json.loads(s[start:end + 1])          # JSONDecodeError 是 ValueError 的子类


class LLMExtractor:
    def __init__(self, llm, max_attempts: int = 2):
        self.llm = llm
        self.max_attempts = max_attempts

    def extract(self, text: str) -> ExtractedRecord:
        messages = build_messages(text)
        last_err: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            raw = self.llm.complete_json(messages)
            try:
                return ExtractedRecord.model_validate(parse_json_loosely(raw))
            except (ValueError, ValidationError) as e:
                last_err = e
                logger.warning("抽取输出不合格（第 %d/%d 次）：%s", attempt, self.max_attempts, str(e)[:200])
                # 把错误反馈给模型，让它自我修正
                messages = messages + [
                    {"role": "assistant", "content": raw},
                    {"role": "user", "content": f"你的输出不符合要求：{str(e)[:300]}\n请严格按格式重新输出 JSON，只输出 JSON。"},
                ]
        raise ExtractionError(f"模型输出多次不合格：{last_err}")


def build_extractor() -> LLMExtractor:
    llm = OpenAIJsonLLM(settings.llm_base_url, settings.llm_api_key, settings.llm_model, settings.llm_timeout)
    return LLMExtractor(llm)
