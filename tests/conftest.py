"""Fixtures compartidas: aislan los tests de red, Gemini, Chroma y Supabase."""

import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

# Se fija antes de importar api.main para que src.config (load_dotenv sin
# override) no monte el engine contra el Postgres remoto durante los tests.
os.environ.setdefault("DATABASE_URL", "")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api import main as api_main  # noqa: E402
from api.auth import get_current_user_id  # noqa: E402


class FakeLLM:
    """LLM de prueba: devuelve un texto fijo y registra los prompts."""

    def __init__(self, respuesta: str = "Respuesta de prueba del asistente."):
        self.respuesta = respuesta
        self.prompts: list[str] = []

    def invoke(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.respuesta

    def obtener_ultimo_usage(self) -> dict:
        return {"entrada": 5, "salida": 7}


@pytest.fixture
def fake_llm(monkeypatch) -> FakeLLM:
    llm = FakeLLM()
    monkeypatch.setattr(api_main, "obtener_llm", lambda *args, **kwargs: llm)
    return llm


@pytest.fixture
def db_calls(monkeypatch) -> dict:
    """Reemplaza toda persistencia local (SQLite/Postgres) por registradores."""
    calls = {"messages": [], "sesiones": [], "tokens": []}

    monkeypatch.setattr(api_main, "init_db", lambda: None)
    monkeypatch.setattr(api_main, "get_history", lambda *args, **kwargs: [])
    monkeypatch.setattr(
        api_main,
        "add_message",
        lambda *args, **kwargs: calls["messages"].append({"args": args, "kwargs": kwargs}),
    )
    monkeypatch.setattr(
        api_main,
        "crear_o_actualizar_sesion",
        lambda *args, **kwargs: calls["sesiones"].append({"args": args, "kwargs": kwargs}),
    )
    monkeypatch.setattr(
        api_main,
        "guardar_estadistica_tokens",
        lambda *args, **kwargs: calls["tokens"].append({"args": args, "kwargs": kwargs}),
    )
    return calls


@pytest.fixture
def search_calls(monkeypatch) -> dict:
    """search_web controlado por los tests (sin salir a la red)."""
    registro: dict = {"calls": [], "resultados": []}

    def _search_web(query: str, max_results: int = 3):
        registro["calls"].append({"query": query, "max_results": max_results})
        return list(registro["resultados"])

    monkeypatch.setattr(api_main, "search_web", _search_web)
    return registro


@pytest.fixture
def persist_calls(monkeypatch) -> dict:
    """Registro de las interacciones que se enviarían a Supabase."""
    registro: dict = {"calls": []}

    def _guardar_interaccion(**kwargs):
        registro["calls"].append(kwargs)
        return True

    monkeypatch.setattr(api_main, "guardar_interaccion", _guardar_interaccion)
    return registro


@pytest.fixture
def client(db_calls) -> TestClient:
    app = api_main.app
    app.dependency_overrides[get_current_user_id] = lambda: "user_test"
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
