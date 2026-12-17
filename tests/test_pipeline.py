"""Pruebas unitarias de limpieza, variables, metricas y drift.

Usan datos sinteticos pequenos, asi que no necesitan DVC ni red.
"""

import numpy as np
import pandas as pd
import pytest

from nombre_paquete.evaluation.drift import psi, psi_level
from nombre_paquete.evaluation.metrics import paired_bootstrap, regression_metrics
from nombre_paquete.preprocessing.cleaning import clean_and_enrich_trips
from nombre_paquete.preprocessing.features import ZoneVocabulary, cyclic_time_features

ZONES = pd.DataFrame(
    {"LocationID": [1, 2, 3], "Borough": ["Manhattan", "Queens", "Brooklyn"],
     "Zone": ["a", "b", "c"], "service_zone": ["x", "y", "z"]}
)


def _trip(pickup: str, minutes: float, distance: float = 2.0, pu: int = 1, do: int = 2,
          passengers=1.0, ratecode=1.0) -> dict:
    start = pd.Timestamp(pickup)
    return {
        "VendorID": 2,
        "lpep_pickup_datetime": start,
        "lpep_dropoff_datetime": start + pd.Timedelta(minutes=minutes),
        "PULocationID": pu,
        "DOLocationID": do,
        "trip_distance": distance,
        "passenger_count": passengers,
        "RatecodeID": ratecode,
    }


def test_limpieza_aplica_las_reglas_documentadas():
    raw = pd.DataFrame(
        [
            _trip("2024-01-10 08:00", 15),                 # valido
            _trip("2024-01-10 08:00", 0.5),                # <= 1 min
            _trip("2024-01-10 08:00", 181),                # > 180 min
            _trip("2024-01-10 08:00", 180),                # limite incluido
            _trip("2024-01-10 08:00", 10, distance=0),     # distancia nula
            _trip("2024-01-10 08:00", 10, distance=150),   # distancia > 100
            _trip("2024-01-10 08:00", 10, pu=264),         # zona desconocida
            _trip("2023-12-31 23:00", 10),                 # fuera de rango
            _trip("2024-07-01 00:00", 10),                 # fuera de rango
        ]
    )
    clean = clean_and_enrich_trips(raw, ZONES)
    assert len(clean) == 2
    assert clean["duration_min"].tolist() == pytest.approx([15.0, 180.0])


def test_limpieza_crea_variables_y_descarta_columnas_post_viaje():
    clean = clean_and_enrich_trips(pd.DataFrame([_trip("2024-03-16 23:30", 20, pu=1, do=3)]), ZONES)
    row = clean.iloc[0]
    assert (row["pickup_hour"], row["pickup_dayofweek"], row["is_weekend"], row["pickup_month"]) == (23, 5, 1, 3)
    assert (row["PU_Borough"], row["DO_Borough"]) == ("Manhattan", "Brooklyn")
    assert "lpep_dropoff_datetime" not in clean.columns
    assert "fare_amount" not in clean.columns


def test_imputacion_usa_la_mediana_de_enero():
    raw = pd.DataFrame(
        [
            _trip("2024-01-05 10:00", 10, passengers=2.0),
            _trip("2024-01-06 10:00", 10, passengers=2.0),
            _trip("2024-02-05 10:00", 10, passengers=6.0),
            _trip("2024-02-06 10:00", 10, passengers=6.0),
            _trip("2024-02-07 10:00", 10, passengers=6.0),
            _trip("2024-02-08 10:00", 10, passengers=np.nan, ratecode=np.nan),
        ]
    )
    clean = clean_and_enrich_trips(raw, ZONES)
    assert clean["passenger_count"].iloc[-1] == 2.0
    assert clean["RatecodeID"].iloc[-1] == 1


def test_vocabulario_reserva_cero_para_zonas_no_vistas():
    vocab = ZoneVocabulary([10, 5, 10, 7])
    assert vocab.size == 4
    assert vocab.encode(pd.Series([5, 7, 10, 99])).tolist() == [1, 2, 3, 0]


def test_codificacion_ciclica_acerca_23_y_0_horas():
    feats = cyclic_time_features(np.array([23, 0, 12]), np.array([0, 0, 0]))
    dist_23_0 = np.linalg.norm(feats[0, :2] - feats[1, :2])
    dist_0_12 = np.linalg.norm(feats[1, :2] - feats[2, :2])
    assert dist_23_0 < dist_0_12
    assert feats.shape == (3, 4)


def test_metricas_de_regresion():
    m = regression_metrics([10, 10, 10, 10], [10, 14, 16, 4])
    assert m["mae"] == pytest.approx(4.0)
    assert m["rmse"] == pytest.approx(np.sqrt((0 + 16 + 36 + 36) / 4))
    assert m["pct_within_5min"] == pytest.approx(50.0)


def test_bootstrap_detecta_un_modelo_mejor():
    rng = np.random.default_rng(0)
    y = rng.uniform(5, 30, 2000)
    good = y + rng.normal(0, 1, y.size)
    bad = y + rng.normal(0, 4, y.size)
    ci = paired_bootstrap(y, bad, good, n_resamples=200)
    assert ci["rmse_reduction_pct"]["ci95_low"] > 0
    assert ci["rmse_mlp"]["ci95_high"] < ci["rmse_linear"]["ci95_low"]


def test_psi_cero_si_no_cambia_y_alto_si_cambia():
    ref = pd.Series([1, 2, 3, 4] * 250)
    assert psi(ref, ref) == pytest.approx(0.0)
    shifted = pd.Series([1] * 900 + [2] * 100)
    assert psi_level(psi(ref, shifted)) == "alto"
