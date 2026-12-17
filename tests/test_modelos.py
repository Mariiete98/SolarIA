from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.bd import Base
from app.modelos import Contacto, Interaccion
from seed.cargar import cargar


def crear_motor(carpeta):
    # Base de datos temporal: los tests no tocan la de verdad
    motor = create_engine(f"sqlite:///{carpeta / 'prueba.db'}")
    Base.metadata.create_all(motor)
    return motor


def test_contacto_e_historial_siguen_al_reabrir(tmp_path):
    motor = crear_motor(tmp_path)
    with Session(motor) as sesion:
        contacto = Contacto(nombre="Ana", email="ana@example.com", mensaje_original="Hola")
        contacto.interacciones.append(Interaccion(tipo="entrada", texto="Hola", autor="Ana"))
        sesion.add(contacto)
        sesion.commit()
    motor.dispose()  # cerramos, como si se apagara la aplicación

    with Session(crear_motor(tmp_path)) as sesion:
        guardado = sesion.query(Contacto).one()
        assert guardado.estado == "nuevo"
        assert guardado.plazo is None
        assert guardado.interacciones[0].texto == "Hola"


def test_los_datos_de_prueba_no_se_duplican(tmp_path):
    with Session(crear_motor(tmp_path)) as sesion:
        assert cargar(sesion) is True
        assert cargar(sesion) is False
        assert sesion.query(Contacto).count() == 9
