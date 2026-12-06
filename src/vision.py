"""Descripción de imágenes embebidas en PDFs usando Gemini.

Flujo: extraer bitmaps con pypdfium2 -> filtrar chicos/duplicados ->
describir con Gemini -> devolver {pagina: [descripciones]} para que el
loader las anexe como texto indexable en Chroma.

Todo es best-effort: cualquier fallo se loguea y se continúa sin
descripción para nunca romper la ingesta de documentos.
"""

import base64
import hashlib
import io
from pathlib import Path

import pypdfium2 as pdfium

from src.config import (
    GEMINI_API_KEY,
    VISION_MAX_IMAGENES,
    VISION_MAX_POR_PAGINA,
    VISION_MIN_PX,
    VISION_MODELO,
)

# Caché por proceso: hash MD5 del PNG -> descripción (evita repetir
# logos/iconos iguales entre páginas y documentos en la misma sesión).
_cache: dict[str, str] = {}

_PROMPT = (
    "Describí esta imagen extraída de un documento PDF. "
    "Si es un gráfico, tabla, diagrama o fórmula, transcribí los datos "
    "visibles (valores, ejes, leyendas, términos). "
    "Respondé en español, máximo 80 palabras, sin preámbulos ni saludos."
)


def extraer_imagenes(ruta_pdf: str | Path) -> list[dict]:
    """Extrae imágenes relevantes del PDF.

    Devuelve [{"pagina": int, "hash": str, "png": bytes}, ...].
    Descarta imágenes menores a VISION_MIN_PX y duplicados (por hash).
    """
    resultados: list[dict] = []
    vistos: set[str] = set()

    try:
        pdf = pdfium.PdfDocument(str(ruta_pdf))
    except Exception as e:
        print(f"[vision] No se pudo abrir el PDF para extraer imágenes: {e}")
        return []

    try:
        for indice in range(len(pdf)):
            if len(resultados) >= VISION_MAX_IMAGENES:
                break
            try:
                objetos = pdf[indice].get_objects(
                    filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE]
                )
            except Exception:
                continue

            por_pagina = 0
            for objeto in objetos:
                if (
                    len(resultados) >= VISION_MAX_IMAGENES
                    or por_pagina >= VISION_MAX_POR_PAGINA
                ):
                    break
                try:
                    ancho, alto = objeto.get_px_size()
                    if ancho < VISION_MIN_PX or alto < VISION_MIN_PX:
                        continue
                    pil = objeto.get_bitmap().to_pil()
                    buffer = io.BytesIO()
                    pil.save(buffer, format="PNG")
                    png = buffer.getvalue()
                except Exception:
                    continue

                digest = hashlib.md5(png).hexdigest()
                if digest in vistos:
                    continue
                vistos.add(digest)
                resultados.append(
                    {"pagina": indice + 1, "hash": digest, "png": png}
                )
                por_pagina += 1
    finally:
        try:
            pdf.close()
        except Exception:
            pass

    return resultados


def describir_imagen(png_bytes: bytes) -> str:
    """Describe una imagen con Gemini. Lanza en caso de error de red/API."""
    from langchain_core.messages import HumanMessage
    from langchain_google_genai import ChatGoogleGenerativeAI

    from src.llm import _extraer_texto

    llm = ChatGoogleGenerativeAI(
        model=VISION_MODELO,
        google_api_key=GEMINI_API_KEY,
        temperature=0,
        max_output_tokens=300,
    )
    b64 = base64.b64encode(png_bytes).decode("ascii")
    mensaje = HumanMessage(
        content=[
            {"type": "text", "text": _PROMPT},
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/png;base64,{b64}"},
            },
        ]
    )
    respuesta = llm.invoke([mensaje])
    texto = _extraer_texto(getattr(respuesta, "content", respuesta)).strip()
    return texto


def describir_imagenes_pdf(ruta_pdf: str | Path) -> dict[int, list[str]]:
    """Devuelve {pagina: [descripción, ...]} para las imágenes del PDF.

    Requiere GEMINI_API_KEY. Nunca lanza: los fallos individuales se
    omiten y los generales devuelven {}.
    """
    if not GEMINI_API_KEY:
        print("[vision] GEMINI_API_KEY no configurada; sin descripciones.")
        return {}

    try:
        imagenes = extraer_imagenes(ruta_pdf)
    except Exception as e:
        print(f"[vision] Error extrayendo imágenes: {e}")
        return {}

    if not imagenes:
        return {}

    resultado: dict[int, list[str]] = {}
    for img in imagenes:
        try:
            digest = img["hash"]
            if digest in _cache:
                descripcion = _cache[digest]
            else:
                descripcion = describir_imagen(img["png"])
                if not descripcion:
                    continue
                _cache[digest] = descripcion
            resultado.setdefault(img["pagina"], []).append(descripcion)
        except Exception as e:
            print(
                f"[vision] Error describiendo imagen de página "
                f"{img['pagina']}: {e}"
            )
    return resultado
