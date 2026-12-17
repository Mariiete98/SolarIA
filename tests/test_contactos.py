"""Tests de guardar contacto, ficha, confirmar respuesta y aviso de sin responder."""

import json
from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from app.main import app
from app.modelos import Comercial, Contacto, Interaccion
from app.servicios import ia
from app.servicios.clasificador import Clasificacion
from app.servicios.redactor import Borrador
from app.servicios.traspaso import Resumen
from app.servicios.contactos import borrador, cola, plantilla_de, sin_responder, sugerir_comercial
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
    assert nombres == ["Lucía Campos", "Talleres Ebro (ficticio)", "Granja Los Olmos (ficticia)",
                       "Andrés Molina", "Rosa Vidal", "Pilar Ortega", "Jorge Pardo"]


def test_inicio_avisa_del_contacto_antiguo_de_los_datos_de_prueba(bd):
    with bd() as sesion:
        cargar(sesion)
    respuesta = cliente.get("/")
    assert respuesta.text.count("Sin responder") == 2  # Rosa (3 días) y la Granja (30 h)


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


def test_lo_que_no_existe_se_explica_con_una_pagina_y_no_con_json(bd):
    # Issue #19: una persona ve una página de la app con el motivo y cómo volver, no texto técnico
    for ruta, motivo in [("/contactos/999", "Contacto no encontrado"), ("/no-existe", "Página no encontrada")]:
        respuesta = cliente.get(ruta)
        assert respuesta.status_code == 404
        assert respuesta.headers["content-type"].startswith("text/html")
        assert motivo in respuesta.text and 'href="/"' in respuesta.text
    # Los demás errores no cambian: el 400 de una respuesta vacía sigue igual que antes
    cliente.post("/contactos", data=DATOS)
    vacia = cliente.post("/contactos/1/responder", data={"texto": ""})
    assert vacia.status_code == 400 and vacia.headers["content-type"] == "application/json"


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
        if esquema is Clasificacion:
            return json.dumps({"tipo_cliente": "unifamiliar", "plazo": "este_mes",
                               "factura_mensual": None, "pide_visita": True,
                               "otro_presupuesto": None})
        if esquema is Resumen:
            return json.dumps({"lineas": ["Ana quiere placas para su casa.", "Pide visita."]})
        return json.dumps({"texto": texto_borrador})

    monkeypatch.setattr(ia, "_llamar_gemini", falso)


def test_guardar_sin_gemini_guarda_igual_y_avisa(bd):
    with bd() as sesion:
        cargar(sesion)  # para tener plantillas
    cliente.post("/contactos", data=DATOS)

    respuesta = cliente.get("/contactos/10")  # el seed trae 9 contactos
    assert respuesta.status_code == 200
    assert "Reintentar" in respuesta.text
    with bd() as sesion:
        contacto = sesion.get(Contacto, 10)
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


def test_reintentar_tras_fallo_del_redactor_muestra_su_borrador(bd, monkeypatch):
    gemini_que_funciona(monkeypatch, "Primer borrador.")
    funciona = ia._llamar_gemini

    def redactor_caido(rol, texto, esquema):
        if esquema is Borrador:
            raise RuntimeError("Gemini caído")
        return funciona(rol, texto, esquema)

    monkeypatch.setattr(ia, "_llamar_gemini", redactor_caido)
    cliente.post("/contactos", data=DATOS)  # clasifica bien, el redactor falla
    monkeypatch.setattr(ia, "_llamar_gemini", funciona)
    cliente.post("/contactos/1/reintentar_ia")

    with bd() as sesion:
        assert borrador(sesion, sesion.get(Contacto, 1)) == "Primer borrador."


def test_reintentar_sin_fallos_no_llama_a_gemini(bd, monkeypatch):
    gemini_que_funciona(monkeypatch)
    cliente.post("/contactos", data=DATOS)
    monkeypatch.setattr(ia, "_llamar_gemini", ia_falla)  # si se llamara, quedaría un fallo

    cliente.post("/contactos/1/reintentar_ia")
    assert "Reintentar" not in cliente.get("/contactos/1").text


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


# --- Traspaso: reasignar a otro comercial con resumen ---

