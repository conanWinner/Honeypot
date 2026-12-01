"""AudioSocket regression on loopback, synthetic media, fresh private SQLite."""
import asyncio
import struct
import tempfile
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select

from app.config import Settings
from app.database import init_database, make_engine, make_session_factory
from app.llm.mock import MockProvider
from app.models import Conversation, Message
from app.services.library import finish_conversation, seed
from scripts.phone_bot import PhoneAgent, call, frame


async def check():
    folder = Path(tempfile.mkdtemp(prefix="honeypot-phone-"))
    engine = make_engine(f"sqlite:///{folder / 'pilot.sqlite'}")
    init_database(engine)
    factory = make_session_factory(engine)
    with factory.begin() as session:
        seed(session)
    provider = MockProvider()
    agent = PhoneAgent(factory, Settings(_env_file=None), provider)
    turns = []

    class Speech:
        def hear(self, audio):
            assert len(audio) >= 3200
            return "Tôi gọi từ ngân hàng."

        def say(self, reply):
            turns.append(reply)
            return b'\x34\x12' * 160

    async def run_case(consent):
        finished = asyncio.Event()

        async def accept(reader, writer):
            try:
                await call(reader, writer, Speech(), agent, b'', b'')
            finally:
                finished.set()

        async with await asyncio.start_server(accept, '127.0.0.1', 0) as server:
            reader, writer = await asyncio.open_connection(*server.sockets[0].getsockname()[:2])

            def send(kind, data):
                writer.write(struct.pack('!BH', kind, len(data)) + data)

            send(1, uuid4().bytes)
            sample = b'\x11\x11' * 160
            for _ in range(12):
                send(16, sample)
            if consent:
                send(3, b'1')
                for _ in range(12):
                    send(16, sample)
                # No trailing audio, as on a trunk using silence suppression.
                async with asyncio.timeout(10):
                    while (await frame(reader))[1] != b'\x34\x12' * 160:
                        pass
            send(3, b'0')
            await writer.drain()
            await asyncio.wait_for(finished.wait(), 5)
            writer.close()
            await writer.wait_closed()

    await run_case(False)
    with factory() as session:
        assert not session.scalars(select(Conversation)).all()
    await run_case(True)
    with factory() as session:
        conv = session.scalars(select(Conversation)).one()
        assert conv.status == 'ended' and conv.state['external_source'] == 'phone_call'
        assert len(turns) == 1
        assert len(session.scalars(select(Message)).all()) == 2
        try:
            finish_conversation(session, conv, provider)
        except ValueError as err:
            assert 'giữ riêng' in str(err)
        else:
            raise AssertionError('Phone transcript must stay private')
    print('PASS: consent, voice turn, PCM reply, stop, private transcript.')


if __name__ == '__main__':
    asyncio.run(check())
