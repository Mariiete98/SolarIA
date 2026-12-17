"""Agente Redactor: prepara el borrador de la primera respuesta al cliente.

Solo con los datos del contacto y la plantilla. Si trae euros o fechas que no están en los
datos, se rechaza (regla 2) y se usa la plantilla fija.
"""

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.modelos import Contacto, Interaccion
from app.servicios import ia


class Borrador(BaseModel):
    """Lo que debe devolver el Redactor: solo el texto del borrador."""
    texto: str


ROL_REDACTOR = """Eres el redactor de SolarIA, una empresa de placas solares.
Escribe la primera respuesta a un cliente, en español, cercana y breve (máximo 6 líneas).
Usa SOLO los datos del cliente y la plantilla que te damos. No inventes precios, cifras,
fechas ni promesas. Devuelve SOLO un JSON con el campo "texto"."""


def _entrada_redactor(contacto: Contacto, plantilla: str) -> str:
    """Los únicos datos que ve el Redactor: los del contacto y la plantilla."""
    return (
        f"Nombre: {contacto.nombre}\n"
        f"Tipo de cliente: {contacto.tipo_cliente or 'no lo sabemos'}\n"
        f"Plazo: {contacto.plazo or 'no lo sabemos'}\n"
        f"Pide visita: {'sí' if contacto.pide_visita else 'no'}\n"
        f"Mensaje del cliente: {contacto.mensaje_original}\n\n"
        f"Plantilla de la empresa:\n{plantilla}"
    )


def redactar(sesion: Session, contacto: Contacto, plantilla: str) -> bool:
    """Pide un borrador a la IA y, si es válido, lo guarda como interacción `borrador_ia`.

    Devuelve True si salió bien. Si falla o se rechaza, no se guarda nada y se usa la plantilla.
    """
    def comprobar(resultado: Borrador) -> str | None:
        if ia.inventa_datos(resultado.texto, contacto):
            return "Borrador rechazado: euros o fechas que no están en los datos"
        return None

    resultado = ia._ejecutar(sesion, contacto, "redactor", ROL_REDACTOR,
                          _entrada_redactor(contacto, plantilla), Borrador, comprobar)
    if resultado is None:
        return False
    contacto.interacciones.append(
        Interaccion(tipo="borrador_ia", texto=resultado.texto, autor="IA (redactor)")
    )
    return True
