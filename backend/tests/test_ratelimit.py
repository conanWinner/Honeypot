from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import Settings
from app.ratelimit import RateLimiter, RateLimitMiddleware


def _client(**overrides) -> TestClient:
    values = dict(
        rate_llm_per_minute=2,
        rate_llm_per_day=3,
        rate_other_per_minute=2,
        llm_daily_requests=100,
        trust_proxy=True,
        admin_token="secret",
    )
    values.update(overrides)
    app = FastAPI()
    app.add_middleware(RateLimitMiddleware, limiter=RateLimiter(Settings(**values)))

    @app.post("/api/b/chats/{cid}/messages")
    def check(cid: str):
        return {"ok": True}

    @app.post("/api/b/chats/{sid}/sim")
    def train(sid: str):
        return {"ok": True}

    @app.post("/api/b/scripts/{sid}/reject")
    def reject(sid: str):
        return {"ok": True}

    @app.get("/api/b/scripts")
    def scripts():
        return []

    return TestClient(app)


def _ip(ip: str) -> dict:
    return {"X-Real-IP": ip}


def test_llm_route_limited_per_minute_per_ip():
    client = _client()
    assert client.post("/api/b/chats/c1/messages", headers=_ip("1.1.1.1")).status_code == 200
    assert client.post("/api/b/chats/abc/sim", headers=_ip("1.1.1.1")).status_code == 200
    blocked = client.post("/api/b/chats/c1/messages", headers=_ip("1.1.1.1"))
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 1
    assert "phút" in blocked.json()["detail"]
    # Another address has its own bucket.
    assert client.post("/api/b/chats/c1/messages", headers=_ip("2.2.2.2")).status_code == 200


def test_daily_limit_per_ip():
    client = _client(rate_llm_per_minute=0)
    for _ in range(3):
        assert client.post("/api/b/chats/c1/messages", headers=_ip("1.1.1.1")).status_code == 200
    blocked = client.post("/api/b/chats/c1/messages", headers=_ip("1.1.1.1"))
    assert blocked.status_code == 429
    assert "hôm nay" in blocked.json()["detail"]


def test_global_daily_cap():
    client = _client(rate_llm_per_minute=0, rate_llm_per_day=0, llm_daily_requests=2)
    assert client.post("/api/b/chats/c1/messages", headers=_ip("1.1.1.1")).status_code == 200
    assert client.post("/api/b/chats/c1/messages", headers=_ip("2.2.2.2")).status_code == 200
    assert client.post("/api/b/chats/c1/messages", headers=_ip("3.3.3.3")).status_code == 429


def test_other_posts_have_own_limit_and_gets_are_free():
    client = _client()
    for _ in range(2):
        assert client.post("/api/b/scripts/x/reject", headers=_ip("1.1.1.1")).status_code == 200
    assert client.post("/api/b/scripts/x/reject", headers=_ip("1.1.1.1")).status_code == 429
    for _ in range(5):
        assert client.get("/api/b/scripts", headers=_ip("1.1.1.1")).status_code == 200
    # The LLM bucket is untouched by other posts.
    assert client.post("/api/b/chats/c1/messages", headers=_ip("1.1.1.1")).status_code == 200


def test_admin_token_skips_limits():
    client = _client()
    headers = {**_ip("1.1.1.1"), "X-Admin-Token": "secret"}
    for _ in range(5):
        assert client.post("/api/b/chats/c1/messages", headers=headers).status_code == 200
    wrong = {**_ip("1.1.1.1"), "X-Admin-Token": "nope"}
    statuses = [client.post("/api/b/chats/c1/messages", headers=wrong).status_code for _ in range(3)]
    assert statuses[-1] == 429


def test_proxy_header_ignored_unless_trusted():
    client = _client(trust_proxy=False)
    assert client.post("/api/b/chats/c1/messages", headers=_ip("1.1.1.1")).status_code == 200
    assert client.post("/api/b/chats/c1/messages", headers=_ip("2.2.2.2")).status_code == 200
    # Spoofed X-Real-IP does not create a fresh bucket: both counted as the test client.
    assert client.post("/api/b/chats/c1/messages", headers=_ip("3.3.3.3")).status_code == 429


def test_app_has_no_cors_by_default(client):
    response = client.options(
        "/api/b/chats/c1/messages", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}
    )
    assert "access-control-allow-origin" not in {k.lower() for k in response.headers}
