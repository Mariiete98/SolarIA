"""Normas de seguridad y del proyecto que se comprueban solas en cada PR (ver CLAUDE.md).

Si un test de aquí falla, alguien ha roto una norma: no se arregla el test, se arregla el código.
Estos tests nunca leen el .env: solo miran los ficheros que están en git.
"""

import json
import re
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.modelos import Contacto
from seed.cargar import cargar

RAIZ = Path(__file__).parent.parent


def ficheros_en_git() -> list[Path]:
    """Los ficheros que se suben al repositorio (el .env no está, porque está en .gitignore)."""
    salida = subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True, check=True)
    return [RAIZ / f for f in salida.stdout.splitlines()]


def textos_python(carpeta: str) -> dict[Path, str]:
    """Contenido de cada fichero .py de una carpeta del proyecto."""
    return {f: f.read_text(encoding="utf-8") for f in (RAIZ / carpeta).rglob("*.py")}


# --- Claves y .env (regla 11) ---

def test_env_esta_en_gitignore():
    lineas = (RAIZ / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".env" in [linea.strip() for linea in lineas]


def test_env_no_se_ha_subido_a_git():
    assert RAIZ / ".env" not in ficheros_en_git()


def test_env_example_no_tiene_valores():
    for linea in (RAIZ / ".env.example").read_text(encoding="utf-8").splitlines():
        if linea.strip() and not linea.startswith("#"):
            nombre, _, valor = linea.partition("=")
            assert valor.strip() == "", f"{nombre} tiene valor en .env.example: debe ir vacío"


def test_ninguna_clave_de_google_en_los_ficheros_subidos():
    # Las claves de la API de Google empiezan por "AIza" y tienen 39 caracteres
    clave = re.compile(r"AIza[0-9A-Za-z_\-]{35}")
    for fichero in ficheros_en_git():
        try:
            texto = fichero.read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError):
            continue  # imágenes u otros binarios, o un fichero borrado sin commit
        assert not clave.search(texto), f"Posible clave de Google en {fichero.relative_to(RAIZ)}"


def test_gemini_solo_se_llama_desde_ia_py():
    for fichero, texto in textos_python("app").items():
        if fichero.name == "ia.py":
            continue
        assert "google.genai" not in texto and "from google import" not in texto, (
            f"{fichero.relative_to(RAIZ)} usa el SDK de Gemini: solo puede hacerlo app/servicios/ia.py"
        )


# --- Reloj inyectado (regla 12) ---

def test_nadie_pide_la_hora_sin_pasar_por_ahora():
    prohibido = re.compile(r"datetime\.(now|utcnow|today)\(|date\.today\(")
    for carpeta in ("app", "seed"):
        for fichero, texto in textos_python(carpeta).items():
            if fichero.name == "reloj.py":
                continue  # el único sitio donde se pide la hora de verdad
            assert not prohibido.search(texto), (
                f"{fichero.relative_to(RAIZ)} pide la hora directamente: usa app.reloj.ahora()"
            )


# --- Datos siempre inventados (regla 9) ---

def test_los_datos_de_prueba_usan_emails_inventados(bd):
    with bd() as sesion:
        cargar(sesion)
        emails = [c.email for c in sesion.query(Contacto)]
    demo = json.loads((RAIZ / "qa" / "data" / "contactos_demo.json").read_text(encoding="utf-8"))
    emails += [c["email"] for c in demo]
    assert emails and all(e.endswith("@example.com") for e in emails), emails


# --- La web pública (seguridad básica) ---

cliente = TestClient(app)
ATAQUE = "<script>alert('xss')</script>"


def test_lo_que_escribe_el_cliente_nunca_se_ejecuta_como_html(bd):
    # Jinja2 escapa el texto: "<script>" se muestra como texto, no se ejecuta (XSS)
    cliente.post("/contactos", data={"nombre": ATAQUE, "email": "xss@example.com",
                                     "mensaje_original": f"Hola {ATAQUE}", "canal_origen": "web"})
    for pagina in ("/", "/contactos/1"):
        html = cliente.get(pagina).text
        assert ATAQUE not in html, f"{pagina} pinta HTML del cliente sin escapar"
        assert "&lt;script&gt;" in html


def test_la_documentacion_automatica_no_se_publica():
    # FastAPI publica /docs por defecto: en la URL pública enseñaría todas las rutas
    for ruta in ("/docs", "/redoc", "/openapi.json"):
        assert cliente.get(ruta).status_code == 404, ruta


def test_todas_las_respuestas_llevan_cabeceras_de_seguridad():
    for ruta in ("/", "/contactos/nuevo", "/health"):
        cabeceras = cliente.get(ruta).headers
        assert cabeceras["X-Content-Type-Options"] == "nosniff"  # el navegador no "adivina" tipos
        assert cabeceras["X-Frame-Options"] == "DENY"  # nadie puede meter la web en un iframe
        assert cabeceras["Referrer-Policy"] == "same-origin"  # no se filtran URLs a otras webs
