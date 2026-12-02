"""Tests de búsqueda web: unitarios de search_web e integración de /api/chat.

Todo está mockeado: no hay llamadas a DuckDuckGo/Tavily, Gemini ni Supabase.
Ejecutar desde la raíz del backend:

    .venv\\Scripts\\python.exe -m pytest tests -q
"""

from src import search_service
from src.search_service import construir_bloque_web, formatear_resultados_web, search_web

RESULTADOS_DDGS = [
    {
        "title": "FastAPI",
        "href": "https://fastapi.tiangolo.com/",
        "body": "Framework web moderno y rápido para construir APIs con Python.",
    },
    {
        "title": "Starlette",
        "href": "https://starlette.io/",
        "body": "Base ligera sobre la que se construye FastAPI.",
    },
    {
        "title": "Documentacion Python",
        "href": "https://docs.python.org/3/",
        "body": "Referencia oficial del lenguaje Python.",
    },
]

RESULTADOS_WEB = [
    {
        "title": "FastAPI",
        "snippet": "Framework web moderno y rápido para construir APIs con Python.",
        "url": "https://fastapi.tiangolo.com/",
        "source": "duckduckgo",
    },
    {
        "title": "Starlette",
        "snippet": "Base ligera sobre la que se construye FastAPI.",
        "url": "https://starlette.io/",
        "source": "duckduckgo",
    },
]


class FakeDDGS:
    """DuckDuckGo simulado: mismo contrato que ddgs.DDGS."""

    resultado = RESULTADOS_DDGS
    error: Exception | None = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def text(self, query, **kwargs):
        if FakeDDGS.error:
            raise FakeDDGS.error
        max_results = kwargs.get("max_results") or 5
        return FakeDDGS.resultado[:max_results]


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


# ==================== UNITARIOS: search_web ====================


