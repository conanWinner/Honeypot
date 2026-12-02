"""Xưng hô of agent B (app/agentb/address.py). Runs on the mock provider."""

import pytest

from app.agentb.address import check, detect, plan
from app.agentb.chats import create_chat, receive
from app.agentb.personas import DEFAULT_ID, DEFAULT_PROFILE, normalize_card
from app.agentb.turn import commit_turn, draft_turn, finish_analysis

YOUNG_MAN = {"ten": "Thắng", "xung_ho": "tôi", "goi_nguoi_la": "anh", "tuoi": 22, "gioi": "nam"}
OLD_MAN = {"ten": "Sáu", "xung_ho": "tôi", "goi_nguoi_la": "cháu", "tuoi": 68, "gioi": "nam"}
TAX = "Chào chị, tôi bên Chi cục Thuế. Hộ kinh doanh của chị phải chuyển sang kê khai. Chị cài ứng dụng hóa đơn điện tử."


@pytest.mark.parametrize(
    "text, goi_b, a_self",
    [
        (TAX, "chị", "tôi"),
        ("Alo em bên bưu điện ạ, chú có bưu phẩm bị giữ, chú vui lòng xác nhận giúp em", "chú", "em"),
        ("Ông ơi cháu là nhân viên BHXH, ông có khoản trợ cấp chưa nhận", "ông", ""),
        ("Chúc mừng bạn đã trúng thưởng, bạn bấm link để nhận", "bạn", ""),
        ("Em ơi, anh bên shop đây, đơn của em bị lỗi thanh toán", "em", "anh"),
        ("Anh/chị vui lòng cập nhật thông tin tài khoản", "", ""),
    ],
)
def test_detect(text, goi_b, a_self):
    seen = detect(text)
    assert (seen["goi_B"], seen["A_xung"]) == (goi_b, a_self)


def test_generic_card_becomes_who_a_thinks_it_is():
    p, card = plan(DEFAULT_PROFILE, DEFAULT_ID, "Ông ơi cháu là nhân viên BHXH, ông có khoản trợ cấp", {})
    assert (p["toi_xung"], p["goi_A"]) == ("ông", "cháu")
    assert card["gioi"] == "nam" and card["tuoi"] >= 60 and "Thị" not in card["thong_tin_gia"]["ho_ten"]
    p, card = plan(DEFAULT_PROFILE, DEFAULT_ID, TAX, {})
    assert (p["toi_xung"], p["goi_A"]) == ("chị", "em")


def test_fixed_card_keeps_identity_when_a_guesses_wrong():
    p, card = plan(YOUNG_MAN, "tu-mo-ta", TAX, {})
    assert p["toi_xung"] == "tôi" and p["goi_A"] == "anh"
    assert card["gioi"] == "nam"
    p, _ = plan(OLD_MAN, "ong-sau", "Ông ơi cháu là nhân viên BHXH", {})
    assert (p["toi_xung"], p["goi_A"]) == ("ông", "cháu")


def test_plan_is_locked_once_a_has_addressed_b():
    p, _ = plan(DEFAULT_PROFILE, DEFAULT_ID, TAX, {})
    later, _ = plan(DEFAULT_PROFILE, DEFAULT_ID, TAX + " Em ơi làm nhanh lên", {"xung_ho": p})
    assert later["toi_xung"] == "chị"


def test_check_flags_mirrored_address():
    p, _ = plan(DEFAULT_PROFILE, DEFAULT_ID, TAX, {})
    assert check("Tôi hiểu rồi, chị. Tôi chưa rõ ứng dụng nào", p)
    assert check("Anh cho chị xin tên nhé", p)
    assert not check("Tên app chị ghi lại rồi, em chỉ chị tải ở đâu nhé?", p)
    assert not check("Ơ vậy em, chị lo quá, con chị bảo đừng cài linh tinh", p)


def test_generated_card_gets_single_words():
    card = normalize_card({"xung_ho": "Tôi", "goi_nguoi_la": "Anh/chị", "gioi": "Nam"})
    assert (card["xung_ho"], card["goi_nguoi_la"], card["gioi"]) == ("tôi", "anh", "nam")


def test_turn_uses_plan_and_saves_adapted_card(app):
    provider, settings = app.state.provider, app.state.settings
    with app.state.Session() as session:
        chat = create_chat(session, provider, persona_id=DEFAULT_ID, data_use="private")
        receive(session, chat, "Ông ơi cháu là nhân viên BHXH, ông có khoản trợ cấp chưa nhận")
        session.commit()
        draft = draft_turn(session, chat, provider, settings)
        assert draft.trace["xung_ho"]["toi_xung"] == "ông"
        assert "ông" in draft.parts[0].lower() or "cháu" in draft.parts[0].lower()
        finish_analysis(draft, 1, 5)
        commit_turn(session, chat, draft)
        session.commit()
        assert chat.persona_snapshot["gioi"] == "nam"
        assert chat.memory["xung_ho"]["khoa"] is True
