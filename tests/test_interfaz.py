"""Tests de la interfaz (frontend): avisos y estados que ve la persona usuaria."""

from fastapi.testclient import TestClient

from app.main import app

cliente = TestClient(app)
DATOS = {"nombre": "Ana", "email": "ana@example.com", "mensaje_original": "Hola", "canal_origen": "web"}


def test_mini_oficina_muestra_los_3_agentes_sin_inventar_actividad():
    # Sin ejecuciones en ejecuciones_ia, los 3 agentes salen "sin actividad" y ninguna conexión está activa
    html = cliente.get("/").text
    for agente in ["Clasificador", "Redactor", "Traspaso"]:
        assert f'data-sala="{agente}"' in html  # una sala por agente en la oficina
    assert html.count('" data-vis="sin">') == 3  # las 3 salas empiezan en «sin actividad»
    assert "Aún no conectado" not in html
    assert "Aún no ha trabajado" in html
    assert 'class="enlace" data-activo' not in html  # ninguna conexión viene activa del servidor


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


def test_el_recorrido_de_la_ficha_solo_enciende_lo_que_ha_pasado():
    # Contacto recién creado: llegó y tiene acuse; no está respondido ni traspasado
    ficha = cliente.post("/contactos", data=DATOS).text
    assert 'aria-label="Recorrido del contacto"' in ficha
    assert ficha.count("llena-linea block") <= 1  # como mucho la línea Llegó → Acuse
    assert "Siguiente paso" in ficha or "Hecho" in ficha
    assert "Respondido" in ficha and "Pendiente" in ficha
    assert "↔ Traspasado" not in ficha  # el traspaso es opcional: solo sale si ha ocurrido


def test_el_campo_de_paneles_se_enciende_segun_los_contactos_calientes():
    inicio = cliente.get("/").text
    assert inicio.count("panel-on") + inicio.count("panel-off") >= 78
    # Sin ningún contacto caliente no puede haber paneles encendidos
    if "Campo encendido: 0 de" in inicio:
        assert 'class="panel-on"' not in inicio


def test_la_portada_tiene_la_casa_3d_con_los_datos_reales_y_el_seguidor_solar():
    inicio = cliente.get("/").text
    # La casa recibe los contactos calientes y el total reales de la cola (no inventados)
    assert 'id="casa3d"' in inicio and 'data-calientes="' in inicio and 'data-total="' in inicio
    # Si Three.js no carga (sin internet), la portada sigue funcionando: el script captura el error
    assert "caja.remove()" in inicio
    # Los paneles del campo se inclinan con la variable --incl calculada por la hora del sol
    assert "panel-inc" in inicio and '"--incl"' in inicio


def test_el_cielo_avanza_con_el_scroll():
    inicio = cliente.get("/").text
    # La hora real al abrir; al hacer scroll avanza hasta el atardecer (sin etiqueta de hora)
    assert 'addEventListener("scroll"' in inicio and 'id="hora-cielo"' not in inicio
    assert "solaria:hora" in inicio  # la casa 3D escucha el mismo reloj


def test_la_portada_nunca_es_de_noche():
    inicio = cliente.get("/").text
    # Pedido de diseño: sin luna, sin estrellas y sin noche aunque en el ordenador sea de noche
    assert 'id="luna"' not in inicio and "--estrellas" not in inicio and 'class="titila' not in inicio
    assert "#0b1026" not in inicio and "#1e1b4b" not in inicio  # colores del cielo de noche
    assert "0x9db4ff" not in inicio  # luz de luna de la casa 3D


def test_la_oficina_usa_solo_datos_reales_y_conserva_el_orden_de_trabajo():
    html = cliente.get("/").text
    # Los datos que pinta el script salen del servidor (ejecuciones_ia), con la fecha de la última ejecución
    assert 'id="agentes-datos"' in html and '"ultima": null' in html
    # Nada aleatorio: el estado y las conexiones se calculan con las fechas reales
    assert "Math.random" not in html
    # Orden real del flujo: clasificar, redactar y (si se reasigna) traspasar
    sala = lambda n: html.index(f'class="sala" data-sala="{n}"')  # la sala dibujada (no el CSS)
    assert sala("Clasificador") < sala("Redactor") < sala("Traspaso")
    # Cada sala se puede pulsar (botón con nombre accesible) y el servidor se vuelve a consultar cada 8 s
    assert html.count("data-sala-btn=") >= 6 and "setInterval(refrescar, 8000)" in html


def test_la_oficina_enseña_el_estado_real_cuando_hay_ejecuciones():
    from datetime import timedelta
    from app.bd import Sesion
    from app.modelos import EjecucionIA
    from app.reloj import ahora
    ficha = cliente.post("/contactos", data=DATOS).text  # crea el contacto y las ejecuciones (que fallan sin Gemini)
    with Sesion() as sesion:
        tiene = sesion.query(EjecucionIA).count() > 0
    html = cliente.get("/").text
    if tiene:
        assert '"ultima": "' in html  # al menos un agente ya tiene fecha real de su última ejecución


def test_inicio_tiene_la_franja_compacta_y_la_oficina_en_una_ventana():
    html = cliente.get("/").text
    # En Inicio solo hay una franja con los agentes y el botón; la oficina completa está en una ventana (dialog)
    assert "Entrar en la oficina" in html and 'id="of-dialogo"' in html and "data-miniatura" in html
    assert 'id="of-aviso"' in html  # aviso en rojo si algún agente falló (lo rellena el script con datos reales)
    # La oficina grande no está pintada en la página: va dentro de la ventana
    assert html.index('id="of-dialogo"') < html.index('data-plano')
    # El enlace «Abrir un contacto de la cola» necesita su destino
    assert 'id="cola"' in html


def test_los_paseantes_del_pasillo_se_avisan_como_decoracion():
    html = cliente.get("/").text
    # Los muñecos que pasean por el pasillo son ambiente; la actividad real son los 3 agentes y su mensajero
    assert "solo decoración" in html and 'class="camina c1"' in html


def test_la_portada_tiene_parallax_con_el_scroll_y_luz_de_atardecer():
    html = cliente.get("/").text
    # Cada capa baja a su velocidad con el scroll (--sy) y el atardecer se intensifica con --p
    assert "var(--sy, 0) * var(--k)" in html and '"--sy"' in html and '"--p"' in html
    assert "mix-blend-mode: screen" in html  # resplandor naranja sobre colinas y paneles
