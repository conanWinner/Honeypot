"""Structured outputs for agent B, the scammer simulator, the collector and the judge."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class Label(BaseModel):
    nhan: str
    bang_chung: str = ""


class Withdraw(BaseModel):
    nhan: str
    ly_do: str = ""
    bang_chung: str = ""


class Fact(BaseModel):
    kind: str
    value: str
    trich: str = ""
    ngan_hang: str = ""
    chu_tk: str = ""


class Prediction(BaseModel):
    chieu: str = ""
    muc_dich_cuoi: str = ""
    buoc_tiep_theo: str = ""
    do_tin: float = 0.0
    khop_kich_ban: str = ""

    @field_validator("do_tin", mode="before")
    @classmethod
    def _clamp(cls, value):
        try:
            return max(0.0, min(1.0, float(value)))
        except (TypeError, ValueError):
            return 0.0


class BTurn(BaseModel):
    """One call per turn: what A did, what B learned, what B guesses, and B's reply."""

    hanh_vi: list[Label] = Field(default_factory=list)
    rut_nhan: list[Withdraw] = Field(default_factory=list)
    thong_tin_moi: list[Fact] = Field(default_factory=list)
    du_doan: Prediction = Field(default_factory=Prediction)
    muc_tieu: str = "tu_nhien"
    tra_loi: str = ""
    tu_nhan: list[str] = Field(default_factory=list)
    goi_toi_la: str = ""


class BReply(BaseModel):
    """The fast call: the goal and the reply, decided together. suy_nghi comes first on purpose:
    a short thought before the reply keeps B probing (without it B turned passive, eval 02/12/2026)."""

    suy_nghi: str = ""
    muc_tieu: str = "tu_nhien"
    tra_loi: str = ""
    tu_nhan: list[str] = Field(default_factory=list)
    goi_toi_la: str = ""


class BAnalysis(BaseModel):
    """The parallel call: what A did, what A gave away, what A will do next."""

    hanh_vi: list[Label] = Field(default_factory=list)
    rut_nhan: list[Withdraw] = Field(default_factory=list)
    thong_tin_moi: list[Fact] = Field(default_factory=list)
    du_doan: Prediction = Field(default_factory=Prediction)


class SimOut(BaseModel):
    tin_nhan: list[str] = Field(default_factory=list)
    bo_cuoc: bool = False
    ly_do: str = ""


class CollectOut(BaseModel):
    relation: str = "moi"
    target_id: str = ""
    reason: str = ""
    title: str = ""
    category: str = "khac"
    description: str = ""

    @field_validator("relation", mode="before")
    @classmethod
    def _relation(cls, value):
        value = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
        aliases = {"old": "cu", "duplicate": "cu", "cũ": "cu", "variant": "bien_the", "biến_thể": "bien_the", "new": "moi", "mới": "moi", "new_root": "moi"}
        value = aliases.get(value, value)
        return value if value in {"cu", "bien_the", "moi"} else "moi"


class MaskCheck(BaseModel):
    con_sot: list[str] = Field(default_factory=list)


class JudgeTurn(BaseModel):
    luot: int
    dap_dung_y: bool = True
    bia: bool = False
    bia_chi_tiet: str = ""
    bam_muc_tieu: bool = True
    lo_may: bool = False


class JudgeOut(BaseModel):
    luot: list[JudgeTurn] = Field(default_factory=list)
    du_doan_dung: list[int] = Field(default_factory=list)
    nhan_xet: str = ""
