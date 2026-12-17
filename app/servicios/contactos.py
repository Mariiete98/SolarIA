"""Lógica de los contactos: validar, guardar, cola, aviso de sin responder y respuesta.

Aquí no hay nada de web (eso está en app/rutas/). Las funciones que dependen de la hora
la reciben como parámetro (`momento`), así los tests pueden fijarla.
"""

import re
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.modelos import Comercial, Contacto, Interaccion, Plantilla
from app.servicios import clasificador, ia, redactor, traspaso
from app.servicios.puntuacion import puntuar

# Horas que puede esperar un contacto sin respuesta antes de que salga el aviso
HORAS_AVISO_SIN_RESPUESTA = 24

CANALES = ("web", "feria", "anuncio")

# Tamaño máximo de cada campo: evita mandar textos enormes a Gemini (cuesta dinero) y a la BD
MAX_NOMBRE = 100
MAX_EMAIL = 120
MAX_MENSAJE = 2000

# Solo emails inventados: así nadie mete datos reales por error en la demo
EMAIL_INVENTADO = re.compile(r"^[^@\s]+@example\.com$")

# Acuse automático: se apunta en el historial al guardar el contacto (no se envía de verdad)
TEXTO_ACUSE = "Hola, hemos recibido tu solicitud. Un comercial de SolarIA te contactará pronto."
AUTOR_SISTEMA = "SolarIA (envío simulado)"
# Quién reasigna: la app no tiene usuarios, así que firma el equipo
AUTOR_EQUIPO = "Equipo SolarIA"
# Cuántas entradas del historial lleva el resumen de repuesto (si la IA falla)
LINEAS_RESUMEN = 5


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
    if len(nombre) > MAX_NOMBRE:
        errores.append(f"El nombre no puede pasar de {MAX_NOMBRE} caracteres.")
    if len(email) > MAX_EMAIL:
        errores.append(f"El email no puede pasar de {MAX_EMAIL} caracteres.")
    if len(mensaje_original) > MAX_MENSAJE:
        errores.append(f"El mensaje no puede pasar de {MAX_MENSAJE} caracteres.")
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
    # Primero se guarda: si la IA falla, el contacto ya está a salvo (regla 4)
    sesion.add(contacto)
    sesion.commit()
    procesar_con_ia(sesion, contacto)
    return contacto


def procesar_con_ia(sesion: Session, contacto: Contacto) -> None:
    """Clasifica con la IA, vuelve a puntuar y pide un borrador (al guardar un contacto nuevo).

    Si un agente falla, queda apuntado en ejecuciones_ia y se sigue con lo que haya:
    sin clasificar se usa la plantilla genérica; sin borrador de la IA, la plantilla.
    """
    if clasificador.clasificar(sesion, contacto):
        puntuar(contacto)  # la puntuación la deciden las reglas, con los datos que extrajo la IA
    redactor.redactar(sesion, contacto, plantilla_de(sesion, contacto))
    sesion.commit()


def reintentar_ia(sesion: Session, contacto: Contacto) -> None:
    """Repite solo los agentes cuyo último intento falló (no gasta llamadas en lo que fue bien).

    Si se vuelve a clasificar bien, también se vuelve a redactar: cambia la plantilla que le toca.
    """
    fallidos = ia.agentes_fallidos(sesion, contacto.id)
    reclasificado = "clasificador" in fallidos and clasificador.clasificar(sesion, contacto)
    if reclasificado:
        puntuar(contacto)
    if "redactor" in fallidos or reclasificado:
        redactor.redactar(sesion, contacto, plantilla_de(sesion, contacto))
    if "traspaso" in fallidos:
        traspasos = [i for i in contacto.interacciones if i.tipo == "traspaso"]
        if traspasos:
            ultimo = max(traspasos, key=lambda i: i.id)
            # Solo lo que pasó antes de ese traspaso: es lo que debía resumir
            anteriores = [i for i in contacto.interacciones if i.id < ultimo.id]
            resumen = traspaso.resumir_traspaso(sesion, contacto, anteriores)
            if resumen:
                # Se corrige el resumen del último traspaso, sin crear otro (regla 6)
                ultimo.texto = f"{ultimo.texto.splitlines()[0]}\n{resumen}"
    sesion.commit()


def resumen_fijo(contacto: Contacto) -> str:
    """Resumen de repuesto si la IA falla: las últimas entradas del historial, recortadas."""
    ultimas = contacto.interacciones[-LINEAS_RESUMEN:]
    lineas = [f"- {i.tipo} ({i.autor}): {i.texto[:100]}" for i in ultimas]
    return "Resumen automático no disponible. Últimas entradas del historial:\n" + "\n".join(lineas)


