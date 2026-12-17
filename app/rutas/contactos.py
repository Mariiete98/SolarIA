"""Rutas de contactos: cola de inicio, formulario, ficha y confirmar respuesta.

Las rutas solo reciben la petición y eligen qué página mostrar; la lógica está en
app/servicios/contactos.py.
"""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.bd import obtener_sesion
from app.modelos import Comercial, Contacto, EjecucionIA
from app.reloj import ahora
from app.servicios import contactos as servicio
from app.servicios import ia

# Un "router" es un grupo de rutas que luego se añade a la aplicación en main.py
router = APIRouter()
plantillas = Jinja2Templates(directory=Path(__file__).parent.parent / "plantillas")

# Atajo: así cada ruta pide la sesión escribiendo solo `sesion: SesionBD`
SesionBD = Annotated[Session, Depends(obtener_sesion)]
# Campo de formulario; si no llega, vale "" y lo detecta nuestra validación
CampoForm = Annotated[str, Form()]


@router.get("/")
def inicio(request: Request, sesion: SesionBD):
    """Página de inicio: la mini oficina y la cola de a quién llamar, de mayor a menor puntuación."""
    return plantillas.TemplateResponse(request, "inicio.html", {
        "cola": servicio.cola(sesion, ahora()),
        "horas_aviso": servicio.HORAS_AVISO_SIN_RESPUESTA,
        "agentes": ia.agentes(sesion),  # mini oficina: estado real de cada agente
    })


@router.get("/contactos/nuevo")
def nuevo_contacto(request: Request):
    """Formulario para dar de alta un contacto."""
    return plantillas.TemplateResponse(request, "nuevo_contacto.html", {"datos": {}, "errores": []})


@router.post("/contactos")
def guardar_contacto(request: Request, sesion: SesionBD, nombre: CampoForm = "",
                     email: CampoForm = "", mensaje_original: CampoForm = "",
                     canal_origen: CampoForm = "web"):
    """Guarda el contacto y lleva a su ficha. Si hay errores, vuelve al formulario."""
    datos = {"nombre": nombre.strip(), "email": email.strip().lower(),
             "mensaje_original": mensaje_original.strip(), "canal_origen": canal_origen}
    errores = servicio.validar(**datos)
    if errores:
        # Volvemos a pintar el formulario con lo que escribió, para no perderlo
        return plantillas.TemplateResponse(
            request, "nuevo_contacto.html", {"datos": datos, "errores": errores}, status_code=400
        )
    contacto = servicio.crear_contacto(sesion, **datos)
    # 303 = "ve a esta otra página"; así recargar la ficha no vuelve a enviar el formulario
    return RedirectResponse(f"/contactos/{contacto.id}", status_code=303)


@router.get("/contactos/{contacto_id}")
def ficha(request: Request, contacto_id: int, sesion: SesionBD):
    """Ficha: datos, puntuación, historial, borrador y actividad de la IA."""
    contacto = sesion.get(Contacto, contacto_id)
    if contacto is None:
        raise HTTPException(status_code=404, detail="Contacto no encontrado")
    actividad_ia = (
        sesion.query(EjecucionIA).filter_by(contacto_id=contacto_id)
        .order_by(EjecucionIA.creado_en.desc()).all()
    )
    return plantillas.TemplateResponse(request, "ficha.html", {
        "c": contacto,
        "sin_responder": servicio.sin_responder(contacto, ahora()),
        "horas_aviso": servicio.HORAS_AVISO_SIN_RESPUESTA,
        "borrador": servicio.borrador(sesion, contacto),
        "actividad_ia": actividad_ia,
        "ia_fallo": ia.ia_fallo(sesion, contacto_id),
        "comerciales": sesion.query(Comercial).filter_by(activo=True).order_by(Comercial.id).all(),
        "sugerencia": servicio.sugerir_comercial(sesion, contacto, ahora()),
    })


@router.post("/contactos/{contacto_id}/responder")
def responder(contacto_id: int, sesion: SesionBD, texto: CampoForm = ""):
    """Una persona confirma el envío simulado de la primera respuesta."""
    contacto = sesion.get(Contacto, contacto_id)
    if contacto is None:
        raise HTTPException(status_code=404, detail="Contacto no encontrado")
    if not texto.strip():
        raise HTTPException(status_code=400, detail="La respuesta no puede estar vacía")
    servicio.confirmar_respuesta(sesion, contacto, texto.strip(), ahora())
    return RedirectResponse(f"/contactos/{contacto_id}", status_code=303)


@router.post("/contactos/{contacto_id}/reintentar_ia")
def reintentar_ia(contacto_id: int, sesion: SesionBD):
    """Repite los agentes de IA que fallaron con este contacto."""
    contacto = sesion.get(Contacto, contacto_id)
    if contacto is None:
        raise HTTPException(status_code=404, detail="Contacto no encontrado")
    servicio.reintentar_ia(sesion, contacto)
    return RedirectResponse(f"/contactos/{contacto_id}", status_code=303)


@router.post("/contactos/{contacto_id}/reasignar")
def reasignar(contacto_id: int, sesion: SesionBD, comercial_id: CampoForm = ""):
    """Una persona confirma pasar el contacto a otro comercial (regla 5)."""
    contacto = sesion.get(Contacto, contacto_id)
    if contacto is None:
        raise HTTPException(status_code=404, detail="Contacto no encontrado")
    # Solo cifras normales y un tamaño razonable: "²" o un número enorme romperían int() o SQLite
    valido = comercial_id.isdecimal() and comercial_id.isascii() and len(comercial_id) <= 9
    comercial = sesion.get(Comercial, int(comercial_id)) if valido else None
    if comercial is None or not comercial.activo:
        raise HTTPException(status_code=400, detail="Elige un comercial activo")
    servicio.reasignar(sesion, contacto, comercial)
    return RedirectResponse(f"/contactos/{contacto_id}", status_code=303)
