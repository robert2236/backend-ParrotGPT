"""Tests de src/vision.py y de la integración en src/loader.py."""

import hashlib
import io
from pathlib import Path

import pytest
from PIL import Image

import src.vision as vision
from src.loader import cargar_pdf
from src.vision import describir_imagenes_pdf, extraer_imagenes


def _crear_pdf_imagenes(ruta: Path, specs: list[tuple[int, int]]) -> Path:
    """Crea un PDF con una imagen por página (Pillow escribir PDF)."""
    paginas = [Image.new("RGB", (ancho, alto), (200, 30, 30)) for ancho, alto in specs]
    paginas[0].save(ruta, "PDF", save_all=True, append_images=paginas[1:])
    return ruta


@pytest.fixture(autouse=True)
def _limpiar_cache():
    vision._cache.clear()
    yield
    vision._cache.clear()


def test_extraer_imagenes_filtra_chicas_y_duplicadas(tmp_path):
    ruta = _crear_pdf_imagenes(
        tmp_path / "docs.pdf",
        [(200, 200), (10, 10), (200, 200)],  # grande, chica, duplicada
    )

    imagenes = extraer_imagenes(ruta)

    # La chica (< 100px) y la duplicada se descartan.
    assert len(imagenes) == 1
    assert imagenes[0]["pagina"] == 1
    assert imagenes[0]["png"].startswith(b"\x89PNG")
    # El hash coincide con el MD5 real del PNG.
    assert imagenes[0]["hash"] == hashlib.md5(imagenes[0]["png"]).hexdigest()


def test_extraer_imagenes_pdf_inexistente_no_lanza(tmp_path):
    assert extraer_imagenes(tmp_path / "no_existe.pdf") == []


def test_cargar_pdf_anade_descripcion_de_imagen(tmp_path, monkeypatch):
    ruta = _crear_pdf_imagenes(tmp_path / "con_img.pdf", [(200, 200)])

    monkeypatch.setattr("src.loader.ENABLE_IMAGE_DESCRIPTIONS", True)
    monkeypatch.setattr(
        "src.loader.describir_imagenes_pdf",
        lambda _ruta: {1: ["Gráfico de barras: ventas 2024 = 120."]},
    )

    docs = cargar_pdf(ruta)

    # La página solo tenía imagen (sin texto) y aun así genera Document.
    assert len(docs) == 1
    assert "[Imagen pág 1]: Gráfico de barras" in docs[0].page_content


def test_cargar_pdf_flag_off_no_pide_descripciones(tmp_path, monkeypatch):
    ruta = _crear_pdf_imagenes(tmp_path / "sin_flag.pdf", [(200, 200)])

    def _no_deberia_llamarse(_ruta):
        raise AssertionError("no debería describir imágenes con el flag off")

    monkeypatch.setattr("src.loader.ENABLE_IMAGE_DESCRIPTIONS", False)
    monkeypatch.setattr("src.loader.describir_imagenes_pdf", _no_deberia_llamarse)

    docs = cargar_pdf(ruta)

    # Sin descripción y sin texto: la página no genera Document.
    assert docs == []


def test_describir_imagenes_pdf_cachea_duplicados(tmp_path, monkeypatch):
    ruta = _crear_pdf_imagenes(tmp_path / "dup.pdf", [(200, 200), (200, 200)])

    llamadas: list[bytes] = []

    def _fake_describir(png: bytes) -> str:
        llamadas.append(png)
        return f"descripción nº {len(llamadas)}"

    monkeypatch.setattr(vision, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(vision, "describir_imagen", _fake_describir)

    resultado = describir_imagenes_pdf(ruta)
    # Segunda pasada (otro documento con la misma imagen): usa caché.
    resultado2 = describir_imagenes_pdf(ruta)

    # Duplicada entre páginas se descarta en la extracción y la caché
    # evita volver a llamar a Gemini en la segunda pasada.
    assert len(llamadas) == 1
    assert resultado == {1: ["descripción nº 1"]}
    assert resultado2 == {1: ["descripción nº 1"]}


def test_describir_imagenes_pdf_sin_api_key_devuelve_vacio(tmp_path, monkeypatch):
    ruta = _crear_pdf_imagenes(tmp_path / "sin_key.pdf", [(200, 200)])
    monkeypatch.setattr(vision, "GEMINI_API_KEY", "")

    assert describir_imagenes_pdf(ruta) == {}
