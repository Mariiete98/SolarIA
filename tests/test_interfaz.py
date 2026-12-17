"""Tests de la interfaz (frontend): avisos y estados que ve la persona usuaria."""

from fastapi.testclient import TestClient

from app.main import app

cliente = TestClient(app)
DATOS = {"nombre": "Ana", "email": "ana@example.com", "mensaje_original": "Hola", "canal_origen": "web"}


def test_mini_oficina_muestra_los_3_agentes_sin_inventar_actividad():
    # Sin ejecuciones en ejecuciones_ia, los 3 agentes salen "sin actividad"
    html = cliente.get("/").text
    for agente in ["Clasificador", "Redactor", "Traspaso"]:
        assert agente in html
    assert "Aún no conectado" not in html
    assert "Aún no ha trabajado" in html
    assert html.count("Su última ejecución aparecerá aquí.") == 3
    assert "Última actividad" not in html


def test_ficha_de_contacto_sin_clasificar_avisa_de_que_la_puntuacion_es_provisional():
    ficha = cliente.post("/contactos", data=DATOS).text  # sigue la redirección a la ficha
    assert "Sin clasificar" in ficha
    assert "provisional" in ficha


def test_los_formularios_tienen_texto_de_estado_de_carga():
    assert 'data-cargando="Guardando…"' in cliente.get("/contactos/nuevo").text
    ficha = cliente.post("/contactos", data=DATOS).text
    assert 'data-cargando="Confirmando…"' in ficha


def test_ficha_muestra_correo_etiquetas_y_hace_cuanto_llego():
    ficha = cliente.post("/contactos", data=DATOS).text
    assert "Plantilla fija" in ficha  # Gemini está desactivado en los tests: no hay borrador de la IA
    assert "Para" in ficha and "ana@example.com" in ficha
    assert "<time data-desde=" in ficha  # fecha de llegada para pintar "hace X"
    assert "Por qué esta puntuación" in ficha and "Datos clave" in ficha


def test_el_aviso_de_carga_y_el_modo_oscuro_estan_en_todas_las_paginas():
    html = cliente.get("/").text
    assert 'id="carga"' in html            # aviso de carga
    assert 'id="tema"' in html             # interruptor de modo oscuro
    assert 'rel="icon"' in html            # icono de la pestaña
    assert "Saltar al contenido" in html   # accesibilidad con teclado
    assert 'name="description"' in html


def test_el_formulario_de_nuevo_contacto_pide_el_aviso_de_carga_con_ia():
    assert 'data-carga="Guardando el contacto y leyendo su mensaje con la IA…"' in cliente.get("/contactos/nuevo").text


def test_la_cola_pinta_hace_cuanto_llego_si_el_servidor_envia_creado_en():
    from datetime import datetime
    from app.rutas.contactos import plantillas
    contacto = {"id": 1, "nombre": "X", "tipo_cliente": None, "puntuacion": 5, "temperatura": "frio",
                "motivos": [], "comercial": None, "sin_responder": False}
    plantilla = plantillas.get_template("inicio.html")
    con = plantilla.render(cola=[{**contacto, "creado_en": datetime(2026, 12, 16, 9, 0)}], horas_aviso=24, agentes=[])
    sin = plantilla.render(cola=[contacto], horas_aviso=24, agentes=[])
    assert 'data-desde="2026-12-16T09:00:00Z"' in con
    assert "<time data-desde" not in sin  # sin la fecha no se pinta nada y no se rompe


def test_toda_la_tarjeta_de_la_cola_es_pulsable():
    cliente.post("/contactos", data=DATOS)
    html = cliente.get("/").text
    # El enlace del nombre se estira (after:inset-0) sobre la tarjeta, que es "relative"
    assert "after:inset-0" in html and "group relative" in html
    assert html.count('href="/contactos/1"') == 1  # sigue habiendo un único enlace por contacto


def test_historial_no_repite_el_recuadro_si_el_texto_es_igual_al_paso_anterior(bd):
    from app.modelos import Contacto, Interaccion
    with bd() as sesion:
        c = Contacto(nombre="Ana", email="ana@example.com", mensaje_original="d")
        c.interacciones += [
            Interaccion(tipo="acuse", texto="Texto repetido de prueba", autor="SolarIA"),
            Interaccion(tipo="borrador_ia", texto="Texto repetido de prueba", autor="IA (redactor)"),
            Interaccion(tipo="borrador_ia", texto="Otro texto distinto", autor="IA (redactor)"),
        ]
        sesion.add(c)
        sesion.commit()
    ficha = cliente.get("/contactos/1").text
    assert ficha.count("Mismo texto que el paso anterior.") == 1   # solo el segundo, que es idéntico al primero
    assert ficha.count(">Texto repetido de prueba<") == 1          # el recuadro aparece una sola vez
    assert "Otro texto distinto" in ficha                           # lo distinto se muestra siempre
