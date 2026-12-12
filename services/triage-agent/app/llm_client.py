"""
LLM 客户端：对 OpenAI 兼容接口的薄封装。
业务代码只依赖这里定义的 LLMReply / ToolCall，不直接依赖 openai SDK，
这样：① 换模型/换服务商只改配置；② 测试时可以用假的 LLM 替换，不需要真的启动模型。
"""
import json
import uuid
from dataclasses import dataclass, field

from openai import OpenAI


@dataclass
class ToolCall:
    """模型要求调用的一个工具"""
    id: str          # 调用 ID，回传工具结果时要带上
    name: str        # 工具名
    arguments: dict  # 已解析为字典的参数


@dataclass
class LLMReply:
    """模型的一次回复：要么是文本，要么是工具调用请求（也可能两者都有）"""
    content: str | None
    tool_calls: list[ToolCall] = field(default_factory=list)


class LLMClient:
    def __init__(self, base_url: str, api_key: str, model: str,
                 temperature: float, timeout: float):
        self._client = OpenAI(base_url=base_url, api_key=api_key, timeout=timeout)
        self._model = model
        self._temperature = temperature

    def chat(self, messages: list[dict], tools: list[dict]) -> LLMReply:
        """
        调用一次模型。
        messages：完整对话（含 system）；tools：工具定义（OpenAI 格式）。
        """
        resp = self._client.chat.completions.create(
            model=self._model,
            messages=messages,
            tools=tools,
            temperature=self._temperature,
        )
        msg = resp.choices[0].message

        calls: list[ToolCall] = []
        for tc in (msg.tool_calls or []):
            # OpenAI 协议里 arguments 是 JSON 字符串，需要解析；模型偶尔输出非法 JSON，兜底为空字典
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            if not isinstance(args, dict):
                args = {}
            calls.append(ToolCall(id=tc.id or f"call_{uuid.uuid4().hex[:8]}",
                                  name=tc.function.name, arguments=args))
        return LLMReply(content=msg.content, tool_calls=calls)