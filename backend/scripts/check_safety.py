"""Run: cd backend && python -m scripts.check_safety.

Uses a new SQLite file and mock models. Keeps fixtures in /tmp; never deletes data.
"""

import asyncio
import csv
import io
import tempfile
from datetime import timedelta
from pathlib import Path

import httpx

from app.config import Settings
from app.database import init_database, make_engine, make_session_factory
from app.main import create_app
from app.models import Script, TrainingSession, utcnow
from app.services.dossier import destinations_csv
from app.services.library import seed
from app.services.training import judge_rules, mask_user_text


async def check() -> None:
    directory = Path(tempfile.mkdtemp(prefix="honeypot-safety-"))
    database_url = f"sqlite+pysqlite:///{directory / 'fixtures.sqlite'}"
    engine = make_engine(database_url)
    init_database(engine)
    factory = make_session_factory(engine)
    parent_id = "cong-an-tai-khoan-giam-dinh"
    private_number = "0012345678901234"
    with factory() as session:
        seed(session)
        for status in ("pending", "rejected"):
            session.add(Script(
                id=f"safety-{status}", parent_id=parent_id, title=f"Private {status}",
                category="police", channel="web", summary="Not public", steps=[],
                hooks=[], red_flags=[], advice="test", sources=[], status=status,
                first_seen=utcnow(), last_seen=utcnow(),
                indicators={"bank_accounts": [private_number]},
            ))
        session.add(TrainingSession(
            id="safety-old-session", script_id=parent_id,
            created_at=utcnow() - timedelta(days=30),
        ))
        session.add(TrainingSession(id="safety-new-session", script_id=parent_id, created_at=utcnow()))
        session.commit()
    engine.dispose()

    settings = Settings(
        _env_file=None, database_url=database_url, llm_provider="mock",
        llm_api_key="", openai_api_key="", gemini_api_key="", admin_token="safety-token",
        rate_limit_enabled=False,
    )
    app = create_app(settings)
    headers = {"X-Admin-Token": settings.admin_token}
    async with app.router.lifespan_context(app):
        with app.state.Session() as session:
            # Startup purges training sessions older than 7 days and keeps recent ones.
            assert session.get(TrainingSession, "safety-old-session") is None
            assert session.get(TrainingSession, "safety-new-session") is not None
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://safety") as client:
            protected = [
                ("GET", "/api/conversations"),
                ("POST", "/api/conversations"),
                ("GET", "/api/conversations/unknown"),
                ("POST", "/api/conversations/unknown/messages"),
                ("POST", "/api/conversations/unknown/extract"),
                ("GET", "/api/conversations/unknown/dossier"),
                ("POST", "/api/check/handoff"),
                ("GET", "/api/intel/graph"),
                ("GET", "/api/intel/destinations?format=csv"),
                ("GET", "/api/intel/lookup/private?value=0012345678901234"),
                ("GET", "/api/moderation"),
                ("GET", "/api/moderation/safety-pending"),
                ("POST", "/api/demo/start"),
            ]
            for method, path in protected:
                for token_headers in ({}, {"X-Admin-Token": "wrong"}):
                    response = await client.request(method, path, headers=token_headers, json={})
                    assert response.status_code == 401, (method, path, response.text)
            for status in ("pending", "rejected", ""):
                response = await client.get("/api/scripts", params={"status": status})
                assert response.status_code == 422
            for status in ("pending", "rejected"):
                assert (await client.get(f"/api/scripts/safety-{status}")).status_code == 404
                assert (await client.get(f"/api/moderation/safety-{status}", headers=headers)).status_code == 200
            parent = (await client.get(f"/api/scripts/{parent_id}")).json()
            assert not any(row["id"].startswith("safety-") for row in parent["variants"])
            public_hits = (await client.get("/api/intel/lookup", params={"value": private_number})).json()
            assert public_hits["hits"] == []
            private_hits = (await client.get("/api/intel/lookup/private", params={"value": private_number}, headers=headers)).json()
            assert any(source["ref"] == "safety-pending" for hit in private_hits["hits"] for source in hit["seen_in"])
            checked = await client.post("/api/check", json={"text": f"Chuyển tiền vào tài khoản {private_number}"})
            assert checked.status_code == 200, checked.text
            assert not any(source["ref"].startswith("safety-") for hit in checked.json()["ioc_links"] for source in hit["seen_in"])

            created = await client.post("/api/conversations", headers=headers, json={"persona_id": "ba-nam"})
            assert created.status_code == 200, created.text
            cid = created.json()["id"]
            reply = await client.post(f"/api/conversations/{cid}/messages", headers=headers, json={"text": "Tôi là công an, yêu cầu chuyển tiền ngay."})
            assert reply.status_code == 200 and reply.json()["victim_message"]["content"], reply.text
            extracted = await client.post(f"/api/conversations/{cid}/extract", headers=headers)
            assert extracted.status_code == 200, extracted.text
            draft = extracted.json()["script"]
            assert draft["status"] == "pending", extracted.text
            assert (await client.get(f"/api/scripts/{draft['id']}")).status_code == 404
            approved = await client.post(f"/api/moderation/{draft['id']}/approve?mode=publish", headers=headers)
            assert approved.status_code == 200 and approved.json()["status"] == "published", approved.text
            assert (await client.get(f"/api/scripts/{draft['id']}")).status_code == 200
            assert (await client.get(f"/api/conversations/{cid}/dossier", headers=headers)).status_code == 200
            assert (await client.get("/api/intel/destinations?format=csv", headers=headers)).status_code == 200

            for text, secret in [
                ("Mật khẩu abc@Test123", "abc@Test123"),
                ("password: demo@Test123", "demo@Test123"),
                ("Tôi tên Nguyễn Văn An", "Nguyễn Văn An"),
                ("Địa chỉ 123 đường Trần Phú, Đà Nẵng", "Trần Phú"),
                ("Mã OTP của tôi là 482913", "482913"),
                ("Mật khẩu là gì? password: second@Test123", "second@Test123"),
            ]:
                masked, _ = mask_user_text(text)
                assert secret not in masked and "[ĐÃ CHE]" in masked, (text, masked)
                assert judge_rules(text) in {"fell", "leak"}, text
                opened = await client.post("/api/training/sessions", json={"script_id": parent_id})
                assert opened.status_code == 200, opened.text
                sid = opened.json()["id"]
                response = await client.post(f"/api/training/sessions/{sid}/messages", json={"text": text})
                assert response.status_code == 200, response.text
                stored = " ".join(row["text"] for row in response.json()["session"]["messages"] if row["role"] == "user")
                assert secret not in stored and "[ĐÃ CHE]" in stored, stored
            for text in ("mật khẩu là gì", "Không đưa mật khẩu cho ai", "tên em là gì", "địa chỉ của anh là gì"):
                assert judge_rules(text) not in {"fell", "leak"}, text
                assert mask_user_text(text)[0] == text, text

    for formula in ("=1+1", "+SUM(1,2)", "-1+2", "@SUM(1,2)", "  =1+1", "\t=1+1", "\r=1+1"):
        row = dict(kind_label=formula, value="001234567890", bank=formula, holders=[formula], confirmed=False,
                   count=1, stories=[formula], first_seen="2026-11-29", last_seen="2026-11-29", action=formula)
        cells = list(csv.reader(io.StringIO(destinations_csv([row]))))[1]
        for index in (0, 2, 3, 6, 9):
            assert cells[index] == "'" + formula, (index, cells)
        assert cells[1] == row["value"]
    print("PASS: protected routes, public library/lookup, operator chat/export, stored redaction, CSV, retention.")
    print(f"Fixtures retained: {directory}")


if __name__ == "__main__":
    # uvloop is already included by uvicorn[standard]; avoids this host's asyncio
    # thread wakeup hang when httpx drives synchronous ASGI routes in-process.
    try:
        import uvloop
    except ImportError:
        asyncio.run(check())
    else:
        uvloop.run(check())
