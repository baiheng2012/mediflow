"""
会话管理：保存每个用户的对话历史和 Agent 状态。
当前用内存字典实现（重启即丢失、只支持单实例）。
生产环境应换成 Redis，接口保持不变即可——这点可以在 README 的"后续改进"里写。
"""
import threading
import time
from dataclasses import dataclass, field


@dataclass
class Session:
    # 对话历史（不含 system 提示词，system 每次调用时现生成，保证日期是最新的）
    messages: list[dict] = field(default_factory=list)
    # 待用户确认的预约（schedule_id）。None 表示没有待确认的预约
    pending_booking: int | None = None
    # 本会话中 query_schedules 返回过的号源：{schedule_id: 号源信息}
    # 用途：① 校验 LLM 传来的 ID 不是编造的 ② 预约成功后生成回复要用到医生/时间信息
    known_schedules: dict[int, dict] = field(default_factory=dict)
    turn: int = 0                                   # 用户消息计数
    last_active: float = field(default_factory=time.time)
    # 同一会话的请求串行处理，防止用户连点导致历史错乱
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)


class SessionStore:
    def __init__(self, ttl_seconds: int = 3600, max_sessions: int = 2000):
        self._data: dict[tuple[str, str], Session] = {}
        self._lock = threading.Lock()
        self._ttl = ttl_seconds
        self._max = max_sessions

    def get_or_create(self, user_id: str, session_id: str) -> Session:
        """
        取会话，不存在则新建。key 同时包含 user_id，
        所以用户 A 即使猜到用户 B 的 session_id 也读不到 B 的会话。
        """
        now = time.time()
        with self._lock:
            self._evict_expired(now)
            key = (user_id, session_id)
            s = self._data.get(key)
            if s is None:
                if len(self._data) >= self._max:   # 满了就淘汰最久没活动的
                    oldest = min(self._data, key=lambda k: self._data[k].last_active)
                    del self._data[oldest]
                s = Session()
                self._data[key] = s
            s.last_active = now
            return s

    def delete(self, user_id: str, session_id: str) -> bool:
        """删除会话，返回是否确实存在"""
        with self._lock:
            return self._data.pop((user_id, session_id), None) is not None

    def _evict_expired(self, now: float) -> None:
        """清理超过 TTL 没活动的会话（调用方需已持有锁）"""
        expired = [k for k, s in self._data.items() if now - s.last_active > self._ttl]
        for k in expired:
            del self._data[k]