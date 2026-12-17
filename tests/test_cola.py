"""Tests de la cola de llamadas (GET /) y del formulario (GET /contactos/nuevo)."""

import re

from fastapi.testclient import TestClient

from app.main import app
from seed.cargar import cargar

# Cliente de pruebas: llama a la web sin arrancar el servidor
cliente = TestClient(app)


def test_cola_ordenada_de_mayor_a_menor_puntuacion(bd):
    with bd() as sesion:
        cargar(sesion)  # 9 contactos de prueba: 8 sin responder y Sergio Blanco ya respondido
    respuesta = cliente.get("/")
    assert respuesta.status_code == 200
    # Sacamos del HTML las puntuaciones en el orden en que aparecen
    puntuaciones = [int(p) for p in re.findall(r'font-bold text-2xl">(\d+)<', respuesta.text)]
    assert len(puntuaciones) == 8
    assert puntuaciones == sorted(puntuaciones, reverse=True)


def test_cola_muestra_sin_asignar_si_no_hay_comercial(bd):
    with bd() as sesion:
        cargar(sesion)
    respuesta = cliente.get("/")
    assert "Sin asignar" in respuesta.text


def test_formulario_tiene_los_cuatro_campos_y_los_tres_canales():
    respuesta = cliente.get("/contactos/nuevo")
    assert respuesta.status_code == 200
    for campo in ["nombre", "email", "mensaje_original", "canal_origen"]:
        assert f'name="{campo}"' in respuesta.text
    for canal in ["web", "feria", "anuncio"]:
        assert f'value="{canal}"' in respuesta.text


def test_formulario_avisa_de_que_es_simulacion():
    respuesta = cliente.get("/contactos/nuevo")
    assert "SIMULACIÓN" in respuesta.text


def test_los_contactos_de_prueba_tienen_acuse_como_en_la_app(bd):
    # Como al crear un contacto en la app: su mensaje de entrada y el acuse simulado
    from app.modelos import Contacto
    from app.servicios.contactos import AUTOR_SISTEMA, TEXTO_ACUSE
    with bd() as sesion:
        cargar(sesion)
        for contacto in sesion.query(Contacto):
            entrada, acuse = contacto.interacciones[:2]  # Sergio tiene además su respuesta
            assert (entrada.tipo, acuse.tipo) == ("entrada", "acuse")
            assert (acuse.texto, acuse.autor) == (TEXTO_ACUSE, AUTOR_SISTEMA)


def test_el_seed_trae_contactos_variados_y_coherentes(bd):
    # Datos de demo: 9 contactos, de los tres canales, y la puntuación siempre la de las reglas
    from app.modelos import Contacto
    from app.servicios.puntuacion import puntuar
    with bd() as sesion:
        cargar(sesion)
        contactos = sesion.query(Contacto).all()
        assert len(contactos) == 9
        assert {c.canal_origen for c in contactos} == {"web", "feria", "anuncio"}
        for c in contactos:
            antes = (c.puntuacion, c.temperatura)
            assert antes == (puntuar(c).puntuacion, c.temperatura), c.nombre
        # Quien está respondido tiene su respuesta en el historial (el recorrido no miente)
        respondidos = [c for c in contactos if c.estado == "respondido"]
        assert respondidos
        for c in respondidos:
            assert "respuesta_enviada" in [i.tipo for i in c.interacciones]
            assert c.primera_respuesta_en is not None
