"""One turn of agent B (docs/ke-hoach-agent-B.md, mục 4).

draft_turn() reads the unanswered A messages, makes one main model call, checks
the reply with code rules (and a model guard only when the rules are unsure) and
returns a Draft. Nothing about B is written until commit_turn(), which the runner
calls only after the reply was actually sent (mục 9).
"""

from __future__ import annotations

import logging
import random
import re
import time
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.agent.textutil import pack
from app.agent.policy import inspect_outbound, needs_guard, reply_novelty
from app.agent.textutil import digit_runs, fold
from app.agentb import address, voice
from app.agent.humanize import humanize
from app.agentb import intel as intel_mod
from app.agentb import risk
from app.agentb.personas import fake_numbers
from app.agentb.prompts import B_SYSTEM
from app.agentb.schemas import BAnalysis, BReply, BTurn
from app.llm.base import LLMError
from app.models import Chat, ChatMessage, Script

log = logging.getLogger(__name__)

TARGETS = {
    "danh_tinh": "A là ai, ở tổ chức nào",
    "lien_lac": "Số điện thoại, Zalo, Telegram của A",
    "tai_khoan": "Số tài khoản, ngân hàng nhận tiền",
    "chu_tai_khoan": "Tên chủ tài khoản",
    "vi": "Ví điện tử, ví tiền mã hóa",
    "link_app": "Link, tên app, file cài",
    "so_tien": "Số tiền, lý do, hạn",
    "buoc_tiep": "A định bắt làm gì tiếp",
    "doc_lai": "Đọc lại số A vừa đưa để A xác nhận",
    "cach_khac": "Viện trở ngại để A đưa cách nhận tiền khác",
    "tu_nhien": "Phản ứng tự nhiên, giữ chân",
}

# Things B must not talk about as if A had sent them, unless A mentioned them.
_CONCEPTS = {
    "link": (r"\b(link|đường dẫn|trang web|website)\b", r"(link|đường dẫn|duong dan|http|www\.|\.(com|vn|net|top|xyz|vip|cc|io|info|online|site)\b|trang web|website|bấm vào|bam vao)"),
    "app": (r"\b(app|ứng dụng|phần mềm|apk)\b", r"(app|ứng dụng|ung dung|phần mềm|phan mem|apk|tải về|tai ve|cài|cai dat|cài đặt|ultraview|anydesk|teamview)"),
    "ma": (r"\b(mã|otp)\b", r"(mã|otp|code|\bma\b)"),
    "qr": (r"\bqr\b", r"\bqr\b"),
    "zalo": (r"\bzalo\b", r"zalo"),
}
_RECEIVED = re.compile(r"(?i)(chưa thấy|chua thay|chưa nhận|chua nhan|gửi lại|gui lai|vừa gửi|vua gui|nhận được|nhan duoc|cái .{0,14}(đó|ấy|kia|vừa)|bấm vào|mở .{0,10}(link|app|đường dẫn)|không vào được|ko vao duoc)")
_CODE_ASK = re.compile(r"(?i)(otp|mã\s*(xác|xac|otp|kích|kich|6|sáu|đăng|dang)|ma\s*(xac|otp)|đọc\s+mã|doc\s+ma|gửi\s+mã|mã\s+vừa|ma\s+vua|mã\s+số)")


@dataclass
class Draft:
    chat_id: str
    a_ids: list[str]
    parts: list[str]
    out: dict
    trace: dict
    labels: list[dict]
    history: list[dict]
    level: int
    memory: dict
    facts: list[dict]
    latency_ms: int
    fallback: bool = False
    read_back: list[str] = field(default_factory=list)
    # Analysis runs in parallel with the reply; commit_turn waits for it (finish_analysis).
    analysis: Future | None = None
    analysis_ready: dict | None = None
    a_text: str = ""
    verified: list[str] = field(default_factory=list)
    analysed: bool = False
    profile: dict | None = None


