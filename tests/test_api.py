"""Pruebas de la API de prediccion.

Equivalen a scripts/deployment/smoke_test.py, pero en formato pytest para poder
ejecutarlas en GitHub Actions. No necesitan datos ni red: el checkpoint esta
versionado en el repositorio y la API no consulta el dataset.

    pytest
"""

from datetime import datetime

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from nombre_paquete.deployment.api import DEFAULT_MODEL_PATH, app
from nombre_paquete.models.mlp import load_mlp, predict_mlp

# 2024-03-15 es viernes (dayofweek = 4) y las 08:30 corresponden a la hora 8.
TRIP = {"PULocationID": 74, "DOLocationID": 75, "pickup_datetime": "2024-03-15T08:30:00"}


@pytest.fixture()
def client(monkeypatch):
    """Cliente con la API abierta. El lifespan carga el modelo al entrar al contexto."""
    monkeypatch.delenv("API_KEY", raising=False)
    with TestClient(app) as test_client:
        yield test_client


def test_health_responde_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["known_zones"] > 0
    assert len(body["model_version"]) == 12


def test_prediccion_coincide_con_predict_mlp(client):
    body = client.post("/predict", json=TRIP).json()
    esperado = predict_mlp(
        load_mlp(DEFAULT_MODEL_PATH),
        pd.DataFrame(
            {
                "PULocationID": [74],
                "DOLocationID": [75],
                "pickup_hour": [8],
                "pickup_dayofweek": [4],
            }
        ),
    )[0]
    assert body["duration_min"] == pytest.approx(round(float(esperado), 2), abs=1e-6)


def test_duracion_positiva_y_eta_consistente(client):
    """La ETA debe ser la hora de salida mas la duracion estimada."""
    body = client.post("/predict", json=TRIP).json()
    assert body["duration_min"] > 0
    salida = datetime.fromisoformat(body["pickup_datetime"])
    llegada = datetime.fromisoformat(body["eta"])
    # La duracion de la respuesta viene redondeada a dos decimales: 1 s de tolerancia.
    assert abs((llegada - salida).total_seconds() - body["duration_min"] * 60) < 1.0


def test_hora_utc_se_convierte_a_nueva_york(client):
    """El 15 de marzo rige EDT (UTC-4), asi que las 12:30 UTC son las 08:30 locales."""
    local = client.post("/predict", json=TRIP).json()
    utc = client.post("/predict", json={**TRIP, "pickup_datetime": "2024-03-15T12:30:00Z"}).json()
    assert utc["duration_min"] == local["duration_min"]


@pytest.mark.parametrize("zona", [0, 264, 265, 300])
def test_zonas_fuera_de_rango_rechazadas(client, zona):
    """264 y 265 (desconocida y fuera de NYC) se excluyeron en la limpieza."""
    assert client.post("/predict", json={**TRIP, "PULocationID": zona}).status_code == 422


def test_campo_faltante_rechazado(client):
    assert client.post("/predict", json={"PULocationID": 74}).status_code == 422


def test_zonas_conocidas_no_aparecen_como_no_vistas(client):
    assert client.post("/predict", json=TRIP).json()["unseen_zones"] == []


def test_api_key_exigida_cuando_esta_definida(client, monkeypatch):
    monkeypatch.setenv("API_KEY", "clave-de-prueba")
    assert client.post("/predict", json=TRIP).status_code == 401
    assert client.post("/predict", json=TRIP, headers={"X-API-Key": "otra"}).status_code == 401
    ok = client.post("/predict", json=TRIP, headers={"X-API-Key": "clave-de-prueba"})
    assert ok.status_code == 200
