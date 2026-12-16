"""Tests de la interfaz (frontend): avisos y estados que ve la persona usuaria."""

from fastapi.testclient import TestClient

from app.main import app

cliente = TestClient(app)
DATOS = {"nombre": "Ana", "email": "ana@example.com", "mensaje_original": "Hola", "canal_origen": "web"}


def test_mini_oficina_muestra_los_3_agentes_sin_inventar_actividad():
    # Sin ejecuciones en ejecuciones_ia: Clasificador y Redactor "sin actividad";
    # Traspaso aún no existe, así que sale "Aún no conectado"
    html = cliente.get("/").text
    for agente in ["Clasificador", "Redactor", "Traspaso"]:
        assert agente in html
    assert html.count("Aún no conectado") == 1
    assert html.count("Todavía no ha trabajado.") == 2
    assert "Última actividad" not in html


def test_ficha_de_contacto_sin_clasificar_avisa_de_que_la_puntuacion_es_provisional():
    ficha = cliente.post("/contactos", data=DATOS).text  # sigue la redirección a la ficha
    assert "Sin clasificar" in ficha
    assert "provisional" in ficha


def test_los_formularios_tienen_texto_de_estado_de_carga():
    assert 'data-cargando="Guardando…"' in cliente.get("/contactos/nuevo").text
    ficha = cliente.post("/contactos", data=DATOS).text
    assert 'data-cargando="Confirmando…"' in ficha
