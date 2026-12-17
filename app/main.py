"""Punto de entrada de la aplicación web."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.bd import Base, motor
from app.rutas import contactos


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    """Al arrancar el servidor crea las tablas que falten (las existentes no se tocan)."""
    Base.metadata.create_all(motor)
    yield


# La aplicación: aquí se registran todas las direcciones (rutas) de la web
# openapi_url=None quita /docs, /redoc y /openapi.json: en la URL pública no queremos enseñar las rutas
app = FastAPI(title="SolarIA", lifespan=ciclo_de_vida, openapi_url=None)
app.include_router(contactos.router)


@app.middleware("http")
async def cabeceras_de_seguridad(request: Request, call_next):
    """Añade a todas las respuestas cabeceras que protegen al navegador del usuario."""
    respuesta = await call_next(request)
    respuesta.headers["X-Content-Type-Options"] = "nosniff"  # no "adivinar" el tipo de fichero
    respuesta.headers["X-Frame-Options"] = "DENY"  # nadie puede meter la web dentro de un iframe
    respuesta.headers["Referrer-Policy"] = "same-origin"  # no enviar nuestras URLs a otras webs
    return respuesta


@app.exception_handler(StarletteHTTPException)
async def pagina_de_error(request: Request, exc: StarletteHTTPException):
    """Un 404 se explica con una página de la app (issue #19); el resto de errores, como siempre."""
    if exc.status_code != 404:
        return await http_exception_handler(request, exc)
    # "Not Found" es el texto de FastAPI cuando la dirección no existe; si no, el motivo de la ruta
    motivo = "Página no encontrada" if exc.detail == "Not Found" else exc.detail
    return contactos.plantillas.TemplateResponse(
        request, "error.html", {"motivo": motivo}, status_code=404
    )


@app.get("/health")
def salud():
    """Sirve para comprobar que el servidor está vivo."""
    return {"estado": "ok"}
