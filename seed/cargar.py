"""Crea las tablas y mete datos de prueba. Se ejecuta con: python -m seed.cargar

Todo es inventado. Si ya hay datos, no hace nada (así no se duplican).
"""

from datetime import timedelta

from app.bd import Base, Sesion, motor
from app.modelos import Comercial, Contacto, Interaccion, Plantilla
from app.reloj import ahora
from app.servicios.contactos import AUTOR_SISTEMA, TEXTO_ACUSE
from app.servicios.puntuacion import puntuar

COMERCIALES = [
    "Lucía Vera", "Iván Soto", "Nora Gil", "Hugo Marín",
    "Elena Paz", "Bruno Rey", "Clara Sanz", "Adrián Lobo",
]


def cargar(sesion) -> bool:
    """Mete los datos de prueba. Devuelve False si ya estaban."""
    if sesion.query(Comercial).first():
        return False

    comerciales = [Comercial(nombre=nombre) for nombre in COMERCIALES]
    sesion.add_all(comerciales)

    contactos = [
        Contacto(
            nombre="Marta Ruiz", email="marta.ruiz@example.com",
            mensaje_original="Otra empresa me ha pasado presupuesto, quiero decidir este mes",
            tipo_cliente="unifamiliar", plazo="este_mes", factura_mensual=180,
            otro_presupuesto=True, comercial=comerciales[0],
            puntuacion=70, temperatura="caliente",
            motivos=["plazo este mes +35", "unifamiliar +15", "competencia +10", "factura 180 € +10"],
        ),
        Contacto(
            nombre="Talleres Ebro (ficticio)", email="talleres.ebro@example.com",
            mensaje_original="Queremos saber cuánto ahorraríamos en la nave, ¿pueden visitarnos?",
            tipo_cliente="nave", plazo="tres_meses", pide_visita=True, comercial=comerciales[1],
            puntuacion=55, temperatura="templado",
            motivos=["plazo 3 meses +20", "nave +20", "pide visita +15"],
        ),
        Contacto(
            nombre="Jorge Pardo", email="jorge.pardo@example.com",
            mensaje_original="Solo estoy mirando precios",
            tipo_cliente="piso", plazo="solo_mirando",
            puntuacion=5, temperatura="frio", motivos=["piso +5"],
        ),
        # Llegó hace 3 días y nadie le ha respondido: sirve para ver el aviso de sin responder
        Contacto(
            nombre="Rosa Vidal", email="rosa.vidal@example.com",
            mensaje_original="Tengo una casa en el pueblo y me gustaría instalar placas en unos meses",
            tipo_cliente="unifamiliar", plazo="tres_meses", creado_en=ahora() - timedelta(days=3),
            puntuacion=35, temperatura="frio", motivos=["plazo 3 meses +20", "unifamiliar +15"],
        ),
    ]
    # Más contactos para que la demo se parezca a un día normal: los tres canales, con y sin
    # comercial, y distintas horas de llegada. Su puntuación la calculan las reglas (puntuar).
    # Son distintos de qa/data/contactos_demo.json, que Mario usa para probar a mano el formulario.
    respondido = Contacto(
        nombre="Sergio Blanco", email="sergio.blanco@example.com", canal_origen="web",
        mensaje_original="Tengo un chalet y quiero placas en los próximos meses, pago unos 120 € al mes",
        tipo_cliente="unifamiliar", plazo="tres_meses", factura_mensual=120,
        comercial=comerciales[4], creado_en=ahora() - timedelta(days=2),
    )
    nuevos = [
        Contacto(
            nombre="Lucía Campos", email="lucia.campos@example.com", canal_origen="feria",
            mensaje_original="Os vi en la feria. Quiero placas en casa este mes, pago 220 € de luz. ¿Podéis venir a verla?",
            tipo_cliente="unifamiliar", plazo="este_mes", factura_mensual=220, pide_visita=True,
            comercial=comerciales[2], creado_en=ahora() - timedelta(hours=2),
        ),
        # Llegó ayer y sigue sin asignar: otro caso para el aviso de sin responder
        Contacto(
            nombre="Granja Los Olmos (ficticia)", email="granja.olmos@example.com",
            canal_origen="anuncio",
            mensaje_original="Vimos el anuncio. Queremos placas en la nave de la granja en unos meses; ya tenemos otro presupuesto",
            tipo_cliente="nave", plazo="tres_meses", otro_presupuesto=True,
            creado_en=ahora() - timedelta(hours=30),
        ),
        Contacto(
            nombre="Andrés Molina", email="andres.molina@example.com", canal_origen="web",
            mensaje_original="Vivo en un piso con terraza propia y me gustaría instalar algo este mes",
            tipo_cliente="piso", plazo="este_mes", comercial=comerciales[3],
            creado_en=ahora() - timedelta(hours=5),
        ),
        Contacto(
            nombre="Pilar Ortega", email="pilar.ortega@example.com", canal_origen="anuncio",
            mensaje_original="Solo quiero saber más o menos cómo funciona, de momento estoy mirando",
            tipo_cliente="piso", plazo="solo_mirando", creado_en=ahora() - timedelta(hours=8),
        ),
        respondido,
    ]
    for contacto in nuevos:
        puntuar(contacto)
    contactos += nuevos
    # Como en la app: cada historial empieza con el mensaje que envió y el acuse simulado
    for contacto in contactos:
        llegada = contacto.creado_en or ahora()
        contacto.interacciones += [
            Interaccion(tipo="entrada", texto=contacto.mensaje_original, autor=contacto.nombre,
                        creado_en=llegada),
            # Un segundo después: el historial se ordena por fecha y así el orden es seguro
            Interaccion(tipo="acuse", texto=TEXTO_ACUSE, autor=AUTOR_SISTEMA,
                        creado_en=llegada + timedelta(seconds=1)),
        ]
    saludo = "Hola, hemos recibido tu solicitud. Un comercial de SolarIA te contactará pronto."
    # Sergio ya está respondido: como si su comercial hubiera confirmado la respuesta 3 horas después
    respondido.estado = "respondido"
    respondido.primera_respuesta_en = respondido.creado_en + timedelta(hours=3)
    respondido.interacciones.append(
        Interaccion(tipo="respuesta_enviada", texto=saludo, autor=respondido.comercial.nombre,
                    creado_en=respondido.primera_respuesta_en)
    )
    sesion.add_all(contactos)

    sesion.add_all(
        Plantilla(tipo_cliente=tipo, texto=saludo) for tipo in ["unifamiliar", "piso", "nave", None]
    )
    sesion.commit()
    return True


if __name__ == "__main__":
    Base.metadata.create_all(motor)  # crea las tablas que falten
    with Sesion() as sesion:
        print("Datos cargados" if cargar(sesion) else "Ya había datos: no se ha cambiado nada")
