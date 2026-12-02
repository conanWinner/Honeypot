"""Regressions from the Codex review (02/12/2026). Each test reproduces one reported case."""

import time

from sqlalchemy import select

from app.agent.policy import inspect_outbound
from app.agentb import runner as runner_mod
from app.agentb import turn as turn_mod
from app.agentb.address import check, plan
from app.agentb.chats import create_chat, receive
from app.agentb.intel import accept_facts, note_confirmations
from app.agentb.personas import DEFAULT_ID, DEFAULT_PROFILE
from app.agentb.runner import PartialSend, Runner
from app.agentb.schemas import BTurn
from app.config import Settings
from app.llm.base import LLMError
from app.models import Chat, ChatMessage, Intel


class _GuardDown:
    is_mock = False
    name = "fake"

    def complete(self, *args, **kwargs):
        raise LLMError("guard model unavailable")


def test_1_guard_error_blocks_instead_of_allowing():
    ok, safe = turn_mod._guard(_GuardDown(), "Tôi mở app ngân hàng rồi, giờ làm gì tiếp?", "Chị mở app ngân hàng đi")
    assert ok is False and safe == ""


def _fast():
    return Settings(_env_file=None, llm_provider="mock", b_quiet_s=0.05, b_gather_max_s=0.5, b_typing_scale=0, b_deadline_s=10)


def test_2a_stopped_chat_is_not_restarted(app, monkeypatch):
    factory = app.state.Session
    with factory() as session:
        chat = create_chat(session, app.state.provider, data_use="private")
        receive(session, chat, "Chị chuyển tiền đi")
        chat.status = "ended"
        session.commit()
        chat_id = chat.id
    runner = Runner(factory, app.state.provider, _fast())
    started = []
    monkeypatch.setattr(runner, "notify", lambda cid: started.append(cid))
    runner._work(chat_id)
    assert started == []


def test_2b_partial_send_records_only_what_went_out(app, monkeypatch):
    factory = app.state.Session
    with factory() as session:
        chat = create_chat(session, app.state.provider, data_use="private")
        receive(session, chat, "Chị chuyển 2 triệu vào tài khoản 0123456789 nhé")
        session.commit()
        chat_id = chat.id
    monkeypatch.setattr(turn_mod, "_split", lambda reply, seed: ["Phần một nhé.", "Phần hai nhé."])
    runner = Runner(factory, app.state.provider, _fast())
    calls = []

    def sender(chat, parts):
        calls.append(list(parts))
        raise PartialSend(1)

    runner.senders["web"] = sender
    time.sleep(0.1)
    assert runner._one_turn(chat_id) is True
    with factory() as session:
        b_rows = session.scalars(select(ChatMessage).where(ChatMessage.chat_id == chat_id, ChatMessage.role == "B")).all()
        assert [row.content for row in b_rows] == ["Phần một nhé."]
        assert not turn_mod.unanswered(session, chat_id)
    # Nothing left to answer, so no second attempt resends part one.
    assert runner._one_turn(chat_id) is False and len(calls) == 1


def test_3_negation_does_not_confirm_and_bank_name_needs_evidence(app):
    factory = app.state.Session
    with factory() as session:
        chat = create_chat(session, app.state.provider, data_use="private")
        first = receive(session, chat, "Chị chuyển vào số 1234567890 nhé")
        session.flush()
        kept, rejected = accept_facts(session, chat.id, [{"kind": "bank_account", "value": "1234567890", "ngan_hang": "Vietcombank"}], [first])
        assert kept and "ngan_hang" not in (kept[0].extra or {})
        assert any(item["kind"] == "ngan_hang" for item in rejected)
        later = receive(session, chat, "Không đúng, để tôi kiểm tra lại số 1234567890")
        session.flush()
        assert note_confirmations(session, chat.id, [later], ["1234567890"]) == []
        assert not session.scalars(select(Intel).where(Intel.chat_id == chat.id)).one().confirmed
        session.rollback()


def test_4_known_number_with_extra_digits_is_unknown():
    assert "unknown_number" in inspect_outbound("Số 123456789099 đúng không?", {"1234567890"}, None)
    # Reading back the last digits of a known number is still fine.
    assert "unknown_number" not in inspect_outbound("Đuôi 7890 đúng không?", {"1234567890"}, None)


def test_5_reversed_address_and_guess_update():
    p, _ = plan(DEFAULT_PROFILE, DEFAULT_ID, "Chào chị, tôi bên Chi cục Thuế. Chị cài ứng dụng.", {})
    assert (p["toi_xung"], p["goi_A"]) == ("chị", "em")
    assert any(i.startswith("xung_ho_dao") for i in check("Em hiểu rồi chị…", p))
    assert check("Chị hiểu rồi em, em gửi chị tên app nhé", p) == []
    young = {"ten": "Thắng", "xung_ho": "tôi", "goi_nguoi_la": "", "tuoi": 22, "gioi": "nam"}
    guess, _ = plan(young, "x", "Chào em, đơn hàng của em bị lỗi", {})
    assert guess["goi_A"] == "anh" and guess["doan"]
    later, _ = plan(young, "x", "Chào em, đơn hàng của em bị lỗi. Chị là Lan bên shop nhé", {"xung_ho": guess})
    assert later["goi_A"] == "chị"


class _BadDraft:
    """Every draft breaks a hard rule, so B falls back."""

    is_mock = False
    name = "fake"

    def complete(self, schema, *args, **kwargs):
        if schema is BTurn:
            return BTurn(tra_loi="Chị chuyển tiền xong rồi em nhé", tu_nhan=["chị có hai con nhỏ"], muc_tieu="tai_khoan", goi_toi_la="chị")
        raise LLMError("no other calls")


def test_6_memory_ignores_a_rejected_draft(app):
    settings = Settings(_env_file=None, llm_provider="mock", b_split_analysis=False)
    with app.state.Session() as session:
        chat = create_chat(session, app.state.provider, data_use="private")
        receive(session, chat, "Chào chị, chị chuyển tiền phí hồ sơ ngay nhé")
        session.commit()
        draft = turn_mod.draft_turn(session, chat, _BadDraft(), settings)
        assert draft.fallback
        assert not draft.memory.get("tu_nhan")
        assert draft.memory["muc_tieu"][-1] == "tu_nhien"
        turn_mod.finish_analysis(draft, 1, 1)
        assert not draft.memory.get("tu_nhan")
        session.rollback()