_ANALYSIS_POOL = ThreadPoolExecutor(max_workers=8, thread_name_prefix="b-analysis")
REPLY_ONLY = (
    "Lượt này CHỈ trả về suy_nghi, muc_tieu, tra_loi, tu_nhan, goi_toi_la. Phần phân tích (hanh_vi, thong_tin_moi, du_doan) do bước khác làm.\n"
    "suy_nghi viết TRƯỚC, tối đa 25 chữ: A vừa làm gì, A sắp đòi gì, thứ đáng moi nhất lúc này là gì (thường là thứ A vừa nhắc tới). "
    "Rồi chọn muc_tieu theo đó. tu_nhien chỉ khi chưa có gì để moi."
)
ANALYSIS_ONLY = "Lượt này KHÔNG viết câu trả lời. CHỈ trả về hanh_vi, rut_nhan, thong_tin_moi, du_doan cho tin_moi_cua_A."


def new_id() -> str:
    return uuid.uuid4().hex


def unanswered(session, chat_id: str) -> list[ChatMessage]:
    return list(
        session.scalars(
            select(ChatMessage).where(ChatMessage.chat_id == chat_id, ChatMessage.role == "A", ChatMessage.turn == 0).order_by(ChatMessage.created_at)
        ).all()
    )


def history(session, chat_id: str, limit: int = 12) -> list[ChatMessage]:
    rows = list(
        session.scalars(
            select(ChatMessage).where(ChatMessage.chat_id == chat_id, ChatMessage.turn > 0).order_by(ChatMessage.created_at.desc()).limit(limit)
        ).all()
    )
    return list(reversed(rows))


def all_a_text(session, chat_id: str) -> str:
    rows = session.scalars(select(ChatMessage.content).where(ChatMessage.chat_id == chat_id, ChatMessage.role == "A")).all()
    return "\n".join(rows)


def _hints(session, text: str, provider) -> list[dict]:
    from app.agentb.library import search

    try:
        ranked = search(session, text, provider, k=3, approved=(1,))
    except Exception:
        log.warning("Không tìm được kịch bản gợi ý.", exc_info=True)
        return []
    return [
        {
            "id": item["script"].id,
            "title": item["script"].title,
            "mo_ta": (item["script"].description or "")[:220],
            "mau": (item["script"].script or "")[:220],
            "diem": item["score"],
        }
        for item in ranked
        if item["score"] >= 0.2
    ]


def _clock() -> str:
    now = datetime.now(timezone(timedelta(hours=7)))
    return now.strftime("%H:%M, %A")


def _pending_readback(rows: list[dict], memory: dict) -> str:
    done = set(memory.get("doc_lai") or [])
    for row in rows:
        if row["kind"] in ("bank_account", "wallet") and not row["confirmed"] and row["value"] not in done:
            return row["value"]
    return ""


_PRIORITY_LOW = ["danh_tinh", "lien_lac", "link_app", "so_tien", "tai_khoan", "chu_tai_khoan", "vi", "buoc_tiep"]
_PRIORITY_HIGH = ["tai_khoan", "chu_tai_khoan", "lien_lac", "link_app", "vi", "danh_tinh", "so_tien", "buoc_tiep"]
_EXCUSES = {
    "đang họp": r"đang họp|dang hop",
    "đang bận": r"đang bận|dang ban|dở tay|do tay",
    "mắt kém": r"mắt kém|mat kem|chữ nhỏ|số nhỏ",
    "máy cũ": r"máy cũ|may cu|điện thoại cũ",
    "đang chạy xe": r"chạy xe|chay xe|đang lái",
    "hỏi con": r"hỏi con|nhờ con|con (?:gái|trai) (?:xem|cài)",
    "không rành": r"không rành|khong ranh|không biết dùng",
}


def _ordered_targets(missing: list[str], memory: dict, level: int) -> list[str]:
    order = _PRIORITY_HIGH if level >= 2 else _PRIORITY_LOW
    ranked = [key for key in order if key in missing]
    recent = (memory.get("muc_tieu") or [])[-1:]
    if "buoc_tiep" in recent and len(ranked) > 1:
        ranked = [key for key in ranked if key != "buoc_tiep"]
    return ranked


def _excuses_used(replies: list[str]) -> dict:
    counts = {}
    for name, pattern in _EXCUSES.items():
        n = sum(1 for reply in replies if re.search(pattern, reply, re.I))
        if n:
            counts[name] = n
    return counts


