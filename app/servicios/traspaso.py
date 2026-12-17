"""Agente Traspaso: resume el historial de un contacto para el comercial que lo recibe.

De 1 a 5 líneas. Si trae euros o fechas que no están en el historial, se rechaza (regla 2).
"""

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.modelos import Contacto, Interaccion
from app.servicios import ia


class Resumen(BaseModel):
    """Lo que debe devolver Traspaso: de 1 a 5 líneas."""
    lineas: list[str] = Field(min_length=1, max_length=5)


ROL_TRASPASO = """Eres el agente de traspaso de SolarIA, una empresa de placas solares.
Un contacto pasa a otro comercial. Resume su historial en un máximo de 5 líneas cortas para que
el nuevo comercial sepa qué quiere el cliente, qué se le ha dicho y qué falta por hacer.
Usa SOLO lo que aparece en los datos y el historial. No inventes precios, cifras, fechas ni promesas.
Devuelve SOLO un JSON con el campo "lineas" (lista de textos)."""


def historial_en_texto(interacciones: list[Interaccion]) -> str:
    """El historial en texto, una entrada por línea (lo que lee Traspaso)."""
    return "\n".join(f"- {i.tipo} ({i.autor}): {i.texto}" for i in interacciones)


def resumir_traspaso(sesion: Session, contacto: Contacto,
                     interacciones: list[Interaccion] | None = None) -> str | None:
    """Pide a la IA un resumen del historial para el nuevo comercial. None si falla o se rechaza.

    `interacciones`: qué parte del historial resumir (por defecto, todo).
    """
    historial = historial_en_texto(contacto.interacciones if interacciones is None else interacciones)

    def comprobar(resultado: Resumen) -> str | None:
        if ia.inventa_datos(" ".join(resultado.lineas), contacto, historial):
            return "Resumen rechazado: euros o fechas que no están en los datos"
        return None

    entrada = (f"Nombre: {contacto.nombre}\n"
               f"Tipo de cliente: {contacto.tipo_cliente or 'no lo sabemos'}\n"
               f"Plazo: {contacto.plazo or 'no lo sabemos'}\n\n"
               f"Historial:\n{historial}")
    resultado = ia._ejecutar(sesion, contacto, "traspaso", ROL_TRASPASO, entrada, Resumen, comprobar)
    return "\n".join(resultado.lineas) if resultado else None
