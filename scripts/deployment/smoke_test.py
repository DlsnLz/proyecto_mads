"""Prueba de humo de la API sin levantar un servidor (usa TestClient de FastAPI).

Uso:
    python scripts/deployment/smoke_test.py
"""

import os
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(PROJECT_ROOT / "src"))

import pandas as pd
from fastapi.testclient import TestClient

from nombre_paquete.deployment.api import app, DEFAULT_MODEL_PATH
from nombre_paquete.models.mlp import load_mlp, predict_mlp

TRIP = {"PULocationID": 74, "DOLocationID": 75, "pickup_datetime": "2024-03-15T08:30:00"}


def main() -> None:
    os.environ.pop("API_KEY", None)
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200, health.text
        print("GET /health ->", health.json())

        response = client.post("/predict", json=TRIP)
        assert response.status_code == 200, response.text
        body = response.json()
        print("POST /predict ->", body)

        # 2024-03-15 es viernes (dayofweek=4), 08:30 -> hora 8.
        expected = predict_mlp(
            load_mlp(DEFAULT_MODEL_PATH),
            pd.DataFrame({"PULocationID": [74], "DOLocationID": [75],
                          "pickup_hour": [8], "pickup_dayofweek": [4]}),
        )[0]
        assert abs(body["duration_min"] - round(float(expected), 2)) < 1e-6
        print("La API coincide con predict_mlp:", round(float(expected), 2), "min")

        utc = client.post("/predict", json={**TRIP, "pickup_datetime": "2024-03-15T12:30:00Z"})
        assert utc.json()["duration_min"] == body["duration_min"], "UTC 12:30 = NYC 08:30 (EDT)"

        invalid = client.post("/predict", json={**TRIP, "PULocationID": 264})
        assert invalid.status_code == 422
        print("Zona 264 rechazada con 422")

        os.environ["API_KEY"] = "clave-de-prueba"
        assert client.post("/predict", json=TRIP).status_code == 401
        ok = client.post("/predict", json=TRIP, headers={"X-API-Key": "clave-de-prueba"})
        assert ok.status_code == 200
        print("API_KEY: sin cabecera 401, con cabecera 200")
        os.environ.pop("API_KEY")

    print("Prueba de humo superada.")


if __name__ == "__main__":
    main()
