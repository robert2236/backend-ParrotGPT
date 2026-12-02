"""Servicio de búsqueda web para ParrotGPT.

Proveedores soportados:
- Tavily: si existe la variable de entorno TAVILY_API_KEY.
- DuckDuckGo: por defecto (paquete `ddgs`, antes `duckduckgo_search`).

Ninguna función de este módulo lanza excepciones hacia el caller: un fallo de
red o de rate limit se registra en el log y se retorna una lista vacía para que
el chat continúe sin contexto web.
"""

import os

import requests

try:
    from ddgs import DDGS
except ImportError:  # paquete original, renombrado a `ddgs`
    from duckduckgo_search import DDGS


TAVILY_URL = "https://api.tavily.com/search"
TIMEOUT_SEGUNDOS = 8

# Instrucción de citación inyectada junto a los resultados de búsqueda.
INSTRUCCIONES_CITAS = {
    "es": (
        "Usa los resultados de la búsqueda web cuando sean útiles: son contexto "
        "adicional válido, incluso en modo RAG. "
        "Incluye las referencias dentro de la respuesta con formato Markdown "
        "`[Source](URL)` (o `[Título del resultado](URL)`)."
    ),
    "en": (
        "Use the web search results when they are useful: they are valid "
        "additional context, even in RAG mode. "
        "Include references inside the answer using Markdown format "
        "`[Source](URL)` (or `[Result title](URL)`)."
    ),
    "fr": (
        "Utilisez les résultats de recherche web s'ils sont utiles : ils sont un "
        "contexte additionnel valide, y compris en mode RAG. "
        "Incluez les références dans la réponse au format Markdown "
        "`[Source](URL)` (ou `[Titre du résultat](URL)`)."
    ),
    "de": (
        "Nutzen Sie die Web-Suchergebnisse, wenn sie hilfreich sind: Sie sind "
        "zusätzlicher gültiger Kontext, auch im RAG-Modus. "
        "Fügen Sie die Referenzen in der Antwort im Markdown-Format ein "
        "`[Source](URL)` (oder `[Titel des Ergebnisses](URL)`)."
    ),
}


def _normalizar(resultados: list[dict], proveedor: str, max_results: int) -> list[dict]:
    """Convierte la salida del proveedor al esquema {title, snippet, url, source}."""
    normalizados: list[dict] = []
    vistos: set[str] = set()

    for item in resultados or []:
        if len(normalizados) >= max_results:
            break

        titulo = (item.get("title") or item.get("name") or "").strip()
        url = (item.get("url") or item.get("href") or item.get("link") or "").strip()
        snippet = (
            item.get("snippet")
            or item.get("body")
            or item.get("content")
            or item.get("description")
            or ""
        ).strip()

        if not url or not titulo or url in vistos:
            continue

        vistos.add(url)
        normalizados.append(
            {
                "title": titulo,
                "snippet": snippet,
                "url": url,
                "source": proveedor,
            }
        )

    return normalizados


def _buscar_tavily(query: str, max_results: int, api_key: str) -> list[dict]:
    respuesta = requests.post(
        TAVILY_URL,
        json={
            "api_key": api_key,
            "query": query,
            "max_results": max_results,
            "include_answer": False,
        },
        timeout=TIMEOUT_SEGUNDOS,
    )
    respuesta.raise_for_status()
    return _normalizar(respuesta.json().get("results", []), "tavily", max_results)


def _buscar_duckduckgo(query: str, max_results: int) -> list[dict]:
    with DDGS() as ddgs:
        resultados = ddgs.text(query, max_results=max_results)
    return _normalizar(resultados, "duckduckgo", max_results)


def search_web(query: str, max_results: int = 3) -> list[dict]:
    """Busca `query` en la web y retorna una lista de resultados estructurados.

    Cada resultado tiene la forma: {"title": str, "snippet": str, "url": str, "source": str}.

    Args:
        query: consulta del usuario.
        max_results: cantidad máxima de resultados (default 3).

    Returns:
        Lista de resultados, o una lista vacía si no hay conexión/proveedor.
    """
    query = (query or "").strip()
    if not query or max_results <= 0:
        return []

    max_results = min(max_results, 10)
    api_key = os.getenv("TAVILY_API_KEY", "").strip()

    try:
        if api_key:
            return _buscar_tavily(query, max_results, api_key)
        return _buscar_duckduckgo(query, max_results)
    except Exception as e:
        print(f"[search] Fallo en la búsqueda web para '{query}': {e}")
        return []


def formatear_resultados_web(resultados: list[dict]) -> str:
    """Bloque de texto con los resultados, listo para inyectar en el prompt."""
    if not resultados:
        return ""

    lineas = ["Resultados de búsqueda web:"]
    for i, r in enumerate(resultados, start=1):
        snippet = r.get("snippet", "")
        lineas.append(f"{i}. {r.get('title', '')} - {snippet} (Fuente: {r.get('url', '')})")
    return "\n".join(lineas)


def instruccion_citas(idioma: str = "es") -> str:
    """Instrucción de citación en el idioma solicitado (fallback: español)."""
    return INSTRUCCIONES_CITAS.get((idioma or "es").lower()[:2], INSTRUCCIONES_CITAS["es"])


def construir_bloque_web(resultados: list[dict], idioma: str = "es") -> str:
    """Bloque completo (resultados + instrucción de citación) para el prompt.

    Retorna cadena vacía si no hay resultados.
    """
    bloque = formatear_resultados_web(resultados)
    if not bloque:
        return ""
    return f"{bloque}\n\n{instruccion_citas(idioma)}"
