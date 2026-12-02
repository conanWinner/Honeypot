"""API for agent B (docs/ke-hoach-agent-B.md). Operator routes need X-Admin-Token when ADMIN_TOKEN is set."""

from __future__ import annotations

import threading
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import delete, select

from app.agentb import collector
from app.agentb.chats import create_chat, describe, receive
from app.agentb.personas import generate_profile, owner_profile, parse_gender
from app.agentb.score import chat_score
from app.agentb.sim import next_lines
from app.api.routes import get_db, require_admin
from app.data.demo_cards import BY_ID, DEMO_IDS, public
from app.models import AgentPersona, Chat, ChatMessage, Intel, IntelVerdict, Script

router = APIRouter(prefix="/b", tags=["agent-b"])


class OwnerIn(BaseModel):
    """The user's own identity: B plays this person. Gender and age are required."""

    gioi: str
    tuoi: int
    mo_ta: str = ""


class ChatIn(BaseModel):
    persona_id: str = ""
    persona_desc: str = ""
    owner: OwnerIn | None = None
    demo_card_id: str = ""
    channel: str = "web"


class MessageIn(BaseModel):
    text: str
    # wait: answer now, no gathering (tests). notify=False: store only, the caller drives the turn (eval).
    wait: bool = False
    notify: bool = True


class SimIn(BaseModel):
    mode: str = "model"


class DescIn(BaseModel):
    mo_ta: str


class VerdictIn(BaseModel):
    kind: str
    value: str
    verdict: str
    note: str = ""


def _chat(session, chat_id: str) -> Chat:
    chat = session.get(Chat, chat_id)
    if chat is None:
        raise HTTPException(status_code=404, detail="Không thấy hội thoại.")
    return chat


def _runner(request: Request):
    return request.app.state.runner


@router.get("/personas")
def personas(session=Depends(get_db)):
    rows = session.scalars(select(AgentPersona).order_by(AgentPersona.is_default.desc(), AgentPersona.id)).all()
    return [{"id": row.id, "name": row.name, "is_default": row.is_default, "profile": row.profile} for row in rows]


@router.post("/personas/generate", dependencies=[Depends(require_admin)])
def persona_generate(body: DescIn, request: Request):
    return generate_profile(body.mo_ta, request.app.state.provider)


@router.get("/cards")
def cards():
    return [public(BY_ID[card_id]) for card_id in DEMO_IDS]