def reasignar(sesion: Session, contacto: Contacto, comercial: Comercial) -> bool:
    """Pasa el contacto a otro comercial con un resumen del historial (lo confirma una persona).

    Devuelve False si ya era su comercial: así no se duplica el traspaso (regla 6).
    Si la IA falla, se reasigna igual con el resumen de repuesto (regla 4).
    """
    if contacto.comercial_id == comercial.id:
        return False
    # El resumen se hace antes de apuntar el traspaso: resume lo que ha pasado hasta ahora
    resumen = traspaso.resumir_traspaso(sesion, contacto) or resumen_fijo(contacto)
    anterior = contacto.comercial.nombre if contacto.comercial else "Sin asignar"
    contacto.comercial = comercial
    contacto.interacciones.append(Interaccion(
        tipo="traspaso", texto=f"De {anterior} a {comercial.nombre}.\n{resumen}", autor=AUTOR_EQUIPO
    ))
    sesion.commit()
    return True


def sugerir_comercial(sesion: Session, contacto: Contacto, momento: datetime) -> dict | None:
    """Comercial que se propone para el contacto, con el motivo. Lo confirma una persona (regla 5).

    Regla fija y explicable (no la decide la IA): primero quien menos casos abiertos tiene
    (contactos asignados en estado "nuevo"); si empatan, quien lleva más tiempo sin recibir un
    caso por traspaso. Solo comerciales activos y nunca el que ya lleva el contacto.
    Devuelve {"comercial", "motivo"} o None si no hay a quién proponer.
    """
    candidatos = (sesion.query(Comercial).filter_by(activo=True)
                  .filter(Comercial.id != contacto.comercial_id).all())
    if not candidatos:
        return None
    traspasos = sesion.query(Interaccion).filter_by(tipo="traspaso").all()

    def datos(comercial: Comercial) -> tuple[int, datetime | None]:
        abiertos = sesion.query(Contacto).filter_by(comercial_id=comercial.id, estado="nuevo").count()
        # La primera línea de un traspaso es "De X a <nombre>." (ver reasignar)
        recibidos = [i.creado_en for i in traspasos
                     if i.texto.splitlines()[0].endswith(f" a {comercial.nombre}.")]
        return abiertos, max(recibidos, default=None)

    # Quien nunca ha recibido un caso cuenta como el que más tiempo lleva sin recibirlo
    info = {c.id: datos(c) for c in candidatos}
    elegido = min(candidatos, key=lambda c: (info[c.id][0], info[c.id][1] or datetime.min, c.id))
    abiertos, ultimo = info[elegido.id]
    casos = "1 caso abierto" if abiertos == 1 else f"{abiertos} casos abiertos"
    if ultimo is None:
        cuando = "aún no ha recibido casos por traspaso"
    elif momento - ultimo < timedelta(days=1):
        cuando = f"último caso recibido hace {int((momento - ultimo).total_seconds() // 3600)} h"
    else:
        cuando = f"último caso recibido hace {(momento - ultimo).days} días"
    return {"comercial": elegido, "motivo": f"{casos}, {cuando}"}


def sin_responder(contacto: Contacto, momento: datetime) -> bool:
    """True si el contacto sigue sin respuesta y lleva más horas de las permitidas.

    Se calcula al vuelo cada vez (no se guarda), así el aviso nunca se duplica.
    """
    limite = timedelta(hours=HORAS_AVISO_SIN_RESPUESTA)
    return contacto.estado == "nuevo" and momento - contacto.creado_en > limite


def cola(sesion: Session, momento: datetime) -> list[dict]:
    """Contactos sin responder, de mayor a menor puntuación (a igualdad, el más antiguo antes).

    Devuelve diccionarios con los campos acordados con frontend, más `sin_responder` y `creado_en`.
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
            "creado_en": c.creado_en,  # para que la cola muestre "Llegó hace X"
        }
        for c in contactos
    ]


def borrador(sesion: Session, contacto: Contacto) -> str:
    """Texto propuesto para la primera respuesta: el último borrador de la IA o, si no hay, la plantilla."""
    borradores_ia = [i for i in contacto.interacciones if i.tipo == "borrador_ia"]
    # El de id más alto es el más reciente (dos pueden tener la misma hora)
    return max(borradores_ia, key=lambda i: i.id).texto if borradores_ia else plantilla_de(sesion, contacto)


def plantilla_de(sesion: Session, contacto: Contacto) -> str:
    """La plantilla fija de su tipo de cliente (o la genérica). Es el plan B si la IA falla."""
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
