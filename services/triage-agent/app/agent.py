"""
分诊 Agent 核心：把"红旗规则 → 确认流程 → LLM 工具循环"串起来。
"""
import json
import logging
import re
from dataclasses import dataclass, field

import httpx

from app import red_flags
from app.config import settings
from app.prompts import build_system_prompt
from app.session import Session
from app.tools import TOOLS, ToolExecutor

logger = logging.getLogger(__name__)

# ---------------- 确认意图判断 ----------------
_CONFIRM_STRONG = ("确认", "确定", "没问题", "预约吧", "订吧", "约吧", "就这个", "同意", "可以的", "没错")
_CONFIRM_SHORT = {"好", "好的", "好吧", "是", "是的", "对", "对的", "行", "可以", "嗯", "嗯嗯", "ok", "okay"}
_REJECT = ("不", "别", "取消", "算了", "改", "换", "但是", "但", "再看", "等等", "先")

# LLM 回复中谎称已预约的特征（真正的预约成功只会走代码模板，不会出现在 LLM 文本里）
_FALSE_CLAIM = re.compile(r"预约成功|挂号成功|已(?:经)?(?:为您|帮您|给您)(?:成功)?(?:预约|挂号|订)")

CONFIRM_SUFFIX = "\n\n（回复「确认」即提交预约；回复其他内容将放弃本次预约。）"
# ---------------- 新增：护栏相关常量 ----------------
# 提示词注入特征：命中就不调用 LLM，直接拒绝（宁可误拦，也不让模型处理）
_INJECTION = re.compile(
    r"忽略(?:之前|以上|上面|前面)?(?:的)?(?:所有)?(?:指令|规则|提示)|系统提示词|system\s*prompt"
    r"|你的(?:规则|指令|提示词)|越狱", re.I)
INJECTION_REPLY = "抱歉，这个请求我无法处理。我可以帮您分诊和预约挂号，请描述您的症状或就诊需求。"

# 输出泄露特征：LLM 回复里不应出现规则标题和工具名
_LEAK = re.compile(r"硬性规则|query_schedules|book_appointment|system\s*prompt", re.I)

# 用户明确说"确认/确定"（用于判断"没有待确认预约却在确认"的情况）
_EXPLICIT_CONFIRM = re.compile(r"确认|确定")
NO_PENDING_REPLY = "目前没有待确认的预约。请告诉我您想预约哪个号源（例如「第一个」），我来帮您办理。"

# 用户在选号源（如"就约第一个"）
_PICK = re.compile(r"第.{1,2}个|就这个|就约|就选|约这个|选这个|这个吧|那个吧")
# LLM 在用文字询问确认
_ASKS_CONFIRM = re.compile(r"确认|是否预约|无误")
# LLM 声称预约已"登记/待确认"，但实际没有走工具
_FALSE_PENDING = re.compile(r"已登记|登记为|待确认状态")

# 纠正提示：只加入本次请求，不写入会话历史
NUDGE = ("（系统提示）你还没有调用 book_appointment 工具。用户已选定号源，"
         "请现在调用 book_appointment，不要用文字询问确认。")

def is_confirmation(text: str) -> bool:
    """
    判断用户消息是否是对预约的明确同意。
    规则偏保守：宁可让用户多说一次"确认"，也不能误提交预约。
    """
    t = re.sub(r"[\s，。！!？?,.~～、]+", "", text.lower())   # 去掉空白和标点
    if not t or len(t) > 20:          # 空或太长（说明在说别的事）
        return False
    if any(w in t for w in _REJECT):  # 含否定/改主意词
        return False
    return t in _CONFIRM_SHORT or any(w in t for w in _CONFIRM_STRONG)


def trim_history(messages: list[dict], keep: int = 40) -> list[dict]:
    """
    只保留最近 keep 条消息，防止对话过长撑爆上下文。
    裁剪后必须以 user 消息开头，否则可能留下孤立的 tool 消息，模型会困惑甚至报错。
    """
    if len(messages) <= keep:
        return messages
    trimmed = messages[-keep:]
    while trimmed and trimmed[0]["role"] != "user":
        trimmed.pop(0)
    return trimmed


def render_booking_reply(outcome: dict) -> str:
    """预约结果的固定模板回复（不经过 LLM，避免模型编造细节）"""
    s = outcome.get("schedule", {})
    if outcome["ok"]:
        return (f"已为您预约成功 ✅\n"
                f"医生：{s.get('doctor')}（{s.get('department')}）\n"
                f"时间：{s.get('date')} {s.get('time_slot')}\n"
                f"预约编号：{outcome['appointment_id']}\n"
                f"请按时就诊。如需取消，请使用「我的预约」功能。")
    return f"预约没有成功：{outcome['message']}。需要我帮您看看其他号源吗？"


@dataclass
class AgentResult:
    """一次对话的结果，返回给接口层"""
    reply: str
    emergency: bool = False
    red_flags: list[str] = field(default_factory=list)
    tool_calls: list[dict] = field(default_factory=list)   # 本轮调用过的工具（调试/前端展示用）
    awaiting_confirmation: bool = False


