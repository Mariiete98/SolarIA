"""Tests de los agentes de IA. Nunca llaman a Gemini: sustituyen `_llamar_gemini` por respuestas fijas."""

import json

import pytest

from app.modelos import Contacto, EjecucionIA, Interaccion
from app.servicios import ia
from app.servicios.clasificador import clasificar
from app.servicios.redactor import redactar
from app.servicios.traspaso import resumir_traspaso


def respuestas(monkeypatch, *salidas):
    """Hace que Gemini "responda" cada salida por orden. Si una salida es una excepción, la lanza."""
    pendientes = list(salidas)

    def falso(rol, texto, esquema):
        salida = pendientes.pop(0)
        if isinstance(salida, Exception):
            raise salida
        return salida

    monkeypatch.setattr(ia, "_llamar_gemini", falso)


@pytest.fixture
def contacto(bd):
    """Un contacto guardado y la sesión abierta, para trabajar con él."""
    with bd() as sesion:
        c = Contacto(nombre="Ana Prieto", email="ana@example.com",
                     mensaje_original="Casa en Teruel, pago 180 € al mes. ¿Podéis venir a verla?")
        sesion.add(c)
        sesion.commit()
        yield sesion, c


CLASIFICACION_OK = json.dumps({"tipo_cliente": "unifamiliar", "plazo": "este_mes",
                               "factura_mensual": 180, "pide_visita": True,
                               "otro_presupuesto": None})


def ejecuciones(sesion):
    return sesion.query(EjecucionIA).order_by(EjecucionIA.id).all()


def test_clasificar_rellena_campos(monkeypatch, contacto):
    sesion, c = contacto
    respuestas(monkeypatch, CLASIFICACION_OK)

    assert clasificar(sesion, c) is True
    assert (c.tipo_cliente, c.plazo, c.factura_mensual) == ("unifamiliar", "este_mes", 180)
    assert c.pide_visita is True
    assert c.otro_presupuesto is False  # null de la IA = no lo sabemos = False
    assert c.clasificado_por == "ia"
    [e] = ejecuciones(sesion)
    assert e.ok and e.agente == "clasificador" and e.duracion_ms is not None


def test_json_roto_reintenta_una_vez(monkeypatch, contacto):
    sesion, c = contacto
    respuestas(monkeypatch, "{roto", CLASIFICACION_OK)

    assert clasificar(sesion, c) is True
    assert [e.ok for e in ejecuciones(sesion)] == [False, True]


def test_valor_no_permitido_falla_dos_veces(monkeypatch, contacto):
    sesion, c = contacto
    malo = json.dumps({"tipo_cliente": "chalet", "plazo": None, "factura_mensual": None,
                       "pide_visita": None, "otro_presupuesto": None})
    respuestas(monkeypatch, malo, malo)

    assert clasificar(sesion, c) is False
    assert [e.ok for e in ejecuciones(sesion)] == [False, False]
    assert c.tipo_cliente is None and c.clasificado_por == "manual"


def test_error_de_red_se_registra(monkeypatch, contacto):
    sesion, c = contacto
    respuestas(monkeypatch, ConnectionError("sin conexión"))

    assert clasificar(sesion, c) is False
    [e] = ejecuciones(sesion)  # un error de red no se reintenta
    assert not e.ok and "sin conexión" in e.error


# --- Redactor ---

PLANTILLA = "Hola {nombre}, gracias por escribirnos. Te llamamos pronto."


def borrador(texto):
    return json.dumps({"texto": texto})


def test_redactar_guarda_borrador_ia(monkeypatch, contacto):
    sesion, c = contacto
    respuestas(monkeypatch, borrador("Hola Ana, te llamamos para la visita."))

    assert redactar(sesion, c, PLANTILLA) is True
    ultima = c.interacciones[-1]
    assert (ultima.tipo, ultima.texto) == ("borrador_ia", "Hola Ana, te llamamos para la visita.")
    [e] = ejecuciones(sesion)
    assert e.ok and e.agente == "redactor"


def test_borrador_con_euros_inventados_se_rechaza(monkeypatch, contacto):
    sesion, c = contacto
    respuestas(monkeypatch, borrador("Hola Ana, la instalación cuesta 5.000 €."))

    assert redactar(sesion, c, PLANTILLA) is False
    assert c.interacciones == []
    [e] = ejecuciones(sesion)  # rechazado no se reintenta: la regla lo detecta en código
    assert not e.ok and "euros o fechas" in e.error


