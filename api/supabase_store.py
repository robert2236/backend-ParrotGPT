"""Persistencia de interacciones de chat en Supabase.

Estrategia:
1. Si existen SUPABASE_URL + (SUPABASE_SERVICE_ROLE_KEY | SUPABASE_ANON_KEY),
   se inserta con supabase-py en la tabla `chats` (ver supabase_schema.sql).
2. Si no hay credenciales, se inserta con SQLAlchemy en la tabla
   `chat_interactions` usando DATABASE_URL (en tu caso ya apunta a Supabase).

Nunca lanza excepciones: un fallo de persistencia solo genera un warning para
no romper la respuesta del chat.
"""

import json
import os
from datetime import datetime, timezone

import src.config  # carga las variables de .env antes de leerlas

_client_supabase = None


def _credenciales_supabase() -> tuple[str, str] | None:
    url = os.getenv("SUPABASE_URL", "").strip()
    key = (
        os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
        or os.getenv("SUPABASE_ANON_KEY", "").strip()
    )
    if url and key:
        return url, key
    return None


def _obtener_cliente():
    """Cliente supabase-py cacheado (se crea solo si hay credenciales)."""
    global _client_supabase
    if _client_supabase is not None:
        return _client_supabase

    credenciales = _credenciales_supabase()
    if not credenciales:
        return None

    from supabase import create_client  # import perezoso

    url, key = credenciales
    _client_supabase = create_client(url, key)
    return _client_supabase


def _urls_de_sources(sources) -> list[str]:
    """Normaliza `sources` a una lista de URLs (str)."""
    urls: list[str] = []
    for fuente in sources or []:
        if isinstance(fuente, str):
            url = fuente
        elif isinstance(fuente, dict):
            url = fuente.get("url") or fuente.get("href") or ""
        else:
            url = str(fuente)
        if url:
            urls.append(url)
    return urls


def guardar_interaccion(
    session_id: str,
    user_prompt: str,
    bot_response: str,
    sources: list | None = None,
    user_id: str | None = None,
    modo: str = "",
    idioma: str = "",
) -> bool:
    """Guarda una interacción de chat (prompt + respuesta + fuentes).

    Returns:
        True si se persistió correctamente, False en caso contrario.
    """
    urls = _urls_de_sources(sources)
    creado_en = datetime.now(timezone.utc).isoformat()

    # 1) supabase-py cuando hay credenciales REST.
    try:
        cliente = _obtener_cliente()
        if cliente is not None:
            cliente.table("chats").insert(
                {
                    "session_id": session_id,
                    "user_prompt": user_prompt,
                    "bot_response": bot_response,
                    "sources": urls,
                    "user_id": user_id,
                    "modo": modo,
                    "idioma": idioma,
                    "created_at": creado_en,
                }
            ).execute()
            return True
    except Exception as e:
        print(f"[supabase] No se pudo guardar la interacción con supabase-py: {e}")

    # 2) Fallback: misma base (DATABASE_URL) con SQLAlchemy.
    try:
        from api.database import ChatInteraccion, SessionLocal

        db = SessionLocal()
        try:
            db.add(
                ChatInteraccion(
                    session_id=session_id,
                    user_id=user_id,
                    user_prompt=user_prompt,
                    bot_response=bot_response,
                    sources=json.dumps(urls, ensure_ascii=False),
                    modo=modo,
                    idioma=idioma,
                )
            )
            db.commit()
            return True
        finally:
            db.close()
    except Exception as e:
        print(f"[supabase] No se pudo guardar la interacción en la BD local: {e}")
        return False
