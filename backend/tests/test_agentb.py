"""Agent B (docs/ke-hoach-agent-B.md). Runs on the mock provider."""

import threading
import time

import pytest
from sqlalchemy import select

from app.agentb import collector, risk
from app.agentb.chats import create_chat, receive
from app.agentb.intel import accept_facts, appears_in, summary
from app.agentb.runner import Runner
from app.agentb.score import chat_score, secrets_report
from app.agentb.turn import check_reply, commit_turn, draft_turn, finish_analysis
from app.config import Settings
from app.data.demo_cards import BY_ID, CARDS, DEMO_IDS
from app.models import Chat, ChatMessage, Intel, IntelVerdict, Script


@pytest.fixture()
def factory(app):
    return app.state.Session


@pytest.fixture()
def fast_settings():
    return Settings(_env_file=None, llm_provider="mock", b_quiet_s=0.3, b_gather_max_s=1.5, b_typing_scale=0, b_deadline_s=10)


@pytest.fixture(autouse=True)
def _clean_b(app):
    yield
    from sqlalchemy import delete

    with app.state.Session() as session:
        session.execute(delete(Intel))
        session.execute(delete(IntelVerdict))
        session.execute(delete(ChatMessage))
        session.execute(delete(Chat))
        session.execute(delete(Script).where(Script.id.like("hs-%")))
        session.commit()


# --- risk -------------------------------------------------------------------


def test_level_rules():
    assert risk.level_of(set()) == 0
    assert risk.level_of({"gia_danh"}) == 1
    # A payment with a deadline alone can be legitimate.
    assert risk.level_of({"doi_tien"}) == 1
    assert risk.level_of({"doi_ma"}) == 2
    assert risk.level_of({"doi_tien", "giuc_gap"}) == 2
    # Naming a brand is context only.
    assert risk.level_of({"bam_link", "gia_danh"}) == 1
    assert risk.level_of({"doi_tien", "giuc_gap", "gia_danh"}) == 2
    assert risk.level_of({"doi_tien", "giuc_gap", "co_lap"}) == 3
    # A lure plus moving to another channel, no direct demand yet.
    assert risk.level_of({"loi_bat_thuong", "chuyen_kenh"}) == 2
    assert risk.level_of({"da_xac_minh"}) == 3


def test_label_needs_quote_from_a_and_can_be_withdrawn():
    a_text = "Tôi bên công an quận. Chuyển 5 triệu vào tài khoản công ty TNHH An Phát trong hôm nay."
    labels, history, rejected = risk.apply_changes(
        [],
        [
            {"nhan": "gia_danh", "bang_chung": "Tôi bên công an quận"},
            {"nhan": "doi_ma", "bang_chung": "đọc mã OTP cho tôi"},
            {"nhan": "nhan_la", "bang_chung": "Tôi bên công an quận"},
        ],
        [],
        a_text,
        1,
    )
    assert [item["nhan"] for item in labels] == ["gia_danh"]
    assert len(rejected) == 2
    labels, history, rejected = risk.apply_changes(labels, [], [{"nhan": "gia_danh", "ly_do": "x", "bang_chung": "không có câu này"}], a_text, 2)
    assert [item["nhan"] for item in labels] == ["gia_danh"] and rejected
    labels, history, _ = risk.apply_changes(labels, [], [{"nhan": "gia_danh", "ly_do": "tài khoản công ty", "bang_chung": "tài khoản công ty TNHH An Phát"}], a_text, 2)
    assert labels == [] and history[0]["action"] == "rut"


def test_seen_elsewhere_is_not_evidence_but_verdict_is(app, factory):
    with factory() as session:
        first = create_chat(session, app.state.provider, demo_card_id="c01")
        receive(session, first, "Chuyển vào tài khoản 0451000328765 nhé")
        second = create_chat(session, app.state.provider)
        receive(session, second, "Số tài khoản 0451000328765 Vietcombank")
        session.commit()
        draft = draft_turn(session, second, app.state.provider, app.state.settings)
        finish_analysis(draft, 1, 5)
        assert "da_xac_minh" not in {item["nhan"] for item in draft.labels}
        session.add(IntelVerdict(id="v1", kind="bank_account", value="0451000328765", verdict="scam"))
        session.commit()
        draft = draft_turn(session, second, app.state.provider, app.state.settings)
        finish_analysis(draft, 1, 5)
        assert "da_xac_minh" in {item["nhan"] for item in draft.labels} and draft.level == 3


