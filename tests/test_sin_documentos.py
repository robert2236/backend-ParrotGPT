"""Los early-returns sin documentos deben persistir el intercambio.

Antes, ni `/api/ask` ni `/api/chat` (modo rag sin documentos) guardaban nada:
el usuario preguntaba y el chat quedaba vacío, dando la sensación de que la
app solo "pedía un PDF".
"""


class _FakeBD:
    """Chroma vacío: count() == 0 (sin documentos indexados)."""

    class _Collection:
        def count(self):
            return 0

    _collection = _Collection()


def test_chat_rag_sin_documentos_persiste_historial(client, db_calls, monkeypatch):
    monkeypatch.setattr("src.vector_store.cargar_bd", lambda: _FakeBD())

    respuesta = client.post(
        "/api/chat",
        json={
            "pregunta": "¿Qué dice el documento?",
            "session_id": "ses-sin-docs",
            "modo": "rag",
            "idioma": "es",
        },
    )

    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["modo_usado"] == "rag"
    assert "documentos" in datos["respuesta"].lower()

    roles = [c["args"][1] for c in db_calls["messages"]]
    assert roles == ["user", "assistant"]
    assert db_calls["messages"][1]["args"][2] == datos["respuesta"]
    assert db_calls["sesiones"], "la sesión debe crearse/actualizarse"


def test_ask_sin_documentos_persiste_historial(client, db_calls, monkeypatch):
    monkeypatch.setattr("src.vector_store.cargar_bd", lambda: _FakeBD())

    respuesta = client.post(
        "/api/ask",
        json={"pregunta": "¿Qué dice el documento?", "session_id": "ses-ask-vacio"},
    )

    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert "documentos" in datos["respuesta"].lower()

    roles = [c["args"][1] for c in db_calls["messages"]]
    assert roles == ["user", "assistant"]
    assert db_calls["sesiones"], "la sesión debe crearse/actualizarse"


def test_chat_general_sin_documentos_no_pide_pdf(client, fake_llm, db_calls):
    """Modo general sin documentos: responde sin pedir PDF."""
    respuesta = client.post(
        "/api/chat",
        json={
            "pregunta": "¿Qué es ParrotGPT?",
            "session_id": "ses-general",
            "modo": "general",
            "idioma": "es",
        },
    )

    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["respuesta"] == fake_llm.respuesta
    assert "pdf" not in datos["respuesta"].lower()
    assert [c["args"][1] for c in db_calls["messages"]] == ["user", "assistant"]