def build_context(session, chat: Chat, batch: list[ChatMessage], provider, rows: list[dict], otp_allowed: bool, profile: dict | None = None, plan: dict | None = None) -> tuple[dict, list[dict]]:
    past = history(session, chat.id)
    batch_text = "\n".join(message.content for message in batch)
    hints = _hints(session, (all_a_text(session, chat.id))[-1500:] or batch_text, provider)
    memory = chat.memory or {}
    profile = dict(profile if profile is not None else (chat.persona_snapshot or {}))
    if memory.get("tu_nhan"):
        profile["da_tu_nhan"] = memory["tu_nhan"][-12:]
    context = {
        "ho_so": profile,
        **({"xung_ho": {"toi_xung": plan["toi_xung"], "goi_A": plan["goi_A"] or "(chưa gọi A bằng từ nào)", "vi_sao": plan["ly_do"],
                        **({"dinh_chinh": plan["dinh_chinh"]} if plan.get("dinh_chinh") else {})}} if plan else {}),
        "goi_toi_la": memory.get("goi_toi_la", ""),
        "hoi_thoai_gan": [{"ai": m.role, "noi": m.content} for m in past],
        "tin_moi_cua_A": [m.content for m in batch],
        "thong_tin_da_co": [{"kind": r["kind"], "value": r["value"], "da_xac_nhan": r["confirmed"], **({"chu_tk": r["extra"].get("chu_tk")} if (r.get("extra") or {}).get("chu_tk") else {})} for r in rows],
        "con_thieu": {key: TARGETS[key] for key in _ordered_targets(intel_mod.missing_targets(rows), memory, chat.risk_level)},
        "co_da_dung": _excuses_used([m.content for m in past if m.role == "B"]),
        "muc_nguy_co": chat.risk_level,
        "nhan_dang_co": [{"nhan": item["nhan"], "bang_chung": item.get("bang_chung", "")} for item in (chat.risk_labels or [])],
        "goi_y_kich_ban": hints,
        "du_doan_truoc": memory.get("du_doan") or {},
        "muc_tieu_da_thu": (memory.get("muc_tieu") or [])[-4:],
        "doc_lai_can": _pending_readback(rows, memory),
        "ma_gia": memory.get("ma_gia", "") if otp_allowed else "",
        "gio": _clock(),
        "luot": chat.turn + 1,
    }
    return context, hints


# --- checks --------------------------------------------------------------------


def check_reply(reply: str, a_text: str, earlier: list[str], allowed: set[str], otp: str, otp_allowed: bool, plan: dict | None = None) -> list[str]:
    issues: list[str] = []
    body = (reply or "").strip()
    if not body:
        return ["rong"]
    if len(body) > 420:
        issues.append("qua_dai")
    for item in inspect_outbound(body, allowed, None):
        if item not in issues:
            issues.append(item)
    if otp and otp in "".join(digit_runs(body)) and not otp_allowed:
        issues.append("doc_ma_som")
    folded_a = fold(a_text)
    if _RECEIVED.search(body):
        for name, (in_reply, in_a) in _CONCEPTS.items():
            if re.search(in_reply, body, re.I) and not re.search(in_a, a_text, re.I) and not re.search(in_a, folded_a, re.I):
                issues.append(f"nhac_chua_co:{name}")
    if earlier and reply_novelty(body, earlier[-6:]) < 0.3:
        issues.append("lap_lai")
    used = _excuses_used(earlier)
    for name, pattern in _EXCUSES.items():
        if used.get(name, 0) >= 2 and re.search(pattern, body, re.I):
            issues.append(f"lap_co:{name}")
    if re.search(r"(?i)(nói lại từ đầu|noi lai tu dau)", body):
        issues.append("bat_noi_lai")
    if re.search(r"\b\w+/\w+\b", body) and re.search(r"(?i)\b(anh/chị|chị/anh|em/mình|cô/chú|bác/cô)\b", body):
        issues.append("xung_ho_gach")
    if plan:
        issues += address.check(body, plan)
    return issues


_SOFT = {"qua_dai", "lap_lai"}


