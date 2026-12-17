"""Piezas comunes de los agentes de IA: la llamada a Gemini, la validación y el registro.

Es el ÚNICO fichero que habla con Gemini (regla 11). Cada agente está en su propio fichero
(clasificador.py, redactor.py, traspaso.py) y llama a Gemini a través de `ejecutar`.
La IA no decide prioridades: la puntuación la calculan reglas de código.
Cada llamada, también las que fallan, se apunta en la tabla ejecuciones_ia (regla 7).
"""

import os
import re
import time

from google import genai
from google.genai import types
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.modelos import Contacto, EjecucionIA

# Milisegundos que esperamos a Gemini antes de darlo por fallido (el usuario está esperando)
TIEMPO_LIMITE_MS = 10_000
# Intentos si el JSON llega roto o con valores no permitidos: el primero y un reintento (regla 3)
INTENTOS = 2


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


def ejecutar(sesion: Session, contacto: Contacto, agente: str, rol: str, entrada: str,
             esquema: type[BaseModel], comprobar=None) -> BaseModel | None:
    """Llama a Gemini, valida la respuesta y apunta cada intento en ejecuciones_ia.

    `comprobar` (opcional) recibe el resultado y devuelve un texto de error si hay que
    rechazarlo. Devuelve el resultado validado, o None si falló. Solo se reintenta si el
    JSON no es válido; un error de conexión, de clave o un rechazo no se arreglan reintentando.
    No hace commit: lo hace quien orquesta el flujo. Los agentes llaman a esta función.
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


# --- Regla 2: la IA no inventa euros ni fechas (la usan el Redactor y Traspaso) ---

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


# --- Avisos y mini oficina ---

def agentes_fallidos(sesion: Session, contacto_id: int) -> set[str]:
    """Agentes cuyo último intento con este contacto falló (los que hay que reintentar)."""
    ultimos = {}  # agente -> su ejecución más reciente
    for e in sesion.query(EjecucionIA).filter_by(contacto_id=contacto_id).order_by(EjecucionIA.id):
        ultimos[e.agente] = e
    return {agente for agente, e in ultimos.items() if not e.ok}


def ia_fallo(sesion: Session, contacto_id: int) -> bool:
    """True si el último intento de algún agente con este contacto falló (para avisar en la ficha)."""
    return bool(agentes_fallidos(sesion, contacto_id))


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
