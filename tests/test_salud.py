from fastapi.testclient import TestClient

from app.main import app

# Cliente de pruebas: llama a la web sin arrancar el servidor
cliente = TestClient(app)


def test_salud():
    respuesta = cliente.get("/health")
    assert respuesta.status_code == 200
    assert respuesta.json() == {"estado": "ok"}


def test_inicio_avisa_de_que_es_simulacion():
    respuesta = cliente.get("/")
    assert respuesta.status_code == 200
    assert "SIMULACIÓN" in respuesta.text