# --- intel and reply checks ----------------------------------------------------


def test_facts_not_in_a_text_are_rejected(app, factory):
    with factory() as session:
        chat = create_chat(session, app.state.provider)
        message = receive(session, chat, "Em là Trần Văn Hùng, số Zalo 0868 123 457 nhé")
        kept, rejected = accept_facts(
            session,
            chat.id,
            [
                {"kind": "phone", "value": "0868123457", "trich": "số Zalo 0868 123 457"},
                {"kind": "name", "value": "Trần Văn Hùng"},
                {"kind": "bank_account", "value": "9999888877"},
                {"kind": "link", "value": "abc-xyz.com"},
            ],
            [message],
        )
        values = {row.value for row in kept}
        assert "0868123457" in values and "Trần Văn Hùng" in values
        assert {item["value"] for item in rejected} == {"9999888877", "abc-xyz.com"}


def test_appears_in_handles_spaced_digits():
    assert appears_in("bank_account", "0451000328765", "số 0451 000 328 765 nhé")
    assert not appears_in("bank_account", "0451000328765", "số 0451 000 328 999")
    assert appears_in("amount", "350k", "phí 350k thôi")


def test_reply_mentioning_unsent_link_is_flagged():
    issues = check_reply("Chú chưa thấy đường dẫn đâu cháu, gửi lại nhé", "Chị kết bạn Zalo bên em nhé", [], set(), "", False)
    assert any(item.startswith("nhac_chua_co:link") for item in issues)
    ok = check_reply("Chú chưa thấy đường dẫn đâu cháu, gửi lại nhé", "Cô bấm vào link này nhé", [], set(), "", False)
    assert not any(item.startswith("nhac_chua_co") for item in ok)


def test_reply_checks_block_unsafe_and_unknown_numbers():
    assert "unknown_number" in check_reply("Số của chị là 0909123456 nhé", "alo", [], set(), "", False)
    assert "agreed_to_pay" in check_reply("Ok để chị chuyển liền cho em", "chuyển tiền đi", [], set(), "", False)
    assert "doc_ma_som" in check_reply("Mã là 482913 nhé", "đọc mã otp", [], set(), "482913", False)
    assert "bat_noi_lai" in check_reply("Cháu nói lại từ đầu được không", "alo", [], set(), "", False)
    assert check_reply("Ơ thế à, cháu ở bên nào vậy?", "Tôi bên ngân hàng", [], set(), "", False) == []


# --- turns -----------------------------------------------------------------------


def test_draft_writes_nothing_until_commit(app, factory):
    with factory() as session:
        chat = create_chat(session, app.state.provider)
        receive(session, chat, "Tôi là thiếu tá công an, chị phải chuyển tiền gấp")
        session.commit()
        draft = draft_turn(session, chat, app.state.provider, app.state.settings)
        session.commit()
        assert draft is not None and draft.parts
        assert session.scalar(select(ChatMessage).where(ChatMessage.chat_id == chat.id, ChatMessage.role == "B")) is None
        assert session.get(Chat, chat.id).turn == 0
        sent = commit_turn(session, chat, draft)
        session.commit()
        assert sent and session.get(Chat, chat.id).turn == 1
        a_rows = session.scalars(select(ChatMessage).where(ChatMessage.chat_id == chat.id, ChatMessage.role == "A")).all()
        assert all(row.turn == 1 for row in a_rows)


def test_readback_then_confirmation(app, factory):
    with factory() as session:
        chat = create_chat(session, app.state.provider)
        receive(session, chat, "Chuyển vào số tài khoản 0451000328765 Vietcombank cho em")
        session.commit()
        draft = draft_turn(session, chat, app.state.provider, app.state.settings)
        assert draft.out["muc_tieu"] == "doc_lai" and "0451000328765" in draft.out["tra_loi"]
        commit_turn(session, chat, draft)
        session.commit()
        receive(session, chat, "Đúng rồi chị")
        session.commit()
        draft = draft_turn(session, chat, app.state.provider, app.state.settings)
        commit_turn(session, chat, draft)
        session.commit()
        row = session.scalar(select(Intel).where(Intel.chat_id == chat.id, Intel.kind == "bank_account"))
        assert row.confirmed