@router.post("/chats", dependencies=[Depends(require_admin)])
def chat_create(body: ChatIn, request: Request, session=Depends(get_db)):
    persona_id = body.persona_id
    owner = None
    if body.owner is not None:
        gioi = parse_gender(body.owner.gioi)
        if not gioi or not 10 <= body.owner.tuoi <= 100:
            raise HTTPException(status_code=400, detail="Cần trả lời: giới tính (nam/nữ) và tuổi (10 đến 100).")
        owner = owner_profile(gioi, body.owner.tuoi, body.owner.mo_ta.strip()[:300], request.app.state.provider)
    if body.demo_card_id:
        card = BY_ID.get(body.demo_card_id)
        if card is None:
            raise HTTPException(status_code=404, detail="Không thấy kịch bản demo.")
        persona_id = persona_id or card["persona"]
    try:
        chat = create_chat(session, request.app.state.provider, persona_id=persona_id, persona_desc=body.persona_desc, profile=owner, channel=body.channel if body.channel in ("web",) else "web", demo_card_id=body.demo_card_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    session.commit()
    return describe(session, chat)


@router.get("/chats", dependencies=[Depends(require_admin)])
def chat_list(session=Depends(get_db)):
    rows = session.scalars(select(Chat).order_by(Chat.updated_at.desc()).limit(100)).all()
    return [
        {"id": c.id, "channel": c.channel, "status": c.status, "turn": c.turn, "risk_level": c.risk_level, "demo_card_id": c.demo_card_id, "persona_id": c.persona_id, "updated_at": c.updated_at.isoformat() if c.updated_at else None}
        for c in rows
    ]


@router.get("/chats/{chat_id}", dependencies=[Depends(require_admin)])
def chat_read(chat_id: str, request: Request, session=Depends(get_db)):
    chat = _chat(session, chat_id)
    return describe(session, chat, busy=_runner(request).busy(chat_id))


@router.post("/chats/{chat_id}/messages", dependencies=[Depends(require_admin)])
def chat_message(chat_id: str, body: MessageIn, request: Request, session=Depends(get_db)):
    chat = _chat(session, chat_id)
    if chat.status != "active":
        raise HTTPException(status_code=409, detail="Hội thoại đã dừng.")
    message = receive(session, chat, body.text)
    if message is None:
        raise HTTPException(status_code=400, detail="Tin nhắn trống.")
    session.commit()
    runner = _runner(request)
    if body.wait:
        runner.process_now(chat_id)
        session.expire_all()
    elif body.notify:
        runner.notify(chat_id)
    return describe(session, _chat(session, chat_id), busy=runner.busy(chat_id))


@router.post("/chats/{chat_id}/sim", dependencies=[Depends(require_admin)])
def chat_sim(chat_id: str, body: SimIn, request: Request, session=Depends(get_db)):
    """Auto demo: the simulator writes A's next message(s) from the chat's card."""
    chat = _chat(session, chat_id)
    card = BY_ID.get(chat.demo_card_id)
    if card is None:
        raise HTTPException(status_code=400, detail="Hội thoại này không gắn kịch bản demo.")
    if chat.status != "active":
        raise HTTPException(status_code=409, detail="Hội thoại đã dừng.")
    rows = session.scalars(select(ChatMessage).where(ChatMessage.chat_id == chat_id).order_by(ChatMessage.created_at)).all()
    dialogue = [{"ai": "A" if m.role == "A" else "B", "noi": m.content} for m in rows]
    a_turns = len({m.turn for m in rows if m.role == "A"}) if rows else 0
    out = next_lines(request.app.state.provider, card, dialogue, a_turns, mode=body.mode, settings=request.app.state.settings)
    for line in out["tin_nhan"]:
        receive(session, chat, line)
    if out["bo_cuoc"] and not out["tin_nhan"]:
        chat.status = "ended"
    session.commit()
    if out["tin_nhan"]:
        _runner(request).notify(chat_id)
    return {"sim": out, "chat": describe(session, chat, busy=_runner(request).busy(chat_id))}


@router.post("/chats/{chat_id}/stop", dependencies=[Depends(require_admin)])
def chat_stop(chat_id: str, session=Depends(get_db)):
    chat = _chat(session, chat_id)
    chat.status = "ended"
    session.commit()
    return describe(session, chat)


@router.post("/chats/{chat_id}/collect", dependencies=[Depends(require_admin)])
def chat_collect(chat_id: str, request: Request, session=Depends(get_db)):
    _chat(session, chat_id)
    result = collector.maybe_collect(request.app.state.Session, request.app.state.provider, chat_id, force=True)
    session.expire_all()
    return {"result": result, "chat": describe(session, _chat(session, chat_id))}


@router.get("/chats/{chat_id}/score", dependencies=[Depends(require_admin)])
def chat_score_route(chat_id: str, session=Depends(get_db)):
    chat = _chat(session, chat_id)
    card = BY_ID.get(chat.demo_card_id)
    if card is None:
        raise HTTPException(status_code=400, detail="Hội thoại này không gắn kịch bản demo.")
    a_text = "\n".join(session.scalars(select(ChatMessage.content).where(ChatMessage.chat_id == chat_id, ChatMessage.role == "A")).all())
    from app.agentb.intel import summary

    return chat_score(card, a_text, summary(session, chat_id), chat.risk_level, chat.collect_result or {}, lambda sid: session.get(Script, sid))


@router.get("/scripts", dependencies=[Depends(require_admin)])
def scripts(approved: int | None = None, session=Depends(get_db)):
    query = select(Script)
    if approved is not None:
        query = query.where(Script.approved == approved)
    rows = session.scalars(query.order_by(Script.updated_at.desc())).all()
    return [
        {"id": s.id, "title": s.title, "category": s.category, "parent_id": s.parent_id, "approved": s.approved, "status": s.status, "description": s.description or s.summary, "script": s.script, "review_note": s.review_note, "conversation_id": s.conversation_id}
        for s in rows
    ]


@router.post("/scripts/{script_id}/approve", dependencies=[Depends(require_admin)])
def script_approve(script_id: str, request: Request, session=Depends(get_db)):
    script = collector.approve(session, script_id, request.app.state.provider)
    if script is None:
        raise HTTPException(status_code=404, detail="Không thấy kịch bản.")
    session.commit()
    return {"id": script.id, "approved": script.approved}


@router.post("/scripts/{script_id}/reject", dependencies=[Depends(require_admin)])
def script_reject(script_id: str, session=Depends(get_db)):
    script = collector.reject(session, script_id)
    if script is None:
        raise HTTPException(status_code=404, detail="Không thấy kịch bản.")
    session.commit()
    return {"id": script.id, "approved": script.approved}


@router.post("/intel/verdicts", dependencies=[Depends(require_admin)])
def intel_verdict(body: VerdictIn, session=Depends(get_db)):
    if body.verdict not in ("scam", "legit"):
        raise HTTPException(status_code=400, detail="verdict là scam hoặc legit.")
    from app.agentb.intel import normalize

    row = IntelVerdict(id=uuid.uuid4().hex, kind=body.kind, value=normalize(body.kind, body.value), verdict=body.verdict, note=body.note[:500])
    session.add(row)
    session.commit()
    return {"id": row.id, "kind": row.kind, "value": row.value, "verdict": row.verdict}


@router.post("/demo/reset", dependencies=[Depends(require_admin)])
def demo_reset(session=Depends(get_db)):
    """Delete demo chats and the pending scripts they produced."""
    chats = session.scalars(select(Chat).where(Chat.demo_card_id != "")).all()
    ids = [c.id for c in chats]
    drafts = [c.draft_script_id for c in chats if c.draft_script_id]
    removed_scripts = 0
    if drafts:
        removed_scripts = session.execute(delete(Script).where(Script.id.in_(drafts), Script.approved == 0)).rowcount or 0
    if ids:
        session.execute(delete(Intel).where(Intel.chat_id.in_(ids)))
        session.execute(delete(ChatMessage).where(ChatMessage.chat_id.in_(ids)))
        session.execute(delete(Chat).where(Chat.id.in_(ids)))
    session.commit()
    return {"chats": len(ids), "scripts": removed_scripts}


def start_background(app) -> threading.Event:
    """Wire the runner's post-send hook and the idle sweeper that collects quiet chats."""
    from datetime import datetime, timedelta, timezone

    runner = app.state.runner
    factory = app.state.Session
    provider = app.state.provider
    settings = app.state.settings

    def after_send(chat_id: str) -> None:
        threading.Thread(target=collector.maybe_collect, args=(factory, provider, chat_id), daemon=True).start()

    runner.on_sent.append(after_send)
    stop = threading.Event()

    def sweep() -> None:
        while not stop.wait(60):
            try:
                cutoff = datetime.now(timezone.utc) - timedelta(seconds=float(settings.b_idle_collect_s))
                with factory() as session:
                    ids = session.scalars(
                        select(Chat.id).where(Chat.status == "active", Chat.risk_level >= 2, Chat.data_use == "contribute", Chat.updated_at < cutoff)
                    ).all()
                for chat_id in ids:
                    with factory() as session:
                        chat = session.get(Chat, chat_id)
                        if chat is None or (chat.collect_result or {}).get("idle_turn") == chat.turn:
                            continue
                    result = collector.maybe_collect(factory, provider, chat_id, idle=True)
                    with factory() as session:
                        chat = session.get(Chat, chat_id)
                        if chat is not None:
                            data = dict(chat.collect_result or {})
                            data["idle_turn"] = chat.turn
                            chat.collect_result = data
                            session.commit()
                    del result
            except Exception:
                import logging

                logging.getLogger(__name__).warning("Quét hội thoại im lặng lỗi.", exc_info=True)

    threading.Thread(target=sweep, name="b-idle-sweep", daemon=True).start()
    return stop
