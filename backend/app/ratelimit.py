"""Per-IP request limits and a global daily cap on requests that call the LLM.

State lives in process memory: one uvicorn worker (the Compose default) sees
every request. A restart resets the counters, which only loosens the limit.
"""

import hmac
import re
import threading
import time
from collections import deque
from datetime import datetime, timezone

from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

# POST routes that run the agent, the checker, the extractor or the training sim.
_LLM_ROUTES = re.compile(
    r"^/api/(check(/handoff)?|conversations(/[^/]+/(messages|extract))?|training/sessions(/[^/]+/(messages|action|hint))?|demo/start"
    r"|b/chats(/[^/]+/(messages|sim|collect))?|b/personas/generate)/?$"
)


class _Window:
    def __init__(self, limit: int, seconds: float):
        self.limit = limit
        self.seconds = seconds
        self.hits: dict[str, deque[float]] = {}

    def retry_after(self, key: str, now: float) -> int:
        """0 when the hit is allowed (and recorded), else seconds to wait."""
        if self.limit <= 0:
            return 0
        hits = self.hits.setdefault(key, deque())
        while hits and hits[0] <= now - self.seconds:
            hits.popleft()
        if len(hits) >= self.limit:
            return max(1, int(hits[0] + self.seconds - now) + 1)
        hits.append(now)
        return 0

    def undo(self, key: str) -> None:
        hits = self.hits.get(key)
        if hits:
            hits.pop()

    def prune(self, now: float) -> None:
        for key in [k for k, v in self.hits.items() if not v or v[-1] <= now - self.seconds]:
            del self.hits[key]


class RateLimiter:
    def __init__(self, settings):
        self.llm_minute = _Window(settings.rate_llm_per_minute, 60)
        self.llm_day = _Window(settings.rate_llm_per_day, 86400)
        self.other_minute = _Window(settings.rate_other_per_minute, 60)
        self.global_day_limit = settings.llm_daily_requests
        self.global_day = ""
        self.global_count = 0
        self.trust_proxy = settings.trust_proxy
        self.admin_token = settings.admin_token
        self.lock = threading.Lock()
        self.last_prune = time.monotonic()

    def client_ip(self, scope: Scope) -> str:
        if self.trust_proxy:
            for name, value in scope.get("headers") or []:
                if name == b"x-real-ip":
                    return value.decode("latin-1").strip()
        client = scope.get("client")
        return client[0] if client else "unknown"

    def is_admin(self, scope: Scope) -> bool:
        if not self.admin_token:
            return False
        for name, value in scope.get("headers") or []:
            if name == b"x-admin-token":
                return hmac.compare_digest(value, self.admin_token.encode())
        return False

    def check(self, scope: Scope) -> tuple[int, str] | None:
        """None when allowed, else (retry_after_seconds, message)."""
        path = scope.get("path", "")
        if scope.get("method") != "POST" or not path.startswith("/api/") or self.is_admin(scope):
            return None
        ip = self.client_ip(scope)
        now = time.monotonic()
        with self.lock:
            if now - self.last_prune > 300:
                for window in (self.llm_minute, self.llm_day, self.other_minute):
                    window.prune(now)
                self.last_prune = now
            if not _LLM_ROUTES.match(path):
                wait = self.other_minute.retry_after(ip, now)
                return (wait, "Bạn thao tác quá nhanh. Thử lại sau ít giây.") if wait else None
            today = datetime.now(timezone.utc).date().isoformat()
            if today != self.global_day:
                self.global_day, self.global_count = today, 0
            if self.global_day_limit > 0 and self.global_count >= self.global_day_limit:
                return (3600, "Hệ thống đã dùng hết lượt phân tích hôm nay. Vui lòng quay lại sau.")
            wait = self.llm_minute.retry_after(ip, now)
            if wait:
                return (wait, "Bạn gửi quá nhiều yêu cầu trong một phút. Thử lại sau ít giây.")
            wait = self.llm_day.retry_after(ip, now)
            if wait:
                self.llm_minute.undo(ip)
                return (wait, "Bạn đã dùng hết lượt phân tích hôm nay. Vui lòng quay lại sau.")
            self.global_count += 1
        return None


class RateLimitMiddleware:
    def __init__(self, app: ASGIApp, limiter: RateLimiter):
        self.app = app
        self.limiter = limiter

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            blocked = self.limiter.check(scope)
            if blocked:
                wait, message = blocked
                response = JSONResponse({"detail": message}, status_code=429, headers={"Retry-After": str(wait)})
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