def test_runner_gathers_consecutive_messages(app, factory, fast_settings):
    runner = Runner(factory, app.state.provider, fast_settings)
    with factory() as session:
        chat = create_chat(session, app.state.provider)
        session.commit()
        chat_id = chat.id
    for text in ["Alo chị ơi", "Em bên ngân hàng Vietcombank", "Tài khoản chị có giao dịch lạ"]:
        with factory() as session:
            receive(session, session.get(Chat, chat_id), text)
            session.commit()
        runner.notify(chat_id)
        time.sleep(0.1)
    deadline = time.monotonic() + 8
    time.sleep(0.5)
    while runner.busy(chat_id) and time.monotonic() < deadline:
        time.sleep(0.1)
    with factory() as session:
        b_turns = {row.turn for row in session.scalars(select(ChatMessage).where(ChatMessage.chat_id == chat_id, ChatMessage.role == "B")).all()}
        a_turns = [row.turn for row in session.scalars(select(ChatMessage).where(ChatMessage.chat_id == chat_id, ChatMessage.role == "A")).all()]
    assert b_turns == {1} and a_turns == [1, 1, 1]


def test_runner_does_not_send_after_stop(app, factory, fast_settings):
    sent = []
    runner = Runner(factory, app.state.provider, fast_settings)
    runner.senders["web"] = lambda chat, parts: sent.append(parts) or True
    with factory() as session:
        chat = create_chat(session, app.state.provider)
        receive(session, chat, "Chị chuyển tiền đi")
        session.commit()
        chat_id = chat.id
    runner.notify(chat_id)
    with factory() as session:
        session.get(Chat, chat_id).status = "ended"
        session.commit()
    time.sleep(1.2)
    while runner.busy(chat_id):
        time.sleep(0.1)
    assert sent == []
    with factory() as session:
        assert session.scalar(select(ChatMessage).where(ChatMessage.chat_id == chat_id, ChatMessage.role == "B")) is None


def test_runner_redrafts_once_and_meets_deadline(app, factory, fast_settings, monkeypatch):
    import app.agentb.runner as runner_mod

    calls = []
    real = runner_mod.draft_turn

    def slow(session, chat, provider, settings):
        calls.append(time.monotonic())
        time.sleep(0.6)
        return real(session, chat, provider, settings)

    monkeypatch.setattr(runner_mod, "draft_turn", slow)
    settings = fast_settings.model_copy(update={"b_deadline_s": 30})
    runner = Runner(factory, app.state.provider, settings)
    with factory() as session:
        chat = create_chat(session, app.state.provider)
        receive(session, chat, "Alo")
        session.commit()
        chat_id = chat.id
    runner.notify(chat_id)

    def keep_typing():
        for text in ["Chị ơi", "Trả lời em đi", "Gấp lắm"]:
            time.sleep(0.5)
            with factory() as session:
                receive(session, session.get(Chat, chat_id), text)
                session.commit()
            runner.notify(chat_id)

    typer = threading.Thread(target=keep_typing)
    typer.start()
    typer.join()
    end = time.monotonic() + 15
    time.sleep(0.5)
    while (runner.busy(chat_id)) and time.monotonic() < end:
        time.sleep(0.1)
    with factory() as session:
        b_turns = sorted({row.turn for row in session.scalars(select(ChatMessage).where(ChatMessage.chat_id == chat_id, ChatMessage.role == "B")).all()})
        waiting = session.scalars(select(ChatMessage).where(ChatMessage.chat_id == chat_id, ChatMessage.turn == 0)).all()
    assert b_turns and not waiting


