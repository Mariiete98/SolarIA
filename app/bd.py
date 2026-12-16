"""Conexión con la base de datos."""

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# Si no hay DATABASE_URL usamos SQLite: una base de datos en un fichero local
DATABASE_URL = os.getenv("DATABASE_URL") or "sqlite:///solaria.db"


class Base(DeclarativeBase):
    """Clase de la que heredan todas las tablas."""


# El "motor" es quien habla con la base de datos (parecido a Connection en Java)
motor = create_engine(DATABASE_URL)

# Cada vez que llamamos a Sesion() abrimos una conversación con la base de datos
Sesion = sessionmaker(bind=motor)


def obtener_sesion():
    """Da una sesión a cada petición web y la cierra al terminar.

    FastAPI la llama sola en las rutas que piden `Depends(obtener_sesion)`.
    `yield` entrega la sesión; al acabar la petición, el `with` la cierra.
    """
    with Sesion() as sesion:
        yield sesion
