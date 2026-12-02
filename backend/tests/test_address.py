"""Xưng hô of agent B (app/agentb/address.py). Runs on the mock provider."""

import re

import pytest

from app.agentb.address import check, correction_line, corrected, detect, plan
from app.agentb.chats import create_chat, receive
from app.agentb.personas import DEFAULT_ID, DEFAULT_PROFILE, normalize_card, owner_profile, parse_age, parse_gender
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
    assert card["gioi"] == "nữ" and "Thị" in card["thong_tin_gia"]["ho_ten"]


def test_generic_card_stays_neutral_until_a_addresses_it():
    p, card = plan(DEFAULT_PROFILE, DEFAULT_ID, "Thông báo: tài khoản sẽ bị khóa trong 24h. Truy cập link để xác minh.", {})
    assert (p["toi_xung"], p["goi_A"], p["khoa"]) == ("tôi", "", False)
    assert check("Tài khoản nào bị khóa vậy, tôi không hiểu", p) == []
    assert check("Anh ơi tài khoản nào bị khóa vậy", p)
    later, _ = plan(DEFAULT_PROFILE, DEFAULT_ID, "Thông báo khóa tài khoản. Bà ơi bà bấm link giúp cháu", {"xung_ho": p})
    assert (later["toi_xung"], later["goi_A"]) == ("bà", "cháu")


def test_fixed_card_keeps_identity_and_corrects_once():
    p, card = plan(YOUNG_MAN, "tu-mo-ta", TAX, {})
    assert (p["toi_xung"], p["goi_A"]) == ("anh", "em") and p["dinh_chinh"]
    assert card["gioi"] == "nam"
    # Required: a reply without the correction is redone.
    assert "chua_dinh_chinh" in check("Em bên Chi cục nào vậy?", p)
    # "đàn ông" is not the address word "ông" (bug seen in the 02/12 demo).
    assert check("Anh là đàn ông mà, không phải chị. Em ở chi cục thuế nào vậy?", p) == []
    assert check("Anh là con trai mà em, đâu phải chị. Em bên Chi cục nào?", p) == []
    # Until B has corrected A, the next turn still has to.
    pending, _ = plan(YOUNG_MAN, "tu-mo-ta", TAX, {"xung_ho": p})
    assert pending["dinh_chinh"]
    again, _ = plan(YOUNG_MAN, "tu-mo-ta", TAX, {"xung_ho": p, "da_dinh_chinh": True})
    assert again["dinh_chinh"] == "" and again["toi_xung"] == "anh"
    assert check("Chị hiểu rồi em", again)
    line = correction_line(p, YOUNG_MAN)
    assert corrected(line) and check(line, p) == [], line
    p, _ = plan(OLD_MAN, "ong-sau", "Ông ơi cháu là nhân viên BHXH", {})
    assert (p["toi_xung"], p["goi_A"], p["dinh_chinh"]) == ("ông", "cháu", "")
    p, _ = plan(OLD_MAN, "ong-sau", "Em ơi, anh bên shop đây", {})
    assert p["toi_xung"] == "ông" and p["dinh_chinh"]
    # "bạn" in a mass message is not a mistake worth correcting.
    p, _ = plan(OLD_MAN, "ong-sau", "Chúc mừng bạn đã trúng thưởng, bạn đóng phí để nhận", {})
    assert (p["toi_xung"], p["goi_A"], p["dinh_chinh"]) == ("ông", "cháu", "")


def test_owner_profile_from_answers():
    card = owner_profile("nam", 65)
    assert (card["gioi"], card["tuoi"], card["xung_ho"], card["goi_nguoi_la"]) == ("nam", 65, "tôi", "")
    assert "Thị" not in card["thong_tin_gia"]["ho_ten"] and not card.get("linh_hoat")
    p, _ = plan(card, "chu-tai-khoan", TAX, {})
    assert p["toi_xung"] == "ông" and p["dinh_chinh"]
    assert parse_gender("Nữ") == "nữ" and parse_gender("đàn ông") == "nam" and parse_gender("ok") == ""
    assert parse_age("65 tuổi") == 65 and parse_age("sinh năm 1960") == 66 and parse_age("không biết") == 0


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
        assert re.search(r"(ông|ong|cháu|chau)", draft.parts[0].lower())
        finish_analysis(draft, 1, 5)
        commit_turn(session, chat, draft)
        session.commit()
        assert chat.persona_snapshot["gioi"] == "nam"
        assert chat.memory["xung_ho"]["khoa"] is True


def test_api_owner_requires_gender_and_age(client):
    bad = client.post("/api/b/chats", json={"owner": {"gioi": "", "tuoi": 0}})
    assert bad.status_code in (400, 422)
    ok = client.post("/api/b/chats", json={"owner": {"gioi": "nam", "tuoi": 70, "mo_ta": "về hưu"}})
    assert ok.status_code == 200
    body = ok.json()
    assert body["persona_id"] == "chu-tai-khoan" and body["persona"]["tuoi"] == 70 and body["persona"]["gioi"] == "nam"


def test_turn_corrects_and_remembers(app):
    provider, settings = app.state.provider, app.state.settings
    with app.state.Session() as session:
        chat = create_chat(session, provider, profile=owner_profile("nam", 50))
        receive(session, chat, TAX)
        session.commit()
        draft = draft_turn(session, chat, provider, settings)
        assert corrected(" ".join(draft.parts)) and draft.memory["da_dinh_chinh"] is True
        finish_analysis(draft, 1, 5)
        commit_turn(session, chat, draft)
        session.commit()
        receive(session, chat, "Chị cài app giúp tôi nhé")
        session.commit()
        second = draft_turn(session, chat, provider, settings)
        assert second.trace["xung_ho"]["toi_xung"] == "anh"
        assert not address_check_needs_correction(second)


def address_check_needs_correction(draft) -> bool:
    return bool((draft.memory.get("xung_ho") or {}).get("dinh_chinh")) and not draft.memory.get("da_dinh_chinh")


def test_old_woman_called_chu_is_ba():
    old_woman = {"ten": "Lụa", "xung_ho": "tôi", "goi_nguoi_la": "", "tuoi": 72, "gioi": "nữ"}
    p, _ = plan(old_woman, "chu-tai-khoan", "Chú ơi cháu bên công an phường, chú có tài khoản liên quan rửa tiền", {})
    assert p["toi_xung"] == "bà" and p["dinh_chinh"]