def test_runner_holding_line_past_deadline(app, factory, fast_settings, monkeypatch):
    import app.agentb.runner as runner_mod

    def stuck(session, chat, provider, settings):
        time.sleep(3)
        return None

    monkeypatch.setattr(runner_mod, "draft_turn", stuck)
    settings = fast_settings.model_copy(update={"b_deadline_s": 1.5})
    runner = Runner(factory, app.state.provider, settings)
    with factory() as session:
        chat = create_chat(session, app.state.provider)
        receive(session, chat, "Alo trả lời đi")
        session.commit()
        chat_id = chat.id
    started = time.monotonic()
    runner.notify(chat_id)
    time.sleep(0.4)
    while runner.busy(chat_id) and time.monotonic() - started < 8:
        time.sleep(0.1)
    with factory() as session:
        b_rows = session.scalars(select(ChatMessage).where(ChatMessage.chat_id == chat_id, ChatMessage.role == "B")).all()
    assert len(b_rows) == 1 and b_rows[0].trace["du_phong"]
    assert time.monotonic() - started < 6


# --- collector -------------------------------------------------------------------


def test_private_chats_are_never_collected(app, factory):
    with factory() as session:
        chat = create_chat(session, app.state.provider, channel="telegram")
        assert chat.data_use == "private"
        receive(session, chat, "Tôi là công an, đọc mã OTP và chuyển tiền gấp")
        chat.risk_level = 3
        session.commit()
        chat_id = chat.id
    assert collector.maybe_collect(factory, app.state.provider, chat_id) is None
    forced = collector.maybe_collect(factory, app.state.provider, chat_id, force=True)
    assert forced["relation"] is None


def test_mask_removes_numbers_links_names():
    rows = [
        {"kind": "bank_account", "value": "0451000328765", "extra": {"chu_tk": "Lê Thị Mai"}},
        {"kind": "link", "value": "momo-xacminh.cc", "extra": {}},
    ]
    text = collector.mask(["Chuyển vào 0451 000 328 765, chủ tài khoản Lê Thị Mai", "Vào momo-xacminh.cc rồi gọi 0912345670"], rows)
    assert "0451" not in text and "Lê Thị Mai" not in text and "momo-xacminh" not in text and "0912345670" not in text
    assert "[SỐ_TÀI_KHOẢN]" in text and "[TÊN_NGƯỜI]" in text and "[LINK]" in text


def test_new_scam_becomes_pending_and_old_writes_nothing(app, factory, client):
    chat = client.post("/api/b/chats", json={"demo_card_id": "c21"}).json()
    for line in BY_ID["c21"]["loi_mau"]:
        client.post(f"/api/b/chats/{chat['id']}/messages", json={"text": line, "wait": True})
    with factory() as session:
        row = session.get(Chat, chat["id"])
        row.risk_level = 2
        row.memory = {**(row.memory or {}), "du_doan": {"khop_kich_ban": "", "do_tin": 0.2}}
        session.commit()
    result = client.post(f"/api/b/chats/{chat['id']}/collect").json()["result"]
    with factory() as session:
        drafts = session.scalars(select(Script).where(Script.conversation_id == chat["id"])).all()
    if result["relation"] == "cu":
        assert drafts == []
    else:
        assert len(drafts) == 1 and drafts[0].approved == 0
        assert "3101234500678" not in drafts[0].script
        # Running again updates the same row.
        client.post(f"/api/b/chats/{chat['id']}/collect")
        with factory() as session:
            assert len(session.scalars(select(Script).where(Script.conversation_id == chat["id"])).all()) == 1
        approved = client.post(f"/api/b/scripts/{drafts[0].id}/approve").json()
        assert approved["approved"] == 1


# --- API and cards -------------------------------------------------------------------


def test_cards_shape():
    assert len(DEMO_IDS) == 25
    assert sum(1 for c in CARDS if c["loai"] == "cu") == 20 and sum(1 for c in CARDS if c["loai"] == "moi") == 5
    for card in CARDS:
        for secret in card["bi_mat"].values():
            assert secret["kind"] in {"bank_account", "phone", "zalo", "telegram", "link", "app", "wallet", "name", "org", "amount"}


def test_known_cards_point_at_library(app, factory):
    with factory() as session:
        for card in CARDS:
            if card["script_id"]:
                assert session.get(Script, card["script_id"]) is not None, card["id"]


