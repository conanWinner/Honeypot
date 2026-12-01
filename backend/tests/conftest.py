import os
import tempfile

_fd, _PATH = tempfile.mkstemp(prefix="gianan-", suffix=".sqlite")
os.close(_fd)
os.environ["DATABASE_URL"] = f"sqlite+pysqlite:///{_PATH}"
os.environ["LLM_PROVIDER"] = "mock"
os.environ["GEMINI_API_KEY"] = ""
os.environ["OPENAI_API_KEY"] = ""
os.environ["ADMIN_TOKEN"] = ""
os.environ["RATE_LIMIT_ENABLED"] = "false"

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import create_app

get_settings.cache_clear()


@pytest.fixture(scope="session")
def app():
    application = create_app()
    with TestClient(application) as client:
        application.state.client = client
        yield application


@pytest.fixture(scope="session")
def client(app):
    return app.state.client


@pytest.fixture(autouse=True)
def _clean(app):
    yield
    from sqlalchemy import delete

    from app.models import Chat, ChatMessage, Intel, IntelVerdict, Script

    with app.state.Session() as session:
        session.execute(delete(Intel))
        session.execute(delete(IntelVerdict))
        session.execute(delete(ChatMessage))
        session.execute(delete(Chat))
        # Drafts collected from chats are removed so one test cannot change what the next matches against.
        session.execute(delete(Script).where(Script.id.like("hs-%")))
        session.commit()


@pytest.fixture(autouse=True)
def _no_cooling():
    from app.llm import openai_provider

    openai_provider._cooling.clear()
    yield
    openai_provider._cooling.clear()
