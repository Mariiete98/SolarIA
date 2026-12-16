"""Lógica de los contactos: validar, guardar, cola, aviso de sin responder y respuesta.

Aquí no hay nada de web (eso está en app/rutas/). Las funciones que dependen de la hora
la reciben como parámetro (`momento`), así los tests pueden fijarla.
"""

import re
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.modelos import Contacto, Interaccion, Plantilla
from app.servicios.puntuacion import puntuar

# Horas que puede esperar un contacto sin respuesta antes de que salga el aviso
HORAS_AVISO_SIN_RESPUESTA = 24

CANALES = ("web", "feria", "anuncio")

# Solo emails inventados: así nadie mete datos reales por error en la demo
EMAIL_INVENTADO = re.compile(r"^[^@\s]+@example\.com$")

# Acuse automático: se apunta en el historial al guardar el contacto (no se envía de verdad)
TEXTO_ACUSE = "Hola, hemos recibido tu solicitud. Un comercial de SolarIA te contactará pronto."
AUTOR_SISTEMA = "SolarIA (envío simulado)"


def validar(nombre: str, email: str, mensaje_original: str, canal_origen: str) -> list[str]:
    """Devuelve la lista de errores del formulario (vacía si todo está bien)."""
    errores = []
    if not nombre:
        errores.append("El nombre es obligatorio.")
    if not EMAIL_INVENTADO.match(email):
        errores.append("El email debe ser inventado y terminar en @example.com.")
    if not mensaje_original:
        errores.append("El mensaje es obligatorio.")
    if canal_origen not in CANALES:
        errores.append("El canal debe ser web, feria o anuncio.")
    return errores


def crear_contacto(sesion: Session, nombre: str, email: str, mensaje_original: str,
                   canal_origen: str) -> Contacto:
    """Guarda el contacto ya validado, lo puntúa y apunta su mensaje y el acuse."""
    contacto = Contacto(nombre=nombre, email=email, mensaje_original=mensaje_original,
                        canal_origen=canal_origen)
    puntuar(contacto)
    contacto.interacciones += [
        Interaccion(tipo="entrada", texto=mensaje_original, autor=nombre),
        Interaccion(tipo="acuse", texto=TEXTO_ACUSE, autor=AUTOR_SISTEMA),
    ]
    sesion.add(contacto)
    sesion.commit()
    return contacto


def sin_responder(contacto: Contacto, momento: datetime) -> bool:
    """True si el contacto sigue sin respuesta y lleva más horas de las permitidas.

    Se calcula al vuelo cada vez (no se guarda), así el aviso nunca se duplica.
    """
    limite = timedelta(hours=HORAS_AVISO_SIN_RESPUESTA)
    return contacto.estado == "nuevo" and momento - contacto.creado_en > limite


def cola(sesion: Session, momento: datetime) -> list[dict]:
    """Contactos sin responder, de mayor a menor puntuación (a igualdad, el más antiguo antes).

    Devuelve diccionarios con los campos acordados con frontend, más `sin_responder`.
    """
    contactos = (
        sesion.query(Contacto)
        .filter_by(estado="nuevo")
        .order_by(Contacto.puntuacion.desc(), Contacto.creado_en)
    )
    return [
        {
            "id": c.id,
            "nombre": c.nombre,
            "tipo_cliente": c.tipo_cliente,
            "puntuacion": c.puntuacion,
            "temperatura": c.temperatura,
            "motivos": c.motivos,
            "comercial": c.comercial.nombre if c.comercial else None,
            "sin_responder": sin_responder(c, momento),
        }
        for c in contactos
    ]


def borrador(sesion: Session, contacto: Contacto) -> str:
    """Texto propuesto para la primera respuesta: la plantilla de su tipo de cliente.

    shortcut: es la plantilla fija; cuando exista el Redactor (IA), usar su borrador si lo hay.
    """
    plantilla = (
        sesion.query(Plantilla).filter_by(tipo_cliente=contacto.tipo_cliente).first()
        or sesion.query(Plantilla).filter_by(tipo_cliente=None).first()  # la genérica
    )
    return plantilla.texto if plantilla else TEXTO_ACUSE


def confirmar_respuesta(sesion: Session, contacto: Contacto, texto: str, momento: datetime) -> bool:
    """Una persona confirma el envío (simulado) de la primera respuesta.

    Devuelve False si ya estaba respondido: así pulsar dos veces no duplica nada.
    """
    if contacto.estado != "nuevo":
        return False
    contacto.estado = "respondido"
    contacto.primera_respuesta_en = momento
    autor = contacto.comercial.nombre if contacto.comercial else "Equipo SolarIA"
    contacto.interacciones.append(
        Interaccion(tipo="respuesta_enviada", texto=texto, autor=autor, creado_en=momento)
    )
    sesion.commit()
    return True
