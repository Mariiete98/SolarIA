"""Pesos de la puntuación de contactos.

Cambia aquí los números para ajustar quién sale primero en la cola de llamadas.
La puntuación es la suma de los pesos que cumple el contacto (máximo actual: 90).
"""

# Cuándo quiere instalar: cuanto antes, más cerca está de comprar
PESOS_PLAZO = {
    "este_mes": 35,
    "tres_meses": 20,
    "solo_mirando": 0,
}

# Tipo de cliente: una nave consume más y suele ser una venta mayor
PESOS_TIPO_CLIENTE = {
    "nave": 20,
    "unifamiliar": 15,
    "piso": 5,  # en un piso suele depender de la comunidad de vecinos
}

# Pide que vayamos a verle: interés claro
PESO_PIDE_VISITA = 15

# Ya tiene un presupuesto de otra empresa: está comparando y decidirá pronto
PESO_OTRO_PRESUPUESTO = 10

# Factura de luz alta: más ahorro posible, más motivos para comprar
PESO_FACTURA_ALTA = 10
FACTURA_ALTA_DESDE = 150  # euros al mes; 150 justos ya cuenta como alta

# Temperatura según la puntuación
CALIENTE_DESDE = 70  # 70 o más: caliente
TEMPLADO_DESDE = 40  # de 40 a 69: templado; menos de 40: frío