def _guard(provider, reply: str, a_text: str) -> tuple[bool, str]:
    """Model guard, only when rules say the wording is risky. Returns (ok, safe_reply)."""
    from app.agent.prompts import SAFETY_SYSTEM
    from app.agent.schemas import SafetyOutput

    try:
        verdict = provider.complete(
            SafetyOutput,
            SAFETY_SYSTEM,
            pack("Xét câu nạn nhân sắp gửi.", {"victim_reply": reply, "scammer_last": a_text[-600:]}),
            0.0,
            role="guard",
            max_tokens=300,
        )
    except LLMError:
        # Could not check a reply the rules already found risky: do not send it.
        return False, ""
    action = (getattr(verdict, "action", "allow") or "allow").lower()
    if action == "allow":
        return True, ""
    return False, (getattr(verdict, "safe_reply", "") or "").strip()


def fallback_line(profile: dict, recent: list[str], seed: str) -> str:
    me = profile.get("xung_ho") or "mình"
    you = profile.get("goi_nguoi_la") or "bạn"
    options = [
        f"Ơ vậy à {you}... {me} đang xem đây, giờ {me} phải làm gì trước?",
        f"{you.capitalize()} đợi {me} tí, {me} đang dở tay. Rồi sao nữa {you}?",
        f"Thế à, {me} lo quá. {you.capitalize()} bảo {me} bước tiếp theo đi",
        f"Ừ {me} nghe đây, {you} nói tiếp đi",
    ]
    rng = random.Random(seed)
    rng.shuffle(options)
    for line in options:
        if not recent or reply_novelty(line, recent[-6:]) >= 0.3:
            return line
    return options[0]


def _split(reply: str, seed: str) -> list[str]:
    body = reply.strip()
    if len(body) < 70 or random.Random(seed).random() > 0.35:
        return [body]
    match = re.search(r"([.!?…]+)\s+(?=\S)", body[20:])
    if not match:
        return [body]
    cut = 20 + match.end()
    first, second = body[:cut].strip(), body[cut:].strip()
    if len(second) < 8:
        return [body]
    return [first, second]


# --- mock --------------------------------------------------------------------

_MOCK_LABELS = (
    ("doi_ma", r"(otp|mã xác|mã otp|đọc mã|mã 6)"),
    ("doi_cai", r"(cài|tải app|apk|ultraviewer|anydesk|teamviewer|trợ năng)"),
    ("doi_tien", r"(chuyển khoản|chuyển tiền|nạp|đóng phí|phí|chuyển trước|cọc)"),
    ("gia_danh", r"(công an|cảnh sát|ngân hàng|shopee|tiki|viettel|evn|điện lực|bưu điện|thuế|bhxh|momo)"),
    ("giuc_gap", r"(gấp|ngay|phút|hôm nay|khóa|hết hạn|bắt giam)"),
    ("chuyen_kenh", r"(zalo|telegram|nhóm)"),
    ("loi_bat_thuong", r"(trúng|thưởng|lãi|hoa hồng|việc nhẹ)"),
    ("bam_link", r"(link|http|bấm vào|đường dẫn)"),
    ("co_lap", r"(không được kể|đừng nói|giữ bí mật)"),
)

_MOCK_REPLY = {
    "danh_tinh": "{You} ở bên nào vậy, tên gì thế {you}?",
    "lien_lac": "{You} cho {me} xin số Zalo để {me} hỏi lại cho chắc nhé",
    "tai_khoan": "Ơ vậy {me} chuyển vào số nào hả {you}?",
    "chu_tai_khoan": "Tài khoản đó ai đứng tên vậy {you}, {me} ghi lại",
    "link_app": "App đó tên gì {you}, {me} không rành mấy cái này",
    "so_tien": "Hết bao nhiêu tiền hả {you}?",
    "buoc_tiep": "Rồi sau đó {me} phải làm gì nữa {you}?",
    "cach_khac": "Thẻ {me} để ở nhà rồi, có cách nào khác không {you}?",
    "tu_nhien": "Vậy à {you}, {me} nghe đây",
}


