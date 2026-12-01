"""Receive transferred telephone calls from Asterisk AudioSocket on loopback."""
import argparse
import asyncio
import logging
import struct
import subprocess
from types import SimpleNamespace
from uuid import UUID

import numpy as np

from app.api.routes import ConversationIn, MessageIn, create_conversation, post_message
from app.config import get_settings
from app.database import make_engine, make_session_factory
from app.llm.factory import build_provider
from app.models import Conversation, Persona

NOTICE = ("Đây là trợ lý tự động. Phím một để đồng ý lưu bản chép lời riêng và gửi "
          "nội dung cho mô hình xử lý. Phím không để kết thúc.")
READY = "A lô, tôi đang nghe. Anh chị cần trao đổi việc gì?"
log = logging.getLogger("honeypot.phone")


class Speech:
    def __init__(self, model):
        from faster_whisper import WhisperModel
        self.model = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=4)

    def hear(self, pcm):
        # Whisper expects mono 16 kHz float, AudioSocket supplies 8 kHz signed PCM.
        samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
        audio = np.interp(np.arange(2 * len(samples)) / 2, np.arange(len(samples)), samples)
        segments, _ = self.model.transcribe(audio.astype(np.float32), language="vi",
                                            beam_size=3, condition_on_previous_text=False)
        return " ".join(s.text.strip() for s in segments).strip()[:2000]

    @staticmethod
    def say(text):
        wav = subprocess.run(["espeak-ng", "--stdout", "-v", "vi", "-s", "145", "--stdin"],
                             input=text.encode(), capture_output=True, check=True, timeout=10)
        return subprocess.run(["ffmpeg", "-v", "error", "-i", "pipe:0", "-f", "s16le",
                               "-ar", "8000", "-ac", "1", "pipe:1"], input=wav.stdout,
                              capture_output=True, check=True, timeout=10).stdout


class PhoneAgent:
    def __init__(self, factory, settings, provider):
        self.factory = factory
        self.request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(
            settings=settings, provider=provider)))

    def open(self):
        with self.factory.begin() as session:
            row = create_conversation(ConversationIn(persona_id="ba-nam", channel="voice"),
                                      self.request, session)
            call = session.get(Conversation, row["id"])
            call.state = {**call.state, "external_source": "phone_call"}
            return call.id

    def reply(self, cid, text):
        with self.factory.begin() as session:
            reply = post_message(cid, MessageIn(text=text), self.request, session)
            return reply["victim_message"]["content"]

    def close(self, cid):
        with self.factory.begin() as session:
            session.get(Conversation, cid).status = "ended"


async def frame(reader):
    kind, length = struct.unpack("!BH", await reader.readexactly(3))
    if length > 8192:
        raise ValueError("Oversized frame")
    return kind, await reader.readexactly(length)


async def call(reader, writer, speech, agent, notice, ready):
    cid = None
    turn = None
    player = None
    incoming = None
    closed = asyncio.Event()
    # Fixed cadence also keeps Asterisk alive while inference is running.
    outgoing = bytearray(notice)

    async def play():
        while True:
            data = bytes(outgoing[:320]).ljust(320, b'\0')
            del outgoing[:320]
            writer.write(b'\x10\x01\x40' + data)
            await writer.drain()
            await asyncio.sleep(.02)

    async def respond(audio):
        text = await asyncio.to_thread(speech.hear, audio)
        if closed.is_set():
            return
        reply = await asyncio.to_thread(agent.reply, cid, text) if text else "Xin nói lại giúp tôi."
        if not closed.is_set():
            outgoing.extend(await asyncio.to_thread(speech.say, reply))

    try:
        kind, raw_id = await asyncio.wait_for(frame(reader), 3)
        if kind != 1 or len(raw_id) != 16 or not UUID(bytes=raw_id).int:
            return
        player = asyncio.create_task(play())
        audio = bytearray()
        quiet = 0
        loop = asyncio.get_running_loop()
        deadline = loop.time() + 35
        while loop.time() < deadline:
            if player.done():
                player.result()
            if turn and turn.done():
                turn.result()
                turn = None
            if incoming is None:
                incoming = asyncio.create_task(frame(reader))
            done, _ = await asyncio.wait({incoming}, timeout=min(.75, max(.01, deadline-loop.time())))
            if not done:
                # A PBX using silence suppression may send no trailing audio frames.
                if audio and len(audio) - quiet >= 2400:
                    turn = asyncio.create_task(respond(bytes(audio)))
                audio.clear()
                quiet = 0
                continue
            kind, data = incoming.result()
            incoming = None
            if kind in (0, 255) or kind == 3 and data == b"0":
                break
            if kind == 3 and data == b"1" and cid is None:
                cid = await asyncio.to_thread(agent.open)
                outgoing[:] = ready
                deadline = loop.time() + 300
                continue
            if cid is None or outgoing or turn or kind != 16 or not data or len(data) % 2:
                continue
            loud = np.mean(np.abs(np.frombuffer(data, dtype="<i2").astype(np.int32))) > 180
            if loud or audio:
                audio.extend(data)
                quiet = 0 if loud else quiet + len(data)
            if quiet >= 12000 or len(audio) >= 16_000 * 12:
                if len(audio) - quiet >= 2400:
                    turn = asyncio.create_task(respond(bytes(audio)))
                audio.clear()
                quiet = 0
    except (EOFError, ConnectionError, TimeoutError):
        pass
    except Exception as exc:
        log.warning("Cuộc gọi dừng: %s", type(exc).__name__)
    finally:
        closed.set()
        if player:
            player.cancel()
            await asyncio.gather(player, return_exceptions=True)
        if incoming:
            incoming.cancel()
            await asyncio.gather(incoming, return_exceptions=True)
        writer.close()
        if turn:
            await asyncio.gather(turn, return_exceptions=True)
        if cid:
            await asyncio.to_thread(agent.close, cid)


async def main(port, model):
    settings = get_settings()
    if not settings.admin_token.strip():
        raise SystemExit("Đặt ADMIN_TOKEN trước khi nhận cuộc gọi.")
    speech = Speech(model)
    notice, ready = speech.say(NOTICE), speech.say(READY)
    factory = make_session_factory(make_engine(settings.database_url))
    with factory() as session:
        if not session.get(Persona, "ba-nam"):
            raise SystemExit("Khởi tạo Honeypot API trước.")
    # Local keyword retrieval avoids a network round trip before the turn deadline.
    voice_settings = settings.model_copy(update={"embed_provider": "none",
                                                  "turn_deadline": min(6, settings.turn_deadline)})
    agent = PhoneAgent(factory, voice_settings, build_provider(voice_settings))
    busy = False

    async def accept(reader, writer):
        nonlocal busy
        if busy:
            writer.close()
            return
        busy = True
        try:
            await call(reader, writer, speech, agent, notice, ready)
        finally:
            busy = False

    server = await asyncio.start_server(accept, "127.0.0.1", port)
    print(f"Honeypot Voice: 127.0.0.1:{port}", flush=True)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=9092)
    parser.add_argument("--model", default="base", help="Multilingual faster-whisper model or local directory")
    args = parser.parse_args()
    asyncio.run(main(args.port, args.model))
