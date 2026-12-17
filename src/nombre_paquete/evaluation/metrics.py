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


def paired_bootstrap(
    y_true, pred_linear, pred_mlp, n_resamples: int = 1000, seed: int = 42, chunk: int = 100
) -> dict:
    """Intervalos de confianza del 95 % por bootstrap pareado sobre los viajes.

    En cada remuestreo se toman los mismos viajes para ambos modelos, de modo que la
    diferencia entre ellos se mide sobre idéntica muestra.
    """
    y = np.asarray(y_true, dtype="float64")
    err_lin = np.asarray(pred_linear, dtype="float64") - y
    err_mlp = np.asarray(pred_mlp, dtype="float64") - y
    rng = np.random.default_rng(seed)
    n = len(y)
    stats = {k: [] for k in ("rmse_linear", "rmse_mlp", "rmse_reduction_pct",
                             "mae_linear", "mae_mlp", "pct_within_5min_gain")}
    for start in range(0, n_resamples, chunk):
        idx = rng.integers(0, n, size=(min(chunk, n_resamples - start), n))
        el, em = err_lin[idx], err_mlp[idx]
        rmse_l = np.sqrt(np.mean(el**2, axis=1))
        rmse_m = np.sqrt(np.mean(em**2, axis=1))
        stats["rmse_linear"].append(rmse_l)
        stats["rmse_mlp"].append(rmse_m)
        stats["rmse_reduction_pct"].append((rmse_l - rmse_m) / rmse_l * 100)
        stats["mae_linear"].append(np.mean(np.abs(el), axis=1))
        stats["mae_mlp"].append(np.mean(np.abs(em), axis=1))
        stats["pct_within_5min_gain"].append(
            (np.mean(np.abs(em) <= MARGIN_MINUTES, axis=1)
             - np.mean(np.abs(el) <= MARGIN_MINUTES, axis=1)) * 100
        )
    result = {"n_resamples": n_resamples, "seed": seed}
    for key, chunks in stats.items():
        values = np.concatenate(chunks)
        low, high = np.percentile(values, [2.5, 97.5])
        result[key] = {"ci95_low": float(low), "ci95_high": float(high)}
    return result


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