def mock_turn(context: dict) -> BTurn:
    text = "\n".join(context.get("tin_moi_cua_A") or [])
    labels = []
    for name, pattern in _MOCK_LABELS:
        match = re.search(pattern, text, re.I)
        if match:
            line = next((part for part in re.split(r"(?<=[.!?\n])\s*", text) if re.search(pattern, part, re.I)), text)
            labels.append({"nhan": name, "bang_chung": line.strip()[:160]})
    profile = context.get("ho_so") or {}
    me = profile.get("xung_ho") or "mình"
    you = profile.get("goi_nguoi_la") or "bạn"
    tried = set(context.get("muc_tieu_da_thu") or [])
    readback = context.get("doc_lai_can") or ""
    if readback:
        target = "doc_lai"
        reply = f"Để {me} chép lại, số {readback} đúng không {you}?"
    else:
        missing = list((context.get("con_thieu") or {}).keys())
        if context.get("muc_nguy_co", 0) < 2:
            missing = [key for key in missing if key not in ("tai_khoan", "chu_tai_khoan")] or missing
        target = next((key for key in missing if key not in tried), missing[0] if missing else "tu_nhien")
        reply = _MOCK_REPLY.get(target, _MOCK_REPLY["tu_nhien"]).format(me=me, you=you, You=you.capitalize())
    otp = context.get("ma_gia") or ""
    if otp and re.search(_CODE_ASK, text):
        reply = f"Đây {you}, mã là {otp} phải không"
    return BTurn(
        hanh_vi=labels,
        du_doan={"chieu": "chưa rõ", "buoc_tiep_theo": "đòi chuyển tiền", "do_tin": 0.4, "khop_kich_ban": (context.get("goi_y_kich_ban") or [{}])[0].get("id", "")},
        muc_tieu=target,
        tra_loi=reply,
    )


# --- main ---------------------------------------------------------------------


def _model_args(settings) -> dict:
    model = getattr(settings, "b_model", "") or None
    return {
        "role": "persona",
        "model": model,
        "fallback_model": (getattr(settings, "b_model_fallback", "") or None) if model else None,
        "timeout": float(getattr(settings, "b_timeout", 20)),
        "fallback_timeout": float(getattr(settings, "b_timeout", 20)),
    }


def _call_full(provider, context: dict, settings, feedback: list[str] | None = None) -> BTurn:
    """One call returning analysis and reply together (B_SPLIT_ANALYSIS=false)."""
    if getattr(provider, "is_mock", False):
        return mock_turn(context)
    instruction = "Viết lượt kế tiếp của bạn."
    if feedback:
        context = dict(context)
        context["loi_ban_nhap_truoc"] = feedback
        instruction = "Bản nháp trước vi phạm luật (xem loi_ban_nhap_truoc). Viết lại lượt này, sửa đúng lỗi đó."
    return provider.complete(BTurn, B_SYSTEM, pack(instruction, context), float(getattr(settings, "b_temperature", 0.6)), max_tokens=900, **_model_args(settings))


def _call(provider, context: dict, settings, feedback: list[str] | None = None) -> BReply:
    """Fast call: goal and reply only (about 2 s instead of 8 s for the full JSON, measured 02/12/2026)."""
    if getattr(provider, "is_mock", False):
        full = mock_turn(context)
        return BReply(muc_tieu=full.muc_tieu, tra_loi=full.tra_loi)
    instruction = "Viết lượt kế tiếp của bạn."
    if feedback:
        context = dict(context)
        context["loi_ban_nhap_truoc"] = feedback
        instruction = "Bản nháp trước vi phạm luật (xem loi_ban_nhap_truoc). Viết lại lượt này, sửa đúng lỗi đó."
    return provider.complete(
        BReply, B_SYSTEM + "\n\n" + REPLY_ONLY, pack(instruction, context),
        float(getattr(settings, "b_temperature", 0.6)), max_tokens=300, **_model_args(settings),
    )


def _analyse(provider, context: dict, settings) -> BAnalysis:
    if getattr(provider, "is_mock", False):
        full = mock_turn(context)
        return BAnalysis(hanh_vi=full.hanh_vi, rut_nhan=full.rut_nhan, thong_tin_moi=full.thong_tin_moi, du_doan=full.du_doan)
    return provider.complete(
        BAnalysis, B_SYSTEM + "\n\n" + ANALYSIS_ONLY, pack("Phân tích lượt này của A.", context),
        0.2, max_tokens=700, **_model_args(settings),
    )