def test_search_web_retorna_resultados_estructurados(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.setattr(search_service, "DDGS", FakeDDGS)

    resultados = search_web("fastapi tutorial")

    assert isinstance(resultados, list)
    assert len(resultados) == 3
    for r in resultados:
        assert set(r) >= {"title", "snippet", "url", "source"}
        assert r["title"] and r["url"]
        assert r["url"].startswith("http")
        assert r["source"] == "duckduckgo"


def test_search_web_respeta_max_results(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.setattr(search_service, "DDGS", FakeDDGS)

    resultados = search_web("fastapi tutorial", max_results=2)

    assert len(resultados) == 2


def test_search_web_sin_conexion_retorna_lista_vacia(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    FakeDDGS.error = ConnectionError("rate limited")
    monkeypatch.setattr(search_service, "DDGS", FakeDDGS)
    try:
        assert search_web("cualquier cosa") == []
    finally:
        FakeDDGS.error = None


def test_search_web_consulta_vacia_retorna_lista_vacia(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    assert search_web("   ") == []
    assert search_web("") == []
    assert search_web("algo", max_results=0) == []


def test_search_web_usa_tavily_si_hay_api_key(monkeypatch):
    """Con TAVILY_API_KEY presente se usa Tavily y no DuckDuckGo."""
    llamadas = {}

    def _fake_post(url, json=None, timeout=None):
        llamadas["url"] = url
        llamadas["json"] = json
        llamadas["timeout"] = timeout
        return FakeResponse(
            {
                "results": [
                    {
                        "title": "Tavily result",
                        "url": "https://ejemplo.com/tavily",
                        "content": "Contenido devuelto por Tavily.",
                    }
                ]
            }
        )

    monkeypatch.setenv("TAVILY_API_KEY", "tvly-key-de-prueba")
    monkeypatch.setattr(search_service.requests, "post", _fake_post)
    monkeypatch.setattr(
        search_service,
        "DDGS",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("no debe usar DDGS")),
    )

    resultados = search_web("noticias ia", max_results=1)

    assert llamadas["url"] == search_service.TAVILY_URL
    assert llamadas["json"]["query"] == "noticias ia"
    assert llamadas["json"]["max_results"] == 1
    assert len(resultados) == 1
    assert resultados[0]["source"] == "tavily"
    assert resultados[0]["url"] == "https://ejemplo.com/tavily"
    assert resultados[0]["snippet"] == "Contenido devuelto por Tavily."


def test_formatear_resultados_web_y_bloque():
    bloque = formatear_resultados_web(RESULTADOS_WEB)
    assert "Resultados de búsqueda web:" in bloque
    assert "https://fastapi.tiangolo.com/" in bloque
    assert formatear_resultados_web([]) == ""

    bloque_completo = construir_bloque_web(RESULTADOS_WEB, "es")
    assert "[Source](URL)" in bloque_completo
    assert construir_bloque_web([], "es") == ""


# ==================== INTEGRACIÓN: /api/chat ====================


def _payload(**extra):
    payload = {
        "pregunta": "¿Qué es FastAPI?",
        "session_id": "ses-test-web",
        "modo": "general",
        "idioma": "es",
    }
    payload.update(extra)
    return payload


def test_chat_con_enable_web_search(client, fake_llm, search_calls, persist_calls):
    search_calls["resultados"] = RESULTADOS_WEB

    respuesta = client.post("/api/chat", json=_payload(enable_web_search=True))

    assert respuesta.status_code == 200
    datos = respuesta.json()

    # El buscador se usó con la pregunta del usuario.
    assert search_calls["calls"] == [{"query": "¿Qué es FastAPI?", "max_results": 3}]

    # La respuesta expone las fuentes web.
    assert datos["web_sources"] == RESULTADOS_WEB
    assert datos["modo_usado"] == "general"
    assert datos["respuesta"] == "Respuesta de prueba del asistente."

    # El prompt enviado al LLM incluye resultados y la instrucción de citación.
    prompt = fake_llm.prompts[0]
    assert "=== CONTEXTO ADICIONAL: BÚSQUEDA WEB ===" in prompt
    assert "https://fastapi.tiangolo.com/" in prompt
    assert "[Source](URL)" in prompt
    assert "¿Qué es FastAPI?" in prompt

    # La interacción quedó registrada para Supabase.
    assert len(persist_calls["calls"]) == 1
    interaccion = persist_calls["calls"][0]
    assert interaccion["session_id"] == "ses-test-web"
    assert interaccion["user_prompt"] == "¿Qué es FastAPI?"
    assert interaccion["bot_response"] == "Respuesta de prueba del asistente."
    assert interaccion["sources"] == [
        "https://fastapi.tiangolo.com/",
        "https://starlette.io/",
    ]
    assert interaccion["user_id"] == "user_test"
    assert interaccion["modo"] == "general"


def test_chat_sin_web_search_no_busca(client, fake_llm, search_calls, persist_calls):
    respuesta = client.post("/api/chat", json=_payload(enable_web_search=False))

    assert respuesta.status_code == 200
    datos = respuesta.json()

    assert search_calls["calls"] == []
    assert datos["web_sources"] == []
    assert "BÚSQUEDA WEB" not in fake_llm.prompts[0]

    # La persistencia ocurre igualmente (sin URLs de origen).
    assert len(persist_calls["calls"]) == 1
    assert persist_calls["calls"][0]["sources"] == []


def test_chat_fallo_del_buscador_no_rompe(client, fake_llm, persist_calls, monkeypatch):
    def _explota(*args, **kwargs):
        raise RuntimeError("DuckDuckGo caído")

    monkeypatch.setattr("api.main.search_web", _explota)

    respuesta = client.post("/api/chat", json=_payload(enable_web_search=True))

    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["web_sources"] == []
    assert "BÚSQUEDA WEB" not in fake_llm.prompts[0]


def test_chat_registra_sesion_en_historial(
    client, fake_llm, db_calls, search_calls, persist_calls
):
    search_calls["resultados"] = RESULTADOS_WEB

    respuesta = client.post(
        "/api/chat", json=_payload(enable_web_search=True)
    )
    assert respuesta.status_code == 200

    roles = [c["args"][1] for c in db_calls["messages"]]
    assert roles == ["user", "assistant"]
    assert db_calls["sesiones"], "la sesión debe actualizarse"
    assert persist_calls["calls"][0]["sources"] == [
        r["url"] for r in RESULTADOS_WEB
    ]
