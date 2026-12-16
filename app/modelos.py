"""Las tablas de la base de datos. Cada clase es una tabla y cada atributo, una columna.

`Mapped[str]` significa columna obligatoria; `Mapped[str | None]`, que puede estar vacía.
"""

from datetime import datetime

from sqlalchemy import JSON, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.bd import Base
from app.reloj import ahora


class Comercial(Base):
    __tablename__ = "comerciales"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str]
    activo: Mapped[bool] = mapped_column(default=True)


class Contacto(Base):
    __tablename__ = "contactos"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Datos del formulario
    nombre: Mapped[str]
    email: Mapped[str]
    mensaje_original: Mapped[str] = mapped_column(Text)
    canal_origen: Mapped[str] = mapped_column(default="web")
    # Datos que extraerá la IA (vacíos si no se saben)
    tipo_cliente: Mapped[str | None]
    plazo: Mapped[str | None]
    factura_mensual: Mapped[float | None]
    pide_visita: Mapped[bool] = mapped_column(default=False)
    otro_presupuesto: Mapped[bool] = mapped_column(default=False)
    clasificado_por: Mapped[str] = mapped_column(default="manual")
    # Seguimiento
    estado: Mapped[str] = mapped_column(default="nuevo")
    comercial_id: Mapped[int | None] = mapped_column(ForeignKey("comerciales.id"))
    creado_en: Mapped[datetime] = mapped_column(default=ahora)
    primera_respuesta_en: Mapped[datetime | None]
    # Prioridad (la calculan las reglas, no la IA)
    puntuacion: Mapped[int] = mapped_column(default=0)
    temperatura: Mapped[str] = mapped_column(default="frio")
    motivos: Mapped[list] = mapped_column(JSON, default=list)

    # Atajos para llegar a los datos relacionados: contacto.comercial.nombre
    comercial: Mapped[Comercial | None] = relationship()
    interacciones: Mapped[list["Interaccion"]] = relationship(order_by="Interaccion.creado_en")


class Interaccion(Base):
    __tablename__ = "interacciones"

    id: Mapped[int] = mapped_column(primary_key=True)
    contacto_id: Mapped[int] = mapped_column(ForeignKey("contactos.id"))
    tipo: Mapped[str]
    texto: Mapped[str] = mapped_column(Text)
    autor: Mapped[str]
    creado_en: Mapped[datetime] = mapped_column(default=ahora)


class EjecucionIA(Base):
    __tablename__ = "ejecuciones_ia"

    id: Mapped[int] = mapped_column(primary_key=True)
    contacto_id: Mapped[int] = mapped_column(ForeignKey("contactos.id"))
    agente: Mapped[str]
    entrada: Mapped[str] = mapped_column(Text)
    salida: Mapped[str | None] = mapped_column(Text)
    ok: Mapped[bool]
    error: Mapped[str | None] = mapped_column(Text)
    duracion_ms: Mapped[int | None]
    creado_en: Mapped[datetime] = mapped_column(default=ahora)


class Plantilla(Base):
    __tablename__ = "plantillas"

    id: Mapped[int] = mapped_column(primary_key=True)
    tipo_cliente: Mapped[str | None]
    texto: Mapped[str] = mapped_column(Text)
