"""Calcula la puntuación, la temperatura y los motivos de un contacto.

Son reglas fijas y explicables (la IA no decide prioridades). Los pesos están en
pesos_puntuacion.py. Cada regla que suma puntos deja un motivo legible en la cola.
"""

from app.modelos import Contacto
from app.servicios import pesos_puntuacion as pesos

# Cómo se escribe cada plazo en los motivos
TEXTO_PLAZO = {"este_mes": "plazo este mes", "tres_meses": "plazo 3 meses", "solo_mirando": "solo mirando"}


def temperatura_de(puntos: int) -> str:
    """Traduce la puntuación a caliente, templado o frio."""
    if puntos >= pesos.CALIENTE_DESDE:
        return "caliente"
    if puntos >= pesos.TEMPLADO_DESDE:
        return "templado"
    return "frio"


def puntuar(contacto: Contacto) -> Contacto:
    """Rellena puntuacion, temperatura y motivos del contacto (no lo guarda en la base de datos)."""
    # Lista de (texto, puntos) de cada regla que cumple el contacto
    reglas = []
    if contacto.plazo in pesos.PESOS_PLAZO:
        reglas.append((TEXTO_PLAZO[contacto.plazo], pesos.PESOS_PLAZO[contacto.plazo]))
    if contacto.tipo_cliente in pesos.PESOS_TIPO_CLIENTE:
        reglas.append((contacto.tipo_cliente, pesos.PESOS_TIPO_CLIENTE[contacto.tipo_cliente]))
    if contacto.pide_visita:
        reglas.append(("pide visita", pesos.PESO_PIDE_VISITA))
    if contacto.otro_presupuesto:
        reglas.append(("competencia", pesos.PESO_OTRO_PRESUPUESTO))
    if contacto.factura_mensual is not None and contacto.factura_mensual >= pesos.FACTURA_ALTA_DESDE:
        # :g quita los decimales vacíos: 180.0 se escribe "180"
        reglas.append((f"factura {contacto.factura_mensual:g} €", pesos.PESO_FACTURA_ALTA))

    # Las reglas que suman 0 (por ejemplo, "solo mirando") no se muestran como motivo
    contacto.motivos = [f"{texto} +{puntos}" for texto, puntos in reglas if puntos > 0]
    contacto.puntuacion = sum(puntos for _, puntos in reglas)
    contacto.temperatura = temperatura_de(contacto.puntuacion)
    return contacto
