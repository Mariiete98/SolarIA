"""Tests de guardar contacto, ficha, confirmar respuesta y aviso de sin responder."""

import json
from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from app.main import app
from app.modelos import Contacto
from app.servicios import ia
from app.servicios.contactos import borrador, cola, plantilla_de, sin_responder
from seed.cargar import cargar

cliente = TestClient(app)
# La función real, guardada antes de que el fixture sin_gemini la sustituya
ia_llamar_gemini_real = ia._llamar_gemini

DATOS = {
    "nombre": "Ana Prieto",
    "email": "ana.prieto@example.com",
    "mensaje_original": "Quiero placas para mi casa",
    "canal_origen": "web",
}


def test_guardar_contacto_crea_entrada_y_acuse_y_va_a_la_ficha(bd):
    respuesta = cliente.post("/contactos", data=DATOS, follow_redirects=False)
    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/contactos/1"

    with bd() as sesion:
        contacto = sesion.get(Contacto, 1)
        assert contacto.estado == "nuevo"
        assert contacto.puntuacion == 0  # sin IA aún no sabemos tipo ni plazo
        assert [i.tipo for i in contacto.interacciones] == ["entrada", "acuse"]


def test_campos_vacios_muestran_error_y_no_guardan(bd):
    respuesta = cliente.post("/contactos", data={**DATOS, "nombre": " "})
    assert respuesta.status_code == 400
    assert "El nombre es obligatorio" in respuesta.text
    with bd() as sesion:
        assert sesion.query(Contacto).count() == 0


def test_email_real_se_rechaza(bd):
    respuesta = cliente.post("/contactos", data={**DATOS, "email": "ana@gmail.com"})
    assert respuesta.status_code == 400
    assert "@example.com" in respuesta.text
    with bd() as sesion:
        assert sesion.query(Contacto).count() == 0


def test_canal_inventado_se_rechaza():
    respuesta = cliente.post("/contactos", data={**DATOS, "canal_origen": "telefono"})
    assert respuesta.status_code == 400


def test_aviso_sin_responder_a_partir_de_24_horas():
    llegada = datetime(2026, 12, 1, 10, 0)
    contacto = Contacto(nombre="Ana", email="ana@example.com", mensaje_original="Hola",
                        estado="nuevo", creado_en=llegada)
    assert not sin_responder(contacto, llegada + timedelta(hours=23))
    assert sin_responder(contacto, llegada + timedelta(hours=25))
    contacto.estado = "respondido"
    assert not sin_responder(contacto, llegada + timedelta(hours=25))


def test_cola_solo_trae_los_nuevos_de_mayor_a_menor(bd):
    with bd() as sesion:
        cargar(sesion)
        respondido = sesion.query(Contacto).filter_by(nombre="Marta Ruiz").one()
        respondido.estado = "respondido"
        sesion.commit()
        nombres = [c["nombre"] for c in cola(sesion, datetime(2030, 1, 1))]
    assert "Marta Ruiz" not in nombres
    assert nombres == ["Talleres Ebro (ficticio)", "Rosa Vidal", "Jorge Pardo"]


def test_inicio_avisa_del_contacto_antiguo_de_los_datos_de_prueba(bd):
    with bd() as sesion:
        cargar(sesion)
    respuesta = cliente.get("/")
    assert respuesta.text.count("Sin responder") == 1  # solo Rosa lleva más de 24 h


def test_ficha_muestra_datos_historial_y_borrador(bd):
    cliente.post("/contactos", data=DATOS)
    respuesta = cliente.get("/contactos/1")
    assert respuesta.status_code == 200
    assert "Ana Prieto" in respuesta.text
    assert "Quiero placas para mi casa" in respuesta.text  # historial: entrada
    assert "Confirmar envío (simulado)" in respuesta.text
    # En los tests Gemini siempre falla: la ficha avisa y ofrece reintentar
    assert "Reintentar" in respuesta.text


def test_ficha_que_no_existe_da_404():
    assert cliente.get("/contactos/999").status_code == 404