def contacto_con_comercial(bd):
    """Carga el seed y devuelve (id del contacto 1, id de su comercial, id de otro comercial)."""
    with bd() as sesion:
        cargar(sesion)
        contacto = sesion.get(Contacto, 1)
        otro = sesion.query(Comercial).filter(Comercial.id != contacto.comercial_id).first()
        return contacto.id, contacto.comercial_id, otro.id


def traspasos(sesion, contacto_id):
    return [i for i in sesion.get(Contacto, contacto_id).interacciones if i.tipo == "traspaso"]


def test_reasignar_guarda_traspaso_con_resumen_de_la_ia(bd, monkeypatch):
    gemini_que_funciona(monkeypatch)
    contacto_id, _, otro_id = contacto_con_comercial(bd)

    respuesta = cliente.post(f"/contactos/{contacto_id}/reasignar", data={"comercial_id": otro_id},
                             follow_redirects=False)
    assert respuesta.status_code == 303
    with bd() as sesion:
        assert sesion.get(Contacto, contacto_id).comercial_id == otro_id
        [traspaso] = traspasos(sesion, contacto_id)
        assert traspaso.texto.startswith("De Lucía Vera a ")
        assert "Ana quiere placas para su casa." in traspaso.texto


def test_reasignar_sin_gemini_reasigna_igual_con_resumen_fijo(bd):
    contacto_id, _, otro_id = contacto_con_comercial(bd)  # Gemini falla (fixture sin_gemini)

    cliente.post(f"/contactos/{contacto_id}/reasignar", data={"comercial_id": otro_id})
    with bd() as sesion:
        assert sesion.get(Contacto, contacto_id).comercial_id == otro_id
        [traspaso] = traspasos(sesion, contacto_id)
        assert "Resumen automático no disponible" in traspaso.texto


def test_la_ficha_muestra_el_ultimo_traspaso_en_el_recorrido(bd):
    contacto_id, _, _ = contacto_con_comercial(bd)  # contacto 1, de Lucía Vera
    with bd() as sesion:
        ivan, nora = (sesion.query(Comercial).filter_by(nombre=n).one().id for n in ["Iván Soto", "Nora Gil"])
    cliente.post(f"/contactos/{contacto_id}/reasignar", data={"comercial_id": ivan})
    cliente.post(f"/contactos/{contacto_id}/reasignar", data={"comercial_id": nora})

    ficha = cliente.get(f"/contactos/{contacto_id}").text
    # Solo el recorrido: el historial de más abajo enseña los dos traspasos, y está bien
    recorrido = ficha.split('aria-label="Recorrido del contacto"')[1].split("</nav>")[0]
    assert "De Iván Soto a Nora Gil." in recorrido
    assert "De Lucía Vera" not in recorrido
    assert "Reintentar" in cliente.get(f"/contactos/{contacto_id}").text


def test_reasignar_al_mismo_comercial_no_duplica(bd):
    contacto_id, actual_id, _ = contacto_con_comercial(bd)

    cliente.post(f"/contactos/{contacto_id}/reasignar", data={"comercial_id": actual_id})
    with bd() as sesion:
        assert traspasos(sesion, contacto_id) == []


def test_reasignar_a_comercial_que_no_existe_da_400(bd):
    contacto_id, _, _ = contacto_con_comercial(bd)
    assert cliente.post(f"/contactos/{contacto_id}/reasignar",
                        data={"comercial_id": 999}).status_code == 400


def test_ficha_ofrece_reasignar_a_los_demas_comerciales(bd):
    contacto_id, _, _ = contacto_con_comercial(bd)
    ficha = cliente.get(f"/contactos/{contacto_id}").text
    assert "Confirmar reasignación" in ficha
    assert '<option value="2">Iván Soto</option>' in ficha
    assert '<option value="1">' not in ficha  # su comercial actual no sale en la lista


def test_reintentar_solo_repite_lo_que_fallo(bd, monkeypatch):
    gemini_que_funciona(monkeypatch)
    cliente.post("/contactos", data=DATOS)  # clasificar y redactar van bien
    with bd() as sesion:
        cargar(sesion)
    monkeypatch.setattr(ia, "_llamar_gemini", ia_falla)
    cliente.post("/contactos/1/reasignar", data={"comercial_id": 2})  # el resumen falla

    llamadas = []
    gemini_que_funciona(monkeypatch)
    funciona = ia._llamar_gemini
    monkeypatch.setattr(ia, "_llamar_gemini",
                        lambda rol, texto, esquema: llamadas.append(esquema) or funciona(rol, texto, esquema))
    cliente.post("/contactos/1/reintentar_ia")

    assert llamadas == [Resumen]  # no vuelve a clasificar ni a redactar
    with bd() as sesion:
        [traspaso] = traspasos(sesion, 1)  # se corrige el resumen, no se crea otro traspaso
        assert "Ana quiere placas para su casa." in traspaso.texto
        assert "Resumen automático no disponible" not in traspaso.texto


