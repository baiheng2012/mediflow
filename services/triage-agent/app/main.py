"""
HTTP 接口层（FastAPI）。
本服务部署在网关后面：用户身份取自网关写入的 X-User-Id，
Authorization 原样保留，用于调用预约服务时转发给网关。
"""
import logging
import uuid

import openai
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from prometheus_client import Counter, make_asgi_app


from app.agent import TriageAgent
from app.config import settings
from app.llm_client import LLMClient
from app.session import SessionStore

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="MediFlow Triage Agent", version="0.1.0")
# 业务指标
CHAT_TOTAL = Counter("mediflow_triage_chat_total", "分诊对话次数", ["outcome"])   # emergency / normal
RED_FLAG_TOTAL = Counter("mediflow_triage_red_flag_total", "红旗规则命中次数", ["category"])
app.mount("/metrics", make_asgi_app())       # Prometheus 抓取入口

store = SessionStore()
agent = TriageAgent(LLMClient(settings.llm_base_url, settings.llm_api_key, settings.llm_model,
                              settings.llm_temperature, settings.llm_timeout))


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000, description="用户本轮输入")
    session_id: str | None = Field(default=None, max_length=64,
                                   description="会话 ID；不传则新建，响应里会返回")


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    emergency: bool                 # 是否触发危急症状提示
    red_flags: list[str]            # 命中的红旗规则类别
    tool_calls: list[dict]          # 本轮调用过的工具（调试用）
    awaiting_confirmation: bool     # 是否正在等用户确认预约


@app.get("/health")
def health():
    """健康检查（后面 docker/监控会用到）"""
    return {"status": "ok", "model": settings.llm_model}


@app.post("/api/triage/chat", response_model=ChatResponse)
def chat(req: ChatRequest,
         x_user_id: str = Header(..., description="网关写入的用户 ID"),
         authorization: str = Header(..., description="用户 JWT，转发给下游")):
    """
    分诊对话入口。这里用普通 def（非 async）：
    FastAPI 会把它放进线程池执行，LLM 调用是阻塞的，不会卡住事件循环。
    """
    session_id = req.session_id or uuid.uuid4().hex[:12]
    session = store.get_or_create(x_user_id, session_id)

    with session.lock:   # 同一会话串行处理
        try:
            result = agent.chat(session, req.message, authorization)
        except openai.APIConnectionError:
            raise HTTPException(503, "无法连接 LLM 服务，请确认 Ollama 正在运行")
        except openai.OpenAIError as e:
            raise HTTPException(502, f"LLM 调用失败：{type(e).__name__}")
    CHAT_TOTAL.labels("emergency" if result.emergency else "normal").inc()
    for c in result.red_flags:
        RED_FLAG_TOTAL.labels(c).inc()

    return ChatResponse(session_id=session_id, reply=result.reply, emergency=result.emergency,
                        red_flags=result.red_flags, tool_calls=result.tool_calls,
                        awaiting_confirmation=result.awaiting_confirmation)


@app.delete("/api/triage/sessions/{session_id}")
def clear_session(session_id: str, x_user_id: str = Header(...)):
    """清除（重置）当前用户的某个会话"""
    return {"deleted": store.delete(x_user_id, session_id)}