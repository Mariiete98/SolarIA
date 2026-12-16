"""Punto de entrada de la aplicación web."""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.templating import Jinja2Templates

# La aplicación: aquí se registran todas las direcciones (rutas) de la web
app = FastAPI(title="Calienta")

# Carpeta donde están las páginas HTML
plantillas = Jinja2Templates(directory=Path(__file__).parent / "plantillas")


@app.get("/")
def inicio(request: Request):
    """Página de inicio."""
    return plantillas.TemplateResponse(request, "inicio.html")


@app.get("/health")
def salud():
    """Sirve para comprobar que el servidor está vivo."""
    return {"estado": "ok"}