def test_borrador_con_cifra_del_mensaje_se_acepta(monkeypatch, contacto):
    sesion, c = contacto  # el mensaje dice "pago 180 € al mes"
    respuestas(monkeypatch, borrador("Con una factura de 180 € al mes te conviene."))

    assert redactar(sesion, c, PLANTILLA) is True


def test_borrador_con_fecha_inventada_se_rechaza(monkeypatch, contacto):
    sesion, c = contacto
    respuestas(monkeypatch, borrador("Te visitamos el 3 de enero."))

    assert redactar(sesion, c, PLANTILLA) is False


def test_inventa_datos_compara_cifras_enteras(contacto):
    _, c = contacto  # "180" está en el mensaje, pero "80" no
    assert ia.inventa_datos("Son 80 euros.", c) is True
    assert ia.inventa_datos("Pagas 180 euros.", c) is False
    assert ia.inventa_datos("Te visitamos el 12/01.", c) is True


def test_inventa_datos_compara_fechas_enteras(contacto):
    _, c = contacto
    c.mensaje_original = "Os puedo atender el 13 de enero o el 12/01/2027"
    assert ia.inventa_datos("Vamos el 3 de enero.", c) is True  # "3 de enero" no es "13 de enero"
    assert ia.inventa_datos("Vamos el 2/01.", c) is True
    assert ia.inventa_datos("Vamos el 13 de enero.", c) is False


def test_inventa_datos_detecta_eur_y_fechas_con_guiones(contacto):
    _, c = contacto
    assert ia.inventa_datos("Cuesta 5000 EUR.", c) is True
    assert ia.inventa_datos("Vamos el 15-01-2027.", c) is True


# --- Mini oficina ---

def test_agentes_sin_actividad(bd):
    with bd() as sesion:
        lista = ia.agentes(sesion)
    assert [a["nombre"] for a in lista] == ["Clasificador", "Redactor", "Traspaso"]
    assert [a["estado"] for a in lista] == ["sin", "sin", "sin"]
    assert all(a["ultima"] is None and a["funcion"] for a in lista)


def test_agentes_usa_la_ultima_ejecucion_de_cada_uno(contacto):
    sesion, c = contacto
    for agente, ok in [("clasificador", True), ("clasificador", False), ("redactor", True)]:
        sesion.add(EjecucionIA(contacto_id=c.id, agente=agente, entrada="x", ok=ok))
    sesion.commit()

    clasificador, redactor, traspaso = ia.agentes(sesion)
    assert clasificador["estado"] == "error"  # el último intento falló, aunque antes fue bien
    assert redactor["estado"] == "ok" and redactor["ultima"] is not None
    assert traspaso["estado"] == "sin"


# --- Traspaso ---

def resumen(*lineas):
    return json.dumps({"lineas": list(lineas)})


def test_resumir_traspaso_devuelve_las_lineas(monkeypatch, contacto):
    sesion, c = contacto
    respuestas(monkeypatch, resumen("Ana tiene una casa en Teruel.", "Paga 180 € al mes."))

    assert resumir_traspaso(sesion, c) == "Ana tiene una casa en Teruel.\nPaga 180 € al mes."
    [e] = ejecuciones(sesion)
    assert e.ok and e.agente == "traspaso"


def test_resumen_con_euros_inventados_se_rechaza(monkeypatch, contacto):
    sesion, c = contacto
    respuestas(monkeypatch, resumen("El presupuesto es de 5.000 €."))

    assert resumir_traspaso(sesion, c) is None
    [e] = ejecuciones(sesion)
    assert not e.ok and "euros o fechas" in e.error


def test_resumen_puede_usar_cifras_del_historial(monkeypatch, contacto):
    sesion, c = contacto
    c.interacciones.append(Interaccion(tipo="nota", texto="Le pasé un presupuesto de 7.000 €",
                                       autor="Lucía Vera"))
    respuestas(monkeypatch, resumen("Tiene un presupuesto nuestro de 7.000 €."))

    assert resumir_traspaso(sesion, c) is not None


def test_resumen_de_mas_de_5_lineas_no_vale(monkeypatch, contacto):
    sesion, c = contacto
    seis = resumen(*[f"Línea {n}." for n in range(6)])
    respuestas(monkeypatch, seis, seis)

    assert resumir_traspaso(sesion, c) is None
    assert [e.ok for e in ejecuciones(sesion)] == [False, False]