def ia_falla(rol, texto, esquema):
    raise RuntimeError("Gemini caído")


def test_reasignar_con_comercial_id_raro_da_400_no_500(bd):
    contacto_id, _, _ = contacto_con_comercial(bd)
    for raro in ["²", "99999999999999999999", "abc", ""]:
        respuesta = cliente.post(f"/contactos/{contacto_id}/reasignar", data={"comercial_id": raro})
        assert respuesta.status_code == 400, raro


def test_reintentar_traspaso_solo_resume_lo_anterior_al_traspaso(bd, monkeypatch):
    contacto_id, _, otro_id = contacto_con_comercial(bd)
    cliente.post(f"/contactos/{contacto_id}/reasignar", data={"comercial_id": otro_id})  # falla
    with bd() as sesion:  # después del traspaso, el nuevo comercial llama
        contacto = sesion.get(Contacto, contacto_id)
        contacto.interacciones.append(
            Interaccion(tipo="llamada", texto="Llamada del nuevo comercial", autor="Iván Soto"))
        sesion.commit()

    entradas = []
    gemini_que_funciona(monkeypatch)
    funciona = ia._llamar_gemini
    monkeypatch.setattr(ia, "_llamar_gemini",
                        lambda rol, texto, esquema: entradas.append(texto) or funciona(rol, texto, esquema))
    cliente.post(f"/contactos/{contacto_id}/reintentar_ia")

    [entrada] = entradas
    assert "Llamada del nuevo comercial" not in entrada
    assert "Resumen automático no disponible" not in entrada  # tampoco su propio resumen de repuesto


def test_reintentar_traspaso_que_vuelve_a_fallar_no_duplica(bd):
    contacto_id, _, otro_id = contacto_con_comercial(bd)
    cliente.post(f"/contactos/{contacto_id}/reasignar", data={"comercial_id": otro_id})
    cliente.post(f"/contactos/{contacto_id}/reintentar_ia")  # Gemini sigue fallando

    with bd() as sesion:
        [traspaso] = traspasos(sesion, contacto_id)
        assert "Resumen automático no disponible" in traspaso.texto
    assert "Reintentar" in cliente.get(f"/contactos/{contacto_id}").text


def test_aviso_de_la_ficha_no_dice_que_el_borrador_es_la_plantilla_si_solo_falla_traspaso(bd, monkeypatch):
    gemini_que_funciona(monkeypatch, "Borrador de la IA.")
    cliente.post("/contactos", data=DATOS)
    with bd() as sesion:
        cargar(sesion)
    monkeypatch.setattr(ia, "_llamar_gemini", ia_falla)
    cliente.post("/contactos/1/reasignar", data={"comercial_id": 2})

    ficha = cliente.get("/contactos/1").text
    assert "Reintentar" in ficha
    assert "el borrador usa la plantilla fija" not in ficha


def test_historial_respeta_los_saltos_de_linea(bd):
    cliente.post("/contactos", data=DATOS)
    # whitespace-pre-line: el navegador muestra cada línea del resumen de traspaso por separado
    assert '<p class="mt-0.5 whitespace-pre-line">' in cliente.get("/contactos/1").text


# --- Sugerencia de comercial (la persona confirma; regla 5) ---

AHORA = datetime(2026, 12, 17, 10, 0)


def contacto_nuevo(nombre, comercial=None, estado="nuevo"):
    return Contacto(nombre=nombre, email=f"{nombre.lower()}@example.com", mensaje_original="Hola",
                    comercial=comercial, estado=estado)


def recibio_caso(contacto, de, a, hace):
    """Apunta un traspaso hacia `a` como los que guarda reasignar()."""
    contacto.interacciones.append(Interaccion(tipo="traspaso", texto=f"De {de} a {a.nombre}.\nResumen.",
                                              autor="Equipo SolarIA", creado_en=AHORA - hace))


