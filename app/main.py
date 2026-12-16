"""Punto de entrada de la aplicación web."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.bd import Base, motor
from app.rutas import contactos


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    """Al arrancar el servidor crea las tablas que falten (las existentes no se tocan)."""
    Base.metadata.create_all(motor)
    yield


# La aplicación: aquí se registran todas las direcciones (rutas) de la web
app = FastAPI(title="SolarIA", lifespan=ciclo_de_vida)
app.include_router(contactos.router)


@app.get("/health")
def salud():
    """Sirve para comprobar que el servidor está vivo."""
    return {"estado": "ok"}
