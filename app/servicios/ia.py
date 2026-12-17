"""Agentes de IA: llamadas a Gemini con un rol fijo y una salida fija (validada con Pydantic).

Es el ÚNICO fichero que habla con Gemini (regla 11). La IA no decide prioridades: solo
extrae datos del mensaje y propone un borrador; la puntuación la calculan reglas de código.
Cada llamada, también las que fallan, se apunta en la tabla ejecuciones_ia (regla 7).
"""

import os
import re
import time
from typing import Literal

from google import genai
from google.genai import types
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.modelos import Contacto, EjecucionIA, Interaccion

# Milisegundos que esperamos a Gemini antes de darlo por fallido (el usuario está esperando)
TIEMPO_LIMITE_MS = 10_000
# Intentos si el JSON llega roto o con valores no permitidos: el primero y un reintento (regla 3)
INTENTOS = 2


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


def _llamar_gemini(rol: str, texto: str, esquema: type[BaseModel]) -> str:
    """Envía el texto a Gemini con su rol y devuelve el JSON tal cual llega (sin validar).

    Los tests sustituyen esta función: así nunca se llama a Gemini de verdad (regla 13).
    """
    # Client() lee la clave de GEMINI_API_KEY; si falta, lanza un error (que se registra como fallo)
    cliente = genai.Client(http_options=types.HttpOptions(timeout=TIEMPO_LIMITE_MS))
    respuesta = cliente.models.generate_content(
        model=os.environ["GEMINI_MODEL"],
        contents=texto,
        config=types.GenerateContentConfig(
            system_instruction=rol,
            response_mime_type="application/json",
            response_schema=esquema,  # le pedimos a Gemini esta forma; luego la comprobamos igual
        ),
    )
    return respuesta.text


def _ejecutar(sesion: Session, contacto: Contacto, agente: str, rol: str, entrada: str,
              esquema: type[BaseModel], comprobar=None) -> BaseModel | None:
    """Llama a Gemini, valida la respuesta y apunta cada intento en ejecuciones_ia.

    `comprobar` (opcional) recibe el resultado y devuelve un texto de error si hay que
    rechazarlo. Devuelve el resultado validado, o None si falló. Solo se reintenta si el
    JSON no es válido; un error de conexión, de clave o un rechazo no se arreglan reintentando.
    No hace commit: lo hace quien orquesta el flujo.
    """
    for _ in range(INTENTOS):
        inicio = time.perf_counter()
        salida, error, resultado = None, None, None
        try:
            salida = _llamar_gemini(rol, entrada, esquema)
            resultado = esquema.model_validate_json(salida)
            if comprobar and (error := comprobar(resultado)):
                resultado = None
        except ValidationError as e:
            error = f"Respuesta no válida: {e.errors()[0]['msg']}"
        except Exception as e:  # cualquier fallo de Gemini se registra; la app no se rompe (regla 4)
            error = f"{type(e).__name__}: {e}"
        sesion.add(EjecucionIA(
            contacto_id=contacto.id, agente=agente, entrada=entrada, salida=salida,
            ok=resultado is not None, error=error,
            duracion_ms=round((time.perf_counter() - inicio) * 1000),
        ))
        if resultado is not None or not error.startswith("Respuesta no válida"):
            return resultado
    return None