def test_sugiere_al_que_menos_casos_abiertos_tiene(bd):
    with bd() as sesion:
        ana, bea = Comercial(nombre="Ana"), Comercial(nombre="Bea")
        sesion.add_all([
            contacto_nuevo("Uno", ana), contacto_nuevo("Dos", ana),
            contacto_nuevo("Tres", bea), contacto_nuevo("Cuatro", bea, estado="respondido"),
        ])
        nuevo = contacto_nuevo("Nuevo")
        sesion.add(nuevo)
        sesion.commit()

        sugerencia = sugerir_comercial(sesion, nuevo, AHORA)
        assert sugerencia["comercial"].nombre == "Bea"  # 1 abierto; el respondido no cuenta
        assert "1 caso abierto" in sugerencia["motivo"]


def test_si_empatan_gana_quien_lleva_mas_sin_recibir_un_caso(bd):
    with bd() as sesion:
        ana, bea = Comercial(nombre="Ana"), Comercial(nombre="Bea")
        viejo, nuevo = contacto_nuevo("Viejo", estado="respondido"), contacto_nuevo("Nuevo")
        recibio_caso(viejo, "Sin asignar", ana, timedelta(days=3))
        recibio_caso(viejo, "Ana", bea, timedelta(hours=2))
        sesion.add_all([ana, bea, viejo, nuevo])
        sesion.commit()

        sugerencia = sugerir_comercial(sesion, nuevo, AHORA)
        assert sugerencia["comercial"].nombre == "Ana"
        assert "hace 3 días" in sugerencia["motivo"]


def test_no_sugiere_al_comercial_actual_ni_a_inactivos(bd):
    with bd() as sesion:
        ana, bea, ciro = Comercial(nombre="Ana"), Comercial(nombre="Bea"), Comercial(nombre="Ciro", activo=False)
        contacto = contacto_nuevo("Cliente", ana)
        sesion.add_all([ana, bea, ciro, contacto_nuevo("Otro", bea), contacto])
        sesion.commit()

        assert sugerir_comercial(sesion, contacto, AHORA)["comercial"].nombre == "Bea"


def test_sin_comerciales_no_hay_sugerencia(bd):
    with bd() as sesion:
        contacto = contacto_nuevo("Solo")
        sesion.add(contacto)
        sesion.commit()
        assert sugerir_comercial(sesion, contacto, AHORA) is None


def test_ficha_preselecciona_al_sugerido_y_explica_por_que(bd):
    with bd() as sesion:
        cargar(sesion)  # Lucía, Iván, Nora y Hugo tienen 1 caso abierto; Elena (id 5) y el resto, 0
    ficha = cliente.get("/contactos/3").text  # Jorge Pardo, sin asignar
    assert '<option value="5" selected>Elena Paz</option>' in ficha
    assert "Sugerido: Elena Paz" in ficha


def test_cola_incluye_cuando_llego_cada_contacto(bd):
    # Para que la cola muestre "Llegó hace X" (lo pidió frontend en el PR #37)
    with bd() as sesion:
        cargar(sesion)
        elementos = cola(sesion, datetime(2026, 12, 17, 10, 0))
        contactos = {c.id: c for c in sesion.query(Contacto)}
        assert elementos and all(e["creado_en"] == contactos[e["id"]].creado_en for e in elementos)


def test_textos_demasiado_largos_se_rechazan(bd):
    largo = dict(DATOS, nombre="A" * 101, mensaje_original="x" * 2001,
                 email="a" * 110 + "@example.com")  # 122 caracteres
    respuesta = cliente.post("/contactos", data=largo)
    assert respuesta.status_code == 400
    assert "El nombre no puede pasar de 100 caracteres." in respuesta.text
    assert "El mensaje no puede pasar de 2000 caracteres." in respuesta.text
    assert "El email no puede pasar de 120 caracteres." in respuesta.text
    with bd() as sesion:
        assert sesion.query(Contacto).count() == 0


def test_textos_justo_en_el_limite_se_aceptan(bd):
    justo = dict(DATOS, nombre="A" * 100, mensaje_original="x" * 2000)
    assert cliente.post("/contactos", data=justo, follow_redirects=False).status_code == 303
