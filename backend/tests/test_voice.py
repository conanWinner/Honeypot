"""Writing style by age (app/agentb/voice.py)."""

from app.agent.humanize import humanize
from app.agentb.address import corrected
from app.agentb.voice import band, hints, style_for


def test_band_by_age():
    assert [band(a) for a in (70, 50, 30, 18, "")] == ["gia", "trung", "tre", "teen", "trung"]


def test_sample_persona_keeps_its_own_style():
    assert style_for({"tuoi": 20}, "ong-sau")["elder"] is True


def test_region_adds_particles():
    style = style_for({"tuoi": 30, "vung": "miền Tây"})
    assert "miền Nam" in style["habits"] and "nha" in style["particles"]


def test_hints_fill_in_self_word():
    out = hints(style_for({"tuoi": 70}), "ông")
    assert out["toi_da_ky_tu"] == 120 and all("{" not in line for line in out["vi_du"]) and any("ông" in line.lower() for line in out["vi_du"])


def test_teen_typing_is_lowercase_and_short_words_digits_kept():
    style = style_for({"tuoi": 18})
    seen = [humanize("Không biết phí gì mà nhiều vậy, số 0936000555 đúng không?", "", [], seed=f"c{i}:1", style=style) for i in range(12)]
    assert all(line[0].islower() for line in seen)
    assert any(" ko " in f" {line} " or "j" in line.split() or "z" in line.split() for line in seen)
    assert all("0936000555" in line for line in seen)


def test_some_elder_chats_drop_diacritics_and_correction_still_detected():
    style = style_for({"tuoi": 70})
    seen = [humanize("Ông là đàn ông mà cháu, không phải chị.", "", [], seed=f"c{i}:1", style=style) for i in range(40)]
    plain = [line for line in seen if "dan ong" in line]
    assert 0 < len(plain) < len(seen)
    assert all(corrected(line) for line in seen)


def test_older_people_type_slower():
    from app.agentb.runner import typing_seconds

    parts = ["Cháu cho ông xin số tài khoản để ông ghi lại nhé"]
    old = typing_seconds("", parts, {"tuoi": 72, "ranh_cong_nghe": "vừa"}, 1.0)
    young = typing_seconds("", parts, {"tuoi": 18, "ranh_cong_nghe": "vừa"}, 1.0)
    assert old > young * 1.5
