"""Preparación común a todos los tests (pytest lee este fichero solo)."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.bd import Base, obtener_sesion
from app.main import app


@pytest.fixture(autouse=True)
def bd(tmp_path):
    """Cada test usa una base de datos temporal y vacía: nunca toca solaria.db.

    autouse=True hace que se aplique a todos los tests sin pedirlo.
    Devuelve una "fábrica" de sesiones: `with bd() as sesion: ...`
    """
    motor = create_engine(f"sqlite:///{tmp_path / 'prueba.db'}")
    Base.metadata.create_all(motor)
    Sesiones = sessionmaker(bind=motor)

    def sesion_de_prueba():
        with Sesiones() as sesion:
            yield sesion

    # Las rutas piden obtener_sesion; aquí le decimos a FastAPI que use la de prueba
    app.dependency_overrides[obtener_sesion] = sesion_de_prueba
    yield Sesiones
    app.dependency_overrides.clear()
    motor.dispose()


@pytest.fixture(autouse=True)
def sin_gemini(monkeypatch):
    """Ningún test llama a Gemini de verdad (regla 13), aunque haya clave en el .env.

    Por defecto, "Gemini" falla. El test que quiera respuestas las pone él con monkeypatch.
    """
    from app.servicios import ia

    def desactivado(rol, texto, esquema):
        raise RuntimeError("Gemini desactivado en tests")

    monkeypatch.setattr(ia, "_llamar_gemini", desactivado)