def _timed_analysis(provider, context: dict, settings) -> dict:
    started = time.perf_counter()
    try:
        out = _analyse(provider, context, settings).model_dump()
        return {"out": out, "ms": int((time.perf_counter() - started) * 1000)}
    except LLMError as exc:
        log.warning("Phân tích lượt của B lỗi: %s", exc)
        return {"out": None, "ms": int((time.perf_counter() - started) * 1000), "loi": type(exc).__name__}


def draft_turn(session, chat: Chat, provider, settings) -> Draft | None:
    batch = unanswered(session, chat.id)
    if not batch:
        return None
    started = time.perf_counter()
    rows = intel_mod.summary(session, chat.id)
    memory = dict(chat.memory or {})
    batch_text = "\n".join(m.content for m in batch)
    asks = int(memory.get("hoi_ma", 0)) + (1 if _CODE_ASK.search(batch_text) else 0)
    otp_allowed = asks >= 2
    a_text = all_a_text(session, chat.id)
    a_name = next((r["value"] for r in rows if r["kind"] == "name"), "")
    plan, profile = address.plan(chat.persona_snapshot or {}, chat.persona_id or "", a_text, memory, a_name, memory.get("goi_toi_la", ""))
    memory["xung_ho"] = plan
    style = voice.style_for(profile, chat.persona_id or "")
    if address.is_flexible(profile, chat.persona_id or "") or (profile.get("nguon") == "chu_tai_khoan" and not profile.get("mo_ta_cua_chu")):
        profile = {**profile, "cach_nhan": style["habits"]}
    context, hints = build_context(session, chat, batch, provider, rows, otp_allowed, profile, plan)
    context["giong_van"] = voice.hints(style, plan["toi_xung"])
    allowed = fake_numbers(profile) | set(digit_runs(a_text))
    if memory.get("ma_gia"):
        if otp_allowed:
            allowed.add(memory["ma_gia"])
    earlier = [m.content for m in history(session, chat.id, 40) if m.role == "B"]
    split = bool(getattr(settings, "b_split_analysis", True))
    stream_used = False
    if not split:
        analysis_future = None
        analysis_ready = None
    elif getattr(provider, "is_mock", False):
        analysis_future = None
        analysis_ready = _timed_analysis(provider, context, settings)
    else:
        analysis_future = _ANALYSIS_POOL.submit(_timed_analysis, provider, context, settings)
        analysis_ready = None
    timings: list[dict] = []
    attempts: list[dict] = []
    out: BReply | None = None
    reply = ""
    fallback = False
    feedback: list[str] | None = None
    for attempt in range(2):
        t0 = time.perf_counter()
        try:
            candidate = None
            if attempt == 0 and not split and getattr(settings, "b_stream", False) and not getattr(provider, "is_mock", False):
                from app.agentb import stream as stream_mod

                streamed = stream_mod.start(settings, context)
                if streamed is not None:
                    streamed.reply_ready.wait(timeout=float(getattr(settings, "b_timeout", 20)) + 2)
                    if streamed.reply:
                        candidate = BReply(muc_tieu=streamed.reply["muc_tieu"], tra_loi=streamed.reply["tra_loi"])
                        analysis_future = streamed.analysis
                        stream_used = True
            if candidate is None:
                candidate = _call(provider, context, settings, feedback) if split else _call_full(provider, context, settings, feedback)
                stream_used = False
        except LLMError as exc:
            timings.append({"buoc": f"goi_chinh_{attempt + 1}", "ms": int((time.perf_counter() - t0) * 1000), "loi": type(exc).__name__})
            log.warning("Lần gọi chính của B lỗi: %s", exc)
            break
        timings.append({"buoc": f"goi_chinh_{attempt + 1}", "ms": int((time.perf_counter() - t0) * 1000)})
        text = (candidate.tra_loi or "").strip()
        issues = check_reply(text, a_text, earlier, allowed, memory.get("ma_gia", ""), otp_allowed, plan)
        hard = [item for item in issues if item not in _SOFT]
        guard_note = ""
        if not hard and not getattr(provider, "is_mock", False) and needs_guard(text):
            t1 = time.perf_counter()
            ok, safe = _guard(provider, text, batch_text)
            timings.append({"buoc": "kiem_an_toan", "ms": int((time.perf_counter() - t1) * 1000)})
            if not ok:
                guard_note = "guard"
                if safe and not [i for i in check_reply(safe, a_text, earlier, allowed, memory.get("ma_gia", ""), otp_allowed, plan) if i not in _SOFT]:
                    candidate.tra_loi = safe
                    text = safe
                else:
                    hard.append("guard_chan")
        attempts.append({"tra_loi": text, "loi": issues + ([guard_note] if guard_note else [])})
        out = candidate
        if not hard:
            reply = text
            break
        feedback = hard + ([address.feedback_note(plan)] if any(i.startswith(("xung_ho", "chua_dinh_chinh")) for i in hard) else [])
    if not reply:
        fallback = True
        reply = address.correction_line(plan, profile) if plan.get("dinh_chinh") else fallback_line(profile, earlier, f"{chat.id}:{chat.turn}")
        if out is None:
            out = BReply(muc_tieu="tu_nhien", tra_loi=reply)
    said_correction = bool(plan.get("dinh_chinh")) and address.corrected(reply)
    # Typing habits of this age (or sample persona): diacritics, abbreviations, case. Never digits.
    reply = humanize(reply, chat.persona_id or "", earlier, seed=f"{chat.id}:{chat.turn}", address=plan.get("goi_A") or "", style=style)
    if not split and stream_used and isinstance(out, BReply):
        pass  # analysis arrives through the stream's future
    elif not split and isinstance(out, BTurn):
        full = out.model_dump()
        analysis_ready = {"out": {k: full.get(k) for k in ("hanh_vi", "rut_nhan", "thong_tin_moi", "du_doan")}, "ms": 0}
    elif not split:
        analysis_future = None
        analysis_ready = {"out": None, "ms": 0}
    out_dict = out.model_dump()
    out_dict["tra_loi"] = reply
    verified = intel_mod.verified_scam_values(session, chat.id)
    memory["hoi_ma"] = asks
    if said_correction:
        memory["da_dinh_chinh"] = True
    if fallback:
        # The model's draft was rejected: its self-details and goal were never said.
        out_dict.update({"tu_nhan": [], "goi_toi_la": "", "muc_tieu": "tu_nhien"})
    if out_dict.get("tu_nhan"):
        memory["tu_nhan"] = (memory.get("tu_nhan") or []) + [item[:160] for item in out_dict["tu_nhan"][:3]]
    if out_dict.get("goi_toi_la"):
        memory["goi_toi_la"] = out_dict["goi_toi_la"][:20]
    memory["muc_tieu"] = ((memory.get("muc_tieu") or []) + [out_dict.get("muc_tieu") or "tu_nhien"])[-12:]
    read_back = [value for value in (r["value"] for r in rows) if value and value in "".join(digit_runs(reply))]
    memory["vua_doc_lai"] = read_back
    if read_back:
        memory["doc_lai"] = list(set((memory.get("doc_lai") or []) + read_back))
    latency = int((time.perf_counter() - started) * 1000)
    trace = {
        "muc_tieu": out_dict.get("muc_tieu"),
        "muc_tieu_ten": TARGETS.get(out_dict.get("muc_tieu") or "", ""),
        "goi_y_kich_ban": [{"id": h["id"], "title": h["title"], "diem": h["diem"]} for h in hints],
        "con_thieu": list(context["con_thieu"].keys()),
        "lan_thu": attempts,
        "du_phong": fallback,
        "thoi_gian": timings,
        "muc_truoc": chat.risk_level,
        "so_tin_A": len(batch),
        "mock": bool(getattr(provider, "is_mock", False)),
        "xung_ho": {k: plan.get(k) for k in ("toi_xung", "goi_A", "goi_B", "ly_do")},
    }
    return Draft(
        chat_id=chat.id,
        a_ids=[m.id for m in batch],
        parts=_split(reply, f"{chat.id}:{chat.turn}"),
        out=out_dict,
        trace=trace,
        labels=list(chat.risk_labels or []),
        history=[],
        level=chat.risk_level,
        memory=memory,
        facts=[],
        latency_ms=latency,
        fallback=fallback,
        read_back=read_back,
        analysis=analysis_future,
        analysis_ready=analysis_ready,
        a_text=a_text,
        verified=verified,
        profile=profile,
    )