def test_confirmar_respuesta_dos_veces_no_duplica(bd):
    cliente.post("/contactos", data=DATOS)
    for _ in range(2):
        respuesta = cliente.post("/contactos/1/responder", data={"texto": "Hola Ana"},
                                 follow_redirects=False)
        assert respuesta.status_code == 303

    with bd() as sesion:
        contacto = sesion.get(Contacto, 1)
        assert contacto.estado == "respondido"
        assert contacto.primera_respuesta_en is not None
        enviadas = [i for i in contacto.interacciones if i.tipo == "respuesta_enviada"]
        assert [i.texto for i in enviadas] == ["Hola Ana"]


def test_confirmar_respuesta_vacia_no_hace_nada(bd):
    cliente.post("/contactos", data=DATOS)
    respuesta = cliente.post("/contactos/1/responder", data={"texto": "  "})
    assert respuesta.status_code == 400
    with bd() as sesion:
        assert sesion.get(Contacto, 1).estado == "nuevo"


# --- IA al guardar y reintento (Gemini simulado, nunca real) ---

def gemini_que_funciona(monkeypatch, texto_borrador="Hola Ana, te llamamos esta semana."):
    """Sustituye a Gemini: responde lo que pide cada agente según su esquema."""
    def falso(rol, texto, esquema):
        if esquema is ia.Clasificacion:
            return json.dumps({"tipo_cliente": "unifamiliar", "plazo": "este_mes",
                               "factura_mensual": None, "pide_visita": True,
                               "otro_presupuesto": None})
        return json.dumps({"texto": texto_borrador})

    monkeypatch.setattr(ia, "_llamar_gemini", falso)


def test_guardar_sin_gemini_guarda_igual_y_avisa(bd):
    with bd() as sesion:
        cargar(sesion)  # para tener plantillas
    cliente.post("/contactos", data=DATOS)

    respuesta = cliente.get("/contactos/5")  # el seed trae 4 contactos
    assert respuesta.status_code == 200
    assert "Reintentar" in respuesta.text
    with bd() as sesion:
        contacto = sesion.get(Contacto, 5)
        assert contacto.clasificado_por == "manual"
        assert borrador(sesion, contacto) == plantilla_de(sesion, contacto)


def test_guardar_con_gemini_puntua_y_usa_borrador_ia(bd, monkeypatch):
    gemini_que_funciona(monkeypatch)
    cliente.post("/contactos", data=DATOS)

    with bd() as sesion:
        contacto = sesion.get(Contacto, 1)
        assert contacto.clasificado_por == "ia"
        assert contacto.puntuacion > 0  # se volvió a puntuar con lo que extrajo la IA
    respuesta = cliente.get("/contactos/1")
    assert "Hola Ana, te llamamos esta semana." in respuesta.text
    assert "Reintentar" not in respuesta.text


def test_reintentar_ia_tras_fallo(bd, monkeypatch):
    cliente.post("/contactos", data=DATOS)  # Gemini falla
    gemini_que_funciona(monkeypatch)

    respuesta = cliente.post("/contactos/1/reintentar_ia", follow_redirects=False)
    assert respuesta.status_code == 303
    assert "Reintentar" not in cliente.get("/contactos/1").text


def test_reintentar_dos_veces_muestra_ultimo_borrador(bd, monkeypatch):
    gemini_que_funciona(monkeypatch, "Primer borrador.")
    cliente.post("/contactos", data=DATOS)
    gemini_que_funciona(monkeypatch, "Segundo borrador.")
    cliente.post("/contactos/1/reintentar_ia")

    texto = cliente.get("/contactos/1").text
    assert "Segundo borrador." in texto and "Primer borrador." in texto  # el primero queda en el historial
    with bd() as sesion:
        assert borrador(sesion, sesion.get(Contacto, 1)) == "Segundo borrador."


def test_reintentar_contacto_que_no_existe_da_404():
    assert cliente.post("/contactos/999/reintentar_ia").status_code == 404


def test_sin_clave_ni_modelo_no_rompe_la_app(bd, monkeypatch):
    """Punto de revisión 2: con la función real (sin clave ni modelo) no hay error 500.

    No llega a la red: el SDK falla al crear el cliente, antes de conectarse.
    """
    monkeypatch.setattr(ia, "_llamar_gemini", ia_llamar_gemini_real)
    for variable in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_MODEL"):
        monkeypatch.delenv(variable, raising=False)

    assert cliente.post("/contactos", data=DATOS, follow_redirects=False).status_code == 303
    assert "Reintentar" in cliente.get("/contactos/1").text
