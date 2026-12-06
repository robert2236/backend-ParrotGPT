import os
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent

# Carga .env (Supabase, Gemini, Clerk, ...) antes de leer cualquier variable.
load_dotenv(RAIZ / ".env", override=False)

# --- LLM CONFIGURACIÓN CON GEMINI ---
PROVEEDOR_LLM = "gemini"
# Modelo gratuito recomendado de alta velocidad y 1M de ventana de contexto:
LLM_MODELO = os.getenv("LLM_MODELO", "gemini-2.5-flash")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

# --- EMBEDDINGS Y RAG ---
EMBEDDINGS_MODELO = "paraphrase-multilingual-MiniLM-L12-v2"
CHUNK_SIZE = 800
CHUNK_OVERLAP = 150
RETRIEVER_K = 4

# --- VISIÓN (descripción de imágenes embebidas en PDFs con Gemini) ---
ENABLE_IMAGE_DESCRIPTIONS = (
    os.getenv("ENABLE_IMAGE_DESCRIPTIONS", "true").strip().lower()
    in ("1", "true", "yes", "on")
)
VISION_MIN_PX = int(os.getenv("VISION_MIN_PX", "100"))
VISION_MAX_POR_PAGINA = int(os.getenv("VISION_MAX_POR_PAGINA", "3"))
VISION_MAX_IMAGENES = int(os.getenv("VISION_MAX_IMAGENES", "20"))
VISION_MODELO = os.getenv("VISION_MODELO", "gemini-2.5-flash")

RUTA_PDF = RAIZ / "data" / "pdf"
RUTA_BD_VECTORIAL = str(RAIZ / "data" / "vectorial")


#version with local model config
""" from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

LLM_MODELO = "llama3.2"
EMBEDDINGS_MODELO = "paraphrase-multilingual-MiniLM-L12-v2"

CHUNK_SIZE = 800
CHUNK_OVERLAP = 150

RETRIEVER_K = 4

RUTA_PDF = RAIZ / "data" / "pdf"
RUTA_BD_VECTORIAL = str(RAIZ / "data" / "vectorial")
 """