def clasificar(sesion: Session, contacto: Contacto) -> bool:
    """Rellena tipo_cliente, plazo, factura, visita y competencia con lo que extrae la IA.

    Devuelve True si salió bien. Si falla, el contacto se queda como estaba.
    """
    resultado = _ejecutar(sesion, contacto, "clasificador", ROL_CLASIFICADOR,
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


# --- Redactor ---

class Borrador(BaseModel):
    """Lo que debe devolver el Redactor: solo el texto del borrador."""
    texto: str


ROL_REDACTOR = """Eres el redactor de SolarIA, una empresa de placas solares.
Escribe la primera respuesta a un cliente, en español, cercana y breve (máximo 6 líneas).
Usa SOLO los datos del cliente y la plantilla que te damos. No inventes precios, cifras,
fechas ni promesas. Devuelve SOLO un JSON con el campo "texto"."""

MESES = "enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre"
# Cantidades en euros: "180 €", "5.000 euros", "5000 EUR"... (nos quedamos con el número)
EUROS = re.compile(r"(\d+(?:[.,]\d+)*)\s*(?:€|euros?\b|eur\b)", re.IGNORECASE)
# Fechas: "12/01", "12/01/2027", "15-01-2027" o "3 de enero"
FECHAS = re.compile(rf"\b\d{{1,2}}[/-]\d{{1,2}}(?:[/-]\d{{2,4}})?\b|\b\d{{1,2}} de (?:{MESES})\b",
                    re.IGNORECASE)
NUMEROS = re.compile(r"\d+(?:[.,]\d+)*")


def inventa_datos(texto: str, contacto: Contacto, otros_datos: str = "") -> bool:
    """True si el texto trae euros o fechas que no están en los datos del contacto (regla 2).

    `otros_datos`: más texto que cuenta como dato conocido (por ejemplo, el historial).
    """
    datos = f"{contacto.mensaje_original}\n{otros_datos}".lower()
    # Comparamos números enteros, no trozos: "80" no vale porque el mensaje diga "180"
    numeros_conocidos = set(NUMEROS.findall(datos))
    if contacto.factura_mensual is not None:
        numeros_conocidos.add(f"{contacto.factura_mensual:g}")
    if any(numero not in numeros_conocidos for numero in EUROS.findall(texto)):
        return True
    # Igual con las fechas: enteras, para que "3 de enero" no valga porque el mensaje diga "13 de enero"
    fechas_conocidas = set(FECHAS.findall(datos))
    return any(fecha.lower() not in fechas_conocidas for fecha in FECHAS.findall(texto))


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
        if inventa_datos(resultado.texto, contacto):
            return "Borrador rechazado: euros o fechas que no están en los datos"
        return None

    resultado = _ejecutar(sesion, contacto, "redactor", ROL_REDACTOR,
                          _entrada_redactor(contacto, plantilla), Borrador, comprobar)
    if resultado is None:
        return False
    contacto.interacciones.append(
        Interaccion(tipo="borrador_ia", texto=resultado.texto, autor="IA (redactor)")
    )
    return True


def agentes_fallidos(sesion: Session, contacto_id: int) -> set[str]:
    """Agentes cuyo último intento con este contacto falló (los que hay que reintentar)."""
    ultimos = {}  # agente -> su ejecución más reciente
    for e in sesion.query(EjecucionIA).filter_by(contacto_id=contacto_id).order_by(EjecucionIA.id):
        ultimos[e.agente] = e
    return {agente for agente, e in ultimos.items() if not e.ok}


def ia_fallo(sesion: Session, contacto_id: int) -> bool:
    """True si el último intento de algún agente con este contacto falló (para avisar en la ficha)."""
    return bool(agentes_fallidos(sesion, contacto_id))


# --- Mini oficina ---

# (clave en ejecuciones_ia, nombre visible, qué hace)
AGENTES = [
    ("clasificador", "Clasificador", "Lee el mensaje y saca tipo de cliente, plazo e intención"),
    ("redactor", "Redactor", "Prepara el borrador de la primera respuesta"),
    ("traspaso", "Traspaso", "Resume el historial en 5 líneas para otro comercial"),
]


def agentes(sesion: Session) -> list[dict]:
    """Estado de cada agente para la mini oficina, sacado de su última ejecución (nunca inventado).

    estado: "ok" si la última fue bien, "error" si falló, "sin" si nunca ha trabajado.
    ultima: fecha de esa ejecución o None.
    """
    lista = []
    for clave, nombre, funcion in AGENTES:
        # Su ejecución más reciente, de cualquier contacto (id más alto = más reciente)
        ultima = (sesion.query(EjecucionIA).filter_by(agente=clave)
                  .order_by(EjecucionIA.id.desc()).first())
        if ultima is None:
            estado = "sin"
        else:
            estado = "ok" if ultima.ok else "error"
        lista.append({"nombre": nombre, "funcion": funcion, "estado": estado,
                      "ultima": ultima.creado_en if ultima else None})
    return lista


# --- Traspaso ---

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
        if inventa_datos(" ".join(resultado.lineas), contacto, historial):
            return "Resumen rechazado: euros o fechas que no están en los datos"
        return None

    entrada = (f"Nombre: {contacto.nombre}\n"
               f"Tipo de cliente: {contacto.tipo_cliente or 'no lo sabemos'}\n"
               f"Plazo: {contacto.plazo or 'no lo sabemos'}\n\n"
               f"Historial:\n{historial}")
    resultado = _ejecutar(sesion, contacto, "traspaso", ROL_TRASPASO, entrada, Resumen, comprobar)
    return "\n".join(resultado.lineas) if resultado else None
