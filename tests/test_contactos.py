"""Tests de guardar contacto, ficha, confirmar respuesta y aviso de sin responder."""

from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from app.main import app
from app.modelos import Contacto
from app.servicios.contactos import cola, sin_responder
from seed.cargar import cargar

cliente = TestClient(app)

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
    assert "La IA todavía no ha trabajado" in respuesta.text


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