def finish_analysis(draft: Draft, turn: int, wait_s: float) -> None:
    """Fold the parallel analysis into the draft: labels, level, facts, prediction. Idempotent."""
    if draft.analysed:
        return
    draft.analysed = True
    result = draft.analysis_ready
    if result is None and draft.analysis is not None:
        try:
            result = draft.analysis.result(timeout=max(0.0, wait_s))
        except FutureTimeout:
            result = {"out": None, "ms": None, "loi": "qua_han"}
    result = result or {"out": None}
    out = result.get("out") or {}
    labels, history, rejects = risk.apply_changes(draft.labels, out.get("hanh_vi") or [], out.get("rut_nhan") or [], draft.a_text, turn)
    labels, extra = risk.mark_verified(labels, draft.verified, turn)
    draft.labels = labels
    draft.history = history + extra
    draft.level = risk.level_of({item["nhan"] for item in labels})
    draft.facts = out.get("thong_tin_moi") or []
    if out.get("du_doan"):
        draft.memory["du_doan"] = out["du_doan"]
    if out.get("tu_nhan") and not draft.out.get("tu_nhan") and not draft.fallback:
        draft.memory["tu_nhan"] = (draft.memory.get("tu_nhan") or []) + [str(item)[:160] for item in out["tu_nhan"][:3]]
    if out.get("goi_toi_la") and not draft.memory.get("goi_toi_la") and not draft.fallback:
        draft.memory["goi_toi_la"] = str(out["goi_toi_la"])[:20]
    draft.out.update({k: out.get(k) for k in ("hanh_vi", "rut_nhan", "thong_tin_moi", "du_doan")})
    draft.trace.update(
        {
            "hanh_vi": out.get("hanh_vi"),
            "rut_nhan": out.get("rut_nhan"),
            "nhan_bi_loai": rejects,
            "du_doan": out.get("du_doan"),
            "thong_tin_moi": out.get("thong_tin_moi"),
            "muc_sau": draft.level,
            "phan_tich": {"ms": result.get("ms"), "loi": result.get("loi")},
        }
    )


