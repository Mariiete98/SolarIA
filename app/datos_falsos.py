"""Datos inventados para la cola de llamadas.

FICHERO TEMPORAL: sustituye a la base de datos mientras no exista.
Todo es inventado (emails @example.com, sin teléfonos reales).
Cuando haya base de datos, la cola se leerá de ahí y este fichero se borrará.
"""

# Cada contacto es un diccionario con los campos que pide la cola:
#   id, nombre, tipo_cliente, puntuacion, temperatura, motivos, comercial
# "comercial" es None cuando nadie lo tiene asignado todavía.
# Ojo: la lista NO está ordenada a propósito; ordenar es trabajo de la ruta "/".
CONTACTOS_FALSOS = [
    {
        "id": 1,
        "nombre": "Lucía Ferrer",
        "tipo_cliente": "particular",
        "puntuacion": 62,
        "temperatura": "templada",
        "motivos": ["Pide presupuesto para su casa", "Plazo de compra: 3 meses"],
        "comercial": "Marta Ruiz",
    },
    {
        "id": 2,
        "nombre": "Talleres Gómez S.L.",
        "tipo_cliente": "empresa",
        "puntuacion": 91,
        "temperatura": "caliente",
        "motivos": [
            "Quiere instalar en una nave industrial",
            "Plazo de compra: este mes",
            "Ha contactado dos veces",
        ],
        "comercial": "Pablo Soto",
    },
    {
        "id": 3,
        "nombre": "Raúl Medina",
        "tipo_cliente": "particular",
        "puntuacion": 28,
        "temperatura": "fría",
        "motivos": ["Solo pide información general"],
        "comercial": None,
    },
    {
        "id": 4,
        "nombre": "Comunidad Los Olivos",
        "tipo_cliente": "comunidad de vecinos",
        "puntuacion": 74,
        "temperatura": "caliente",
        "motivos": ["Votación en junta próxima", "Pregunta por subvenciones"],
        "comercial": None,
    },
    {
        "id": 5,
        "nombre": "Elena Navarro",
        "tipo_cliente": "particular",
        "puntuacion": 45,
        "temperatura": "templada",
        "motivos": ["Vino desde la feria", "No indica plazo"],
        "comercial": "Marta Ruiz",
    },
    {
        "id": 6,
        "nombre": "Hotel Mirador",
        "tipo_cliente": "empresa",
        "puntuacion": 55,
        "temperatura": "templada",
        "motivos": ["Interesado en ahorrar en la factura de luz"],
        "comercial": None,
    },
]
