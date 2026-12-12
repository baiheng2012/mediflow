"""
工具定义与执行。
- TOOLS：告诉 LLM "你可以调用哪些函数、参数是什么"（OpenAI function calling 格式）
- ToolExecutor：真正执行工具，调用预约服务（经网关，带患者自己的 token）

核心安全点：LLM 只能传业务参数（科室、日期、号源 ID），
患者身份来自请求里的 JWT，由网关解析，LLM 无法指定"替谁挂号"。
"""
import json
import logging
from datetime import date

import httpx

from app.config import settings
from app.session import Session

logger = logging.getLogger(__name__)

# 可预约科室清单。与 scripts/seed_schedules.sh 里造的数据保持一致
DEPARTMENTS = ["内科", "外科", "儿科", "妇产科", "骨科", "眼科",
               "耳鼻喉科", "皮肤科", "神经内科", "心血管内科", "消化内科", "呼吸内科"]

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "query_schedules",
            "description": "按科室和日期查询可预约的号源（医生、时段、剩余号数）。",
            "parameters": {
                "type": "object",
                "properties": {
                    # enum 约束：模型只能从清单里选，减少乱编科室名
                    "department": {"type": "string", "enum": DEPARTMENTS, "description": "科室名称"},
                    "date": {"type": "string", "description": "日期，格式 YYYY-MM-DD"},
                },
                "required": ["department", "date"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "book_appointment",
            "description": "为当前用户发起预约。注意：只登记待确认，不会立即提交，需要用户随后明确确认。",
            "parameters": {
                "type": "object",
                "properties": {
                    "schedule_id": {"type": "integer",
                                    "description": "query_schedules 返回结果中的 schedule_id"},
                },
                "required": ["schedule_id"],
            },
        },
    },
]


class ToolExecutor:
    """
    一次请求对应一个执行器实例。
    session：当前会话（读写 known_schedules / pending_booking）
    auth_header：用户原始的 "Bearer xxx"，转发给网关
    http：httpx 客户端，测试时可注入假的
    """

    def __init__(self, session: Session, auth_header: str,
                 gateway_url: str | None = None, http: httpx.Client | None = None):
        self.session = session
        self.headers = {"Authorization": auth_header}
        self.gateway = (gateway_url or settings.gateway_url).rstrip("/")
        self.http = http or httpx.Client(timeout=10)

    def run(self, name: str, arguments: dict) -> str:
        """
        执行一个工具，返回 JSON 字符串（作为 tool 消息回灌给 LLM）。
        所有错误都转成 {"error": "..."} 返回给 LLM，让它自己决定如何向用户解释或改正参数，
        而不是让异常中断整个对话。
        """
        try:
            if name == "query_schedules":
                result = self._query_schedules(arguments.get("department"), arguments.get("date"))
            elif name == "book_appointment":
                result = self._request_booking(arguments.get("schedule_id"))
            else:
                result = {"error": f"未知工具：{name}"}
        except httpx.HTTPError as e:
            logger.warning("调用预约服务失败: %s", type(e).__name__)
            result = {"error": "预约系统暂时不可用，请稍后再试"}
        return json.dumps(result, ensure_ascii=False)

    # ------------------------------------------------------------------
    def _query_schedules(self, department: str | None, date_str: str | None) -> dict:
        """查号源。先校验模型给的参数（模型可能传错），再调用 GET /api/schedules。"""
        if department not in DEPARTMENTS:
            return {"error": f"科室必须是以下之一：{'、'.join(DEPARTMENTS)}"}
        try:
            d = date.fromisoformat(str(date_str))
        except ValueError:
            return {"error": "日期格式必须是 YYYY-MM-DD"}
        if d < date.today():
            return {"error": "不能预约过去的日期"}

        r = self.http.get(f"{self.gateway}/api/schedules",
                          params={"department": department, "date": d.isoformat()},
                          headers=self.headers)
        if r.status_code == 401:
            return {"error": "登录已过期，请用户重新登录"}
        if r.status_code != 200:
            return {"error": f"查询失败（HTTP {r.status_code}）"}

        available = []
        for s in r.json():
            info = {"schedule_id": s["id"], "doctor": s["doctorName"],
                    "department": s["department"], "date": s["scheduleDate"],
                    "time_slot": s["timeSlot"], "remaining": s["remainingQuota"]}
            self.session.known_schedules[s["id"]] = info   # 记下来，后面校验用
            if info["remaining"] > 0:
                available.append(info)
        if not available:
            return {"schedules": [], "message": "该科室该日期暂无可约号源，可建议用户换一天"}
        return {"schedules": available}

    def _request_booking(self, schedule_id) -> dict:
        """
        book_appointment 工具的实现：只登记"待确认"，不提交。
        真正提交在 confirm_booking()，由代码在用户明确确认后调用。
        """
        try:
            sid = int(schedule_id)
        except (TypeError, ValueError):
            return {"error": "schedule_id 必须是整数"}
        info = self.session.known_schedules.get(sid)
        if info is None:
            # 防编造：只允许预约本会话查询过的号源
            return {"error": "该 schedule_id 不在已查询的号源中。请先调用 query_schedules，只能使用返回结果里的 schedule_id"}
        if info["remaining"] <= 0:
            return {"error": "该号源已无余号"}
        self.session.pending_booking = sid
        return {"status": "NEED_USER_CONFIRMATION", "schedule": info,
                "instruction": "预约尚未提交。请向用户复述医生、科室、日期、时段，并询问是否确认预约。不要说已预约成功。"}

    def confirm_booking(self) -> dict:
        """
        用户确认后，由 Agent 代码（不是 LLM）调用：真正提交预约。
        返回 {"ok": bool, "message": str, "schedule": {...}, "appointment_id": int}
        """
        sid = self.session.pending_booking
        self.session.pending_booking = None   # 无论成败都清除待确认状态
        info = self.session.known_schedules.get(sid, {})
        try:
            r = self.http.post(f"{self.gateway}/api/appointments",
                               json={"scheduleId": sid}, headers=self.headers)
        except httpx.HTTPError:
            return {"ok": False, "message": "预约系统暂时不可用", "schedule": info}
        if r.status_code == 200:
            return {"ok": True, "appointment_id": r.json().get("id"), "schedule": info}
        message = "预约失败"
        try:
            message = r.json().get("message", message)   # 如 "号源已满" / "您已预约过该号源"
        except ValueError:
            pass
        return {"ok": False, "message": message, "schedule": info}