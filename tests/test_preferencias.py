"""Endpoints de preferencias usados por el frontend: /api/mode y /api/language."""


def test_mode_get_put_y_validacion(client, monkeypatch):
    store: dict = {}
    monkeypatch.setattr("api.main.get_preference", lambda clave: store.get(clave))
    monkeypatch.setattr(
        "api.main.set_preference", lambda clave, valor: store.__setitem__(clave, valor)
    )

    # Por defecto (sin preferencia guardada) devuelve rag.
    assert client.get("/api/mode").json() == {"modo": "rag"}

    # PUT persiste y GET lo devuelve.
    assert client.put("/api/mode", json={"modo": "hibrido"}).status_code == 200
    assert store["mode"] == "hibrido"
    assert client.get("/api/mode").json() == {"modo": "hibrido"}

    # Modo inválido -> 400 (antes el frontend recibía 404).
    assert client.put("/api/mode", json={"modo": "otro"}).status_code == 400


def test_language_get_put_y_validacion(client, monkeypatch):
    store: dict = {}
    monkeypatch.setattr("api.main.get_preference", lambda clave: store.get(clave))
    monkeypatch.setattr(
        "api.main.set_preference", lambda clave, valor: store.__setitem__(clave, valor)
    )

    assert client.get("/api/language").json() == {"idioma": "es"}

    assert client.put("/api/language", json={"idioma": "fr"}).status_code == 200
    assert store["language"] == "fr"
    assert client.get("/api/language").json() == {"idioma": "fr"}

    assert client.put("/api/language", json={"idioma": "zz"}).status_code == 400
