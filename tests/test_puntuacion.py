from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.bd import Base
from app.modelos import Contacto
from app.servicios.puntuacion import puntuar, temperatura_de
from seed.cargar import cargar


def test_los_datos_de_prueba_cuadran_con_las_reglas(tmp_path):
    # Los contactos de prueba traen la puntuación escrita a mano: las reglas deben dar lo mismo
    motor = create_engine(f"sqlite:///{tmp_path / 'prueba.db'}")
    Base.metadata.create_all(motor)
    with Session(motor) as sesion:
        cargar(sesion)
        for contacto in sesion.query(Contacto):
            esperado = (contacto.puntuacion, contacto.temperatura, contacto.motivos)
            puntuar(contacto)
            assert (contacto.puntuacion, contacto.temperatura, contacto.motivos) == esperado


def test_contacto_sin_datos_es_frio_y_sin_motivos():
    contacto = Contacto(nombre="Ana", email="ana@example.com", mensaje_original="Hola")
    puntuar(contacto)
    assert contacto.puntuacion == 0
    assert contacto.temperatura == "frio"
    assert contacto.motivos == []


def test_factura_de_150_justos_cuenta_como_alta():
    contacto = Contacto(nombre="Ana", email="ana@example.com", mensaje_original="Hola",
                        factura_mensual=150)
    puntuar(contacto)
    assert contacto.motivos == ["factura 150 € +10"]

    contacto.factura_mensual = 149.99
    puntuar(contacto)
    assert contacto.motivos == []


def test_limites_de_temperatura():
    assert temperatura_de(39) == "frio"
    assert temperatura_de(40) == "templado"
    assert temperatura_de(69) == "templado"
    assert temperatura_de(70) == "caliente"