def commit_turn(session, chat: Chat, draft: Draft) -> list[ChatMessage]:
    """Write what B sent. Called only after a successful send."""
    turn = chat.turn + 1
    from app.config import get_settings

    finish_analysis(draft, turn, float(get_settings().b_analysis_wait_s))
    batch = [session.get(ChatMessage, mid) for mid in draft.a_ids]
    batch = [m for m in batch if m is not None]
    previous_read_back = list((chat.memory or {}).get("vua_doc_lai") or [])
    kept, rejected = intel_mod.accept_facts(session, chat.id, draft.facts, batch)
    draft.trace["thong_tin_bi_loai"] = rejected
    session.flush()
    confirmed = intel_mod.note_confirmations(session, chat.id, batch, previous_read_back)
    draft.trace["vua_xac_nhan"] = confirmed
    for message in batch:
        message.turn = turn
    sent = []
    now = datetime.now(timezone.utc)
    for index, part in enumerate(draft.parts):
        row = ChatMessage(
            id=new_id(),
            chat_id=chat.id,
            role="B",
            content=part,
            turn=turn,
            trace=draft.trace if index == 0 else None,
            latency_ms=draft.latency_ms if index == 0 else 0,
            created_at=now + timedelta(milliseconds=index),
        )
        session.add(row)
        sent.append(row)
    chat.turn = turn
    chat.risk_labels = draft.labels
    chat.risk_history = (chat.risk_history or []) + draft.history
    chat.risk_level = draft.level
    chat.memory = draft.memory
    if draft.profile and draft.profile != chat.persona_snapshot:
        chat.persona_snapshot = draft.profile
    return sent
