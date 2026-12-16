"""Punto de entrada de la aplicación web."""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.templating import Jinja2Templates

from app.datos_falsos import CONTACTOS_FALSOS

# La aplicación: aquí se registran todas las direcciones (rutas) de la web
app = FastAPI(title="SolarIA")

# Carpeta donde están las páginas HTML
plantillas = Jinja2Templates(directory=Path(__file__).parent / "plantillas")


@app.get("/")
def inicio(request: Request):
    """Página de inicio: la cola de a quién llamar, de mayor a menor puntuación."""
    # sorted() devuelve una lista nueva ordenada; reverse=True = de mayor a menor.
    # No tocamos la lista original de datos_falsos.
    cola = sorted(CONTACTOS_FALSOS, key=lambda c: c["puntuacion"], reverse=True)
    return plantillas.TemplateResponse(request, "inicio.html", {"cola": cola})


@app.get("/contactos/nuevo")
def nuevo_contacto(request: Request):
    """Formulario para dar de alta un contacto (de momento solo se muestra)."""
    return plantillas.TemplateResponse(request, "nuevo_contacto.html")


@app.get("/health")
def salud():
    """Sirve para comprobar que el servidor está vivo."""
    return {"estado": "ok"}
