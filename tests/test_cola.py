"""Tests de la cola de llamadas (GET /) y del formulario (GET /contactos/nuevo)."""

import re

from fastapi.testclient import TestClient

from app.datos_falsos import CONTACTOS_FALSOS
from app.main import app

# Cliente de pruebas: llama a la web sin arrancar el servidor
cliente = TestClient(app)


def test_cola_ordenada_de_mayor_a_menor_puntuacion():
    respuesta = cliente.get("/")
    assert respuesta.status_code == 200
    # Sacamos del HTML las puntuaciones en el orden en que aparecen
    puntuaciones = [int(p) for p in re.findall(r'font-bold text-2xl">(\d+)<', respuesta.text)]
    assert len(puntuaciones) == len(CONTACTOS_FALSOS)
    assert puntuaciones == sorted(puntuaciones, reverse=True)


def test_cola_muestra_sin_asignar_si_no_hay_comercial():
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
