"""Metricas de evaluacion de la duracion estimada, en minutos."""

import numpy as np
import pandas as pd

from nombre_paquete.preprocessing.features import TARGET

MARGIN_MINUTES = 5.0


def regression_metrics(y_true, y_pred) -> dict:
    y_true = np.asarray(y_true, dtype="float64")
    error = np.asarray(y_pred, dtype="float64") - y_true
    abs_error = np.abs(error)
    return {
        "n": int(len(error)),
        "rmse": float(np.sqrt(np.mean(error**2))),
        "mae": float(np.mean(abs_error)),
        "pct_within_5min": float(np.mean(abs_error <= MARGIN_MINUTES) * 100),
    }


def route_comparison(
    df: pd.DataFrame, pred_linear: np.ndarray, pred_mlp: np.ndarray, min_trips: int = 30
) -> pd.DataFrame:
    """Compara ambos modelos por ruta (origen, destino) con al menos `min_trips` viajes."""
    d = df[["PULocationID", "DOLocationID", TARGET]].copy()
    d["ae_linear"] = np.abs(pred_linear - d[TARGET])
    d["ae_mlp"] = np.abs(pred_mlp - d[TARGET])
    d["se_linear"] = (pred_linear - d[TARGET]) ** 2
    d["se_mlp"] = (pred_mlp - d[TARGET]) ** 2

    grouped = d.groupby(["PULocationID", "DOLocationID"]).agg(
        viajes=(TARGET, "size"),
        duracion_media_min=(TARGET, "mean"),
        mae_lineal=("ae_linear", "mean"),
        mae_mlp=("ae_mlp", "mean"),
        mse_lineal=("se_linear", "mean"),
        mse_mlp=("se_mlp", "mean"),
    )
    grouped["rmse_lineal"] = np.sqrt(grouped.pop("mse_lineal"))
    grouped["rmse_mlp"] = np.sqrt(grouped.pop("mse_mlp"))
    grouped = grouped[grouped["viajes"] >= min_trips]
    return grouped.sort_values("viajes", ascending=False).reset_index()
