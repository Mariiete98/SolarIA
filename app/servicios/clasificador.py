"""Agente Clasificador: lee el mensaje del cliente y saca sus datos en un JSON fijo.

Tipo de cliente, plazo, factura, si pide visita y si tiene otro presupuesto. Lo que el mensaje
no dice queda en null. Con esos datos, las reglas de puntuacion.py deciden la prioridad.
"""

from typing import Literal

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.modelos import Contacto
from app.servicios import ia


class Clasificacion(BaseModel):
    """Lo que debe devolver el Clasificador. Solo valores acordados; lo que no se sabe, None."""
    tipo_cliente: Literal["unifamiliar", "piso", "nave"] | None
    plazo: Literal["este_mes", "tres_meses", "solo_mirando"] | None
    factura_mensual: float | None
    pide_visita: bool | None
    otro_presupuesto: bool | None


ROL_CLASIFICADOR = """Eres el clasificador de contactos de SolarIA, una empresa de placas solares.
Lee el mensaje de un cliente y devuelve SOLO un JSON con estos campos:
- tipo_cliente: "unifamiliar", "piso" o "nave".
- plazo: "este_mes", "tres_meses" o "solo_mirando".
- factura_mensual: euros al mes de su factura de luz (número).
- pide_visita: true si pide que vayamos a verlo.
- otro_presupuesto: true si dice que tiene presupuesto de otra empresa.
Si el mensaje no dice un dato, pon null. No supongas nada."""


def clasificar(sesion: Session, contacto: Contacto) -> bool:
    """Rellena tipo_cliente, plazo, factura, visita y competencia con lo que extrae la IA.

    Devuelve True si salió bien. Si falla, el contacto se queda como estaba.
    """
    resultado = ia._ejecutar(sesion, contacto, "clasificador", ROL_CLASIFICADOR,
                          contacto.mensaje_original, Clasificacion)
    if resultado is None:
        return False
    contacto.tipo_cliente = resultado.tipo_cliente
    contacto.plazo = resultado.plazo
    contacto.factura_mensual = resultado.factura_mensual
    # En la tabla son sí/no: "no lo dice" (None) cuenta como no
    contacto.pide_visita = bool(resultado.pide_visita)
    contacto.otro_presupuesto = bool(resultado.otro_presupuesto)
    contacto.clasificado_por = "ia"
    return True
