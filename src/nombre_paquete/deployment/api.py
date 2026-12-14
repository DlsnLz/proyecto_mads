"""API REST que sirve el MLP de duracion de viajes en taxis verdes de Nueva York.

Endpoints:
- GET  /health   estado del servicio y version del modelo cargado.
- POST /predict  duracion estimada en minutos y hora estimada de llegada (ETA).

Configuracion por variables de entorno (ver docs/deployment/deploymentdoc.md):
- MODEL_PATH  ruta al checkpoint del MLP. Por defecto artifacts/mlp_final.pt.
- API_KEY     si se define, las peticiones a /predict deben enviar la cabecera X-API-Key.
"""

from __future__ import annotations

import hashlib
import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Request, Security
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field

from nombre_paquete.models.mlp import load_mlp, predict_mlp

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MODEL_PATH = PROJECT_ROOT / "artifacts" / "mlp_final.pt"
NYC_TZ = ZoneInfo("America/New_York")

# Zonas TLC validas. 264 y 265 (desconocida / fuera de NYC) se excluyeron en la limpieza.
MIN_ZONE, MAX_ZONE = 1, 263


class TripRequest(BaseModel):
    PULocationID: int = Field(..., ge=MIN_ZONE, le=MAX_ZONE, description="Zona TLC de origen.")
    DOLocationID: int = Field(..., ge=MIN_ZONE, le=MAX_ZONE, description="Zona TLC de destino.")
    pickup_datetime: datetime = Field(
        ...,
        description=(
            "Fecha y hora de salida. Sin zona horaria se interpreta como hora local de "
            "Nueva York; con zona horaria se convierte a America/New_York."
        ),
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {"PULocationID": 74, "DOLocationID": 75, "pickup_datetime": "2024-03-15T08:30:00"}
            ]
        }
    }


class TripPrediction(BaseModel):
    duration_min: float = Field(..., description="Duracion estimada del viaje en minutos.")
    pickup_datetime: datetime = Field(..., description="Hora de salida en hora local de Nueva York.")
    eta: datetime = Field(..., description="Hora estimada de llegada en hora local de Nueva York.")
    unseen_zones: list[int] = Field(
        ..., description="Zonas de la peticion que no aparecieron en el entrenamiento."
    )
    model_version: str = Field(..., description="Primeros 12 caracteres del SHA-256 del checkpoint.")


class HealthResponse(BaseModel):
    status: str
    model_path: str
    model_version: str
    known_zones: int


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def _to_nyc_local(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        return moment
    return moment.astimezone(NYC_TZ).replace(tzinfo=None)


@asynccontextmanager
async def lifespan(app: FastAPI):
    model_path = Path(os.getenv("MODEL_PATH", str(DEFAULT_MODEL_PATH)))
    if not model_path.is_file():
        raise RuntimeError(f"No se encontro el modelo en {model_path}")
    app.state.bundle = load_mlp(model_path)
    app.state.model_path = model_path
    app.state.model_version = _file_sha256(model_path)
    yield


app = FastAPI(
    title="Duracion de viajes en taxis verdes de NYC",
    description="Estima la duracion de un viaje a partir de las zonas de origen y destino y la hora de salida.",
    version="1.0.0",
    lifespan=lifespan,
)

_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_api_key(provided: str | None = Security(_api_key_header)) -> None:
    expected = os.getenv("API_KEY")
    if not expected:
        return
    if provided is None or not secrets.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="API key invalida o ausente.")


@app.get("/health", response_model=HealthResponse)
def health(request: Request) -> HealthResponse:
    state = request.app.state
    return HealthResponse(
        status="ok",
        model_path=str(state.model_path),
        model_version=state.model_version,
        known_zones=len(state.bundle.vocab.zone_ids),
    )


@app.post("/predict", response_model=TripPrediction, dependencies=[Depends(require_api_key)])
def predict(trip: TripRequest, request: Request) -> TripPrediction:
    bundle = request.app.state.bundle
    pickup = _to_nyc_local(trip.pickup_datetime)
    features = pd.DataFrame(
        {
            "PULocationID": [trip.PULocationID],
            "DOLocationID": [trip.DOLocationID],
            "pickup_hour": [pickup.hour],
            "pickup_dayofweek": [pickup.weekday()],
        }
    )
    duration = max(float(predict_mlp(bundle, features)[0]), 0.0)
    known = set(bundle.vocab.zone_ids)
    unseen = sorted({z for z in (trip.PULocationID, trip.DOLocationID) if z not in known})
    return TripPrediction(
        duration_min=round(duration, 2),
        pickup_datetime=pickup,
        eta=pickup + timedelta(minutes=duration),
        unseen_zones=unseen,
        model_version=request.app.state.model_version,
    )