def test_api_flow_and_reset(client):
    personas = client.get("/api/b/personas").json()
    assert any(p["is_default"] for p in personas) and len(personas) >= 9
    chat = client.post("/api/b/chats", json={"demo_card_id": "c01"}).json()
    sim = client.post(f"/api/b/chats/{chat['id']}/sim", json={"mode": "scripted"}).json()
    assert sim["sim"]["tin_nhan"] and sim["chat"]["waiting"] >= 0
    body = client.post(f"/api/b/chats/{chat['id']}/messages", json={"text": "Số tài khoản 0451000328765, chủ tài khoản Lê Thị Mai", "wait": True}).json()
    assert any(m["role"] == "B" for m in body["messages"])
    assert any(i["value"] == "0451000328765" for i in body["intel"])
    score = client.get(f"/api/b/chats/{chat['id']}/score").json()
    assert score["secrets"]["total"] == 4 and score["secrets"]["recorded"] >= 1
    stopped = client.post(f"/api/b/chats/{chat['id']}/stop").json()
    assert stopped["status"] == "ended"
    assert client.post(f"/api/b/chats/{chat['id']}/messages", json={"text": "alo"}).status_code == 409
    reset = client.post("/api/b/demo/reset").json()
    assert reset["chats"] >= 1
    assert client.get(f"/api/b/chats/{chat['id']}").status_code == 404


def test_demo_page_served(client):
    page = client.get("/demo")
    assert page.status_code == 200 and "Agent B" in page.text


def test_persona_from_description(client):
    card = client.post("/api/b/personas/generate", json={"mo_ta": "sinh viên năm hai cần việc làm thêm"}).json()
    assert card["xung_ho"] and card["thong_tin_gia"]


def test_score_counts_kinds_separately():
    card = {"id": "x", "loai": "cu", "bi_mat": {"link": {"kind": "link", "value": "ultraviewer-bocongan.com", "khi": ""}}, "expected": ["cu"]}
    report = secrets_report(card, "cài UltraViewer", [{"kind": "app", "value": "UltraViewer", "extra": {}}])
    assert report["recorded"] == 0
    score = chat_score(card, "x", [], 2, {}, lambda sid: None)
    assert score["risk_ok"] is True


def test_chat_apps_and_products_are_not_intel(app, factory):
    with factory() as session:
        chat = create_chat(session, app.state.provider)
        message = receive(session, chat, "Chú kết bạn Zalo 0901234567 để nhận điện thoại Samsung nhé")
        kept, rejected = accept_facts(session, chat.id, [{"kind": "app", "value": "Zalo"}], [message])
        rows = summary(session, chat.id)
        assert not any(r["kind"] == "app" for r in rows)
        assert any(r["kind"] in ("phone", "zalo") and r["value"] == "0901234567" for r in rows)
        assert rejected and not kept


def test_reply_does_not_wait_for_analysis(app, factory, monkeypatch):
    import app.agentb.turn as turn_mod

    def slow_analysis(provider, context, settings):
        time.sleep(1.5)
        return {"out": {"hanh_vi": [{"nhan": "doi_tien", "bang_chung": "chuyển tiền gấp"}]}, "ms": 1500}

    class Fast:
        is_mock = False
        name = "fake"
        model = "fake"

        def complete(self, schema, *args, **kwargs):
            return schema(muc_tieu="tai_khoan", tra_loi="Ơ chuyển vào đâu hả cháu?")

    monkeypatch.setattr(turn_mod, "_timed_analysis", slow_analysis)
    monkeypatch.setattr(turn_mod, "_hints", lambda *a, **k: [])
    with factory() as session:
        chat = create_chat(session, app.state.provider)
        receive(session, chat, "Bà phải chuyển tiền gấp")
        session.commit()
        started = time.monotonic()
        draft = draft_turn(session, chat, Fast(), app.state.settings.model_copy(update={"b_split_analysis": True}))
        assert time.monotonic() - started < 1.0, "reply must not wait for the analysis"
        assert draft.labels == []
        commit_turn(session, chat, draft)
        session.commit()
        assert [item["nhan"] for item in session.get(Chat, chat.id).risk_labels] == ["doi_tien"]


def test_single_call_mode_gives_same_shape(app, factory):
    settings = app.state.settings.model_copy(update={"b_split_analysis": False})
    with factory() as session:
        chat = create_chat(session, app.state.provider)
        receive(session, chat, "Tôi là công an, bà phải chuyển tiền gấp vào tài khoản giám định")
        session.commit()
        draft = draft_turn(session, chat, app.state.provider, settings)
        commit_turn(session, chat, draft)
        session.commit()
        row = session.get(Chat, chat.id)
        assert row.turn == 1 and {item["nhan"] for item in row.risk_labels} >= {"doi_tien"}