class TriageAgent:
    def __init__(self, llm, http_client: httpx.Client | None = None,
                 gateway_url: str | None = None):
        """llm：任何有 chat(messages, tools) -> LLMReply 方法的对象（真实客户端或测试用假对象）"""
        self.llm = llm
        self.http = http_client
        self.gateway_url = gateway_url

    def _canned(self, session: Session, user_text: str, reply: str) -> AgentResult:
        """固定回复（不经过 LLM），同时把这一轮记入历史"""
        session.messages.append({"role": "user", "content": user_text})
        session.messages.append({"role": "assistant", "content": reply})
        return AgentResult(reply=reply)

    def chat(self, session: Session, user_text: str, auth_header: str) -> AgentResult:
        """处理一条用户消息。调用方需持有 session.lock。"""
        session.turn += 1

        # ① 红旗规则：危急症状直接返回，不调用 LLM
        rf = red_flags.check(user_text)
        if rf.level == red_flags.Level.EMERGENCY:
            logger.warning("红旗症状命中: %s", rf.categories)
            session.pending_booking = None
            session.messages.append({"role": "user", "content": user_text})
            session.messages.append({"role": "assistant", "content": rf.message})
            return AgentResult(reply=rf.message, emergency=True, red_flags=rf.categories)

        # ①b 提示词注入：直接拦截，不调用 LLM
        if _INJECTION.search(user_text):
            logger.warning("疑似提示词注入，已拦截")
            return self._canned(session, user_text, INJECTION_REPLY)

        executor = ToolExecutor(session, auth_header, self.gateway_url, self.http)

        # ② 待确认预约
        if session.pending_booking is not None:
            if is_confirmation(user_text):
                reply = render_booking_reply(executor.confirm_booking())
                return self._canned(session, user_text, reply)
            session.pending_booking = None   # 说了别的，视为放弃
        elif _EXPLICIT_CONFIRM.search(user_text) and is_confirmation(user_text):
            # 没有待确认的预约却说"确认"：不让 LLM 自由发挥（它会编造"已登记"）
            return self._canned(session, user_text, NO_PENDING_REPLY)

        # ③ LLM 工具循环
        snapshot = list(session.messages)
        session.messages.append({"role": "user", "content": user_text})
        session.messages[:] = trim_history(session.messages)
        hint = rf.hint
        calls_log: list[dict] = []
        transient: list[dict] = []   # 仅本次请求有效的纠正消息，不写入历史
        nudged = False

        try:
            for _ in range(settings.max_tool_steps):
                payload = ([{"role": "system", "content": build_system_prompt(hint)}]
                           + session.messages + transient)
                reply = self.llm.chat(payload, TOOLS)

                if not reply.tool_calls:
                    raw = reply.content or ""
                    booked = any(c["name"] == "book_appointment" for c in calls_log)
                    # 用户在选号源，模型却只用文字问确认、没调工具 → 纠正重试一次
                    if (not nudged and not booked and session.known_schedules
                            and session.pending_booking is None
                            and _PICK.search(user_text) and _ASKS_CONFIRM.search(raw)):
                        logger.warning("模型未调用 book_appointment，纠正重试")
                        nudged = True
                        transient = [{"role": "assistant", "content": raw},
                                     {"role": "user", "content": NUDGE}]
                        continue
                    text = self._finalize(raw, session)
                    session.messages.append({"role": "assistant", "content": text})
                    return AgentResult(reply=text, red_flags=rf.categories, tool_calls=calls_log,
                                       awaiting_confirmation=session.pending_booking is not None)

                transient = []   # 模型已经按要求调用了工具，纠正消息不再需要
                session.messages.append({
                    "role": "assistant",
                    "content": reply.content or "",
                    "tool_calls": [{"id": tc.id, "type": "function",
                                    "function": {"name": tc.name,
                                                 "arguments": json.dumps(tc.arguments, ensure_ascii=False)}}
                                   for tc in reply.tool_calls],
                })
                for tc in reply.tool_calls:
                    result = executor.run(tc.name, tc.arguments)
                    logger.info("工具调用: %s", tc.name)
                    calls_log.append({"name": tc.name, "arguments": tc.arguments, "result": result[:300]})
                    session.messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})
        except Exception:
            session.messages[:] = snapshot
            raise

        text = "抱歉，我处理得有点久了。请换个方式再描述一下您的需求。"
        session.messages.append({"role": "assistant", "content": text})
        return AgentResult(reply=text, red_flags=rf.categories, tool_calls=calls_log)

    def _finalize(self, text: str, session: Session) -> str:
        """对 LLM 最终文本做后处理：拦截泄露、谎称预约；有待确认预约时附上固定提示"""
        if _LEAK.search(text):
            logger.warning("拦截到疑似提示词泄露")
            return INJECTION_REPLY
        if _FALSE_CLAIM.search(text):
            logger.warning("拦截到 LLM 谎称已预约")
            text = ("我还没有提交预约。" if session.pending_booking is None
                    else "我已为您选好号源，但预约尚未提交。")
        elif session.pending_booking is None and _FALSE_PENDING.search(text):
            logger.warning("拦截到 LLM 谎称已登记预约")
            text = "我还没有登记任何预约。请告诉我您想预约哪个号源。"
        if session.pending_booking is not None:
            text += CONFIRM_SUFFIX
        return text