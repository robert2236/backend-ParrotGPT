from pathlib import Path

import pdfplumber
from langchain_core.documents import Document

from src.config import ENABLE_IMAGE_DESCRIPTIONS
from src.vision import describir_imagenes_pdf


def cargar_pdf(ruta: str | Path) -> list[Document]:
    # Descripciones de imágenes (best-effort, gemini). Se piden una sola
    # vez por documento y se anaden por pagina al contenido.
    descripciones: dict[int, list[str]] = {}
    if ENABLE_IMAGE_DESCRIPTIONS:
        try:
            descripciones = describir_imagenes_pdf(ruta)
        except Exception as e:
            print(f"[vision] Error describiendo imágenes del PDF: {e}")
            descripciones = {}

    documentos = []
    with pdfplumber.open(ruta) as pdf:
        for i, pagina in enumerate(pdf.pages):
            texto_principal = pagina.extract_text() or ""

            tablas = pagina.extract_tables()
            texto_tablas = ""
            for tabla in tablas:
                for fila in tabla:
                    texto_tablas += " | ".join(celda or "" for celda in fila) + "\n"

            contenido = texto_principal
            if texto_tablas:
                contenido += "\n[Tabla]\n" + texto_tablas

            for desc in descripciones.get(i + 1, []):
                contenido += f"\n[Imagen pág {i + 1}]: {desc}"

            if contenido.strip():
                documentos.append(Document(
                    page_content=contenido,
                    metadata={"pagina": i + 1, "fuente": str(ruta)}
                ))
    return documentos