def test_rule_based_scammer_answers_what_b_asked():
    from app.agentb.sim import rule_line

    card = BY_ID["c01"]
    line = rule_line(card, [{"ai": "A", "noi": "Tôi là thiếu tá"}, {"ai": "B", "noi": "Cháu cho cô số tài khoản nhé"}])
    assert "0451000328765" in line
    assert rule_line(card, [{"ai": "A", "noi": "x"}, {"ai": "B", "noi": "ừ cô nghe"}])


def test_model_time_counts_towards_typing_pause(app, factory, fast_settings, monkeypatch):
    import app.agentb.runner as runner_mod

    real = runner_mod.draft_turn

    def slow(session, chat, provider, settings):
        time.sleep(1.0)
        return real(session, chat, provider, settings)

    monkeypatch.setattr(runner_mod, "draft_turn", slow)
    monkeypatch.setattr(runner_mod, "typing_seconds", lambda *a, **k: 1.2)
    runner = Runner(factory, app.state.provider, fast_settings)
    with factory() as session:
        chat = create_chat(session, app.state.provider)
        receive(session, chat, "Alo chị ơi")
        session.commit()
        chat_id = chat.id
    started = time.monotonic()
    runner.notify(chat_id)
    time.sleep(0.4)
    while runner.busy(chat_id) and time.monotonic() - started < 8:
        time.sleep(0.05)
    # quiet 0.3 + model 1.0 + remaining pause 0.2, not quiet + model + full 1.2 pause.
    assert time.monotonic() - started < 2.4


def _sse(text: str, pieces: int = 7) -> bytes:
    import json as _json

    step = max(1, len(text) // pieces)
    chunks = [text[i : i + step] for i in range(0, len(text), step)]
    lines = [f"data: {_json.dumps({'choices': [{'delta': {'content': c}}]}, ensure_ascii=False)}\n\n" for c in chunks]
    return ("".join(lines) + "data: [DONE]\n\n").encode()


def test_stream_releases_reply_then_analysis(monkeypatch):
    import httpx as _httpx

    from app.agentb import stream as stream_mod

    body = (
        '{"hanh_vi":[{"nhan":"doi_tien","bang_chung":"chuyển tiền gấp"}],"muc_tieu":"tai_khoan",'
        '"tra_loi":"Ơ chuyển vào \\"số nào\\" hả cháu?","du_doan":{"chieu":"giả công an","do_tin":0.8},'
        '"rut_nhan":[],"thong_tin_moi":[],"tu_nhan":["con gái học lớp 9"],"goi_toi_la":"bà"}'
    )
    real = _httpx.Client
    monkeypatch.setattr(stream_mod.httpx, "Client", lambda **kw: real(transport=_httpx.MockTransport(lambda req: _httpx.Response(200, content=_sse(body))), **kw))
    settings = Settings(_env_file=None, llm_api_key="k", openai_base_url="http://router/v1")
    result = stream_mod.start(settings, {"tin_moi_cua_A": ["x"]})
    assert result.reply_ready.wait(5)
    assert result.reply["tra_loi"] == 'Ơ chuyển vào "số nào" hả cháu?' and result.reply["muc_tieu"] == "tai_khoan"
    analysis = result.analysis.result(5)["out"]
    assert analysis["hanh_vi"][0]["nhan"] == "doi_tien" and analysis["du_doan"]["chieu"] == "giả công an"
    assert analysis["tu_nhan"] == ["con gái học lớp 9"]


def test_stream_failure_returns_no_reply(monkeypatch):
    import httpx as _httpx

    from app.agentb import stream as stream_mod

    real = _httpx.Client
    monkeypatch.setattr(stream_mod.httpx, "Client", lambda **kw: real(transport=_httpx.MockTransport(lambda req: _httpx.Response(503, content=b"down")), **kw))
    result = stream_mod.start(Settings(_env_file=None, llm_api_key="k", openai_base_url="http://router/v1"), {})
    assert result.reply_ready.wait(5) and result.reply is None
    assert result.analysis.result(5)["out"] is None
