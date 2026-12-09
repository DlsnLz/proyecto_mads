"""Protocolo temporal: entrenar con enero, ajustar con febrero, evaluar con marzo."""

from __future__ import annotations

from dataclasses import asdict

import pandas as pd

from nombre_paquete.models.baseline import build_linear_baseline
from nombre_paquete.models.mlp import MLPConfig, fit_mlp
from nombre_paquete.preprocessing.features import (
    MODEL_FEATURES,
    TARGET,
    TRAIN_MONTH,
    TUNING_MONTH,
    select_month,
)
from nombre_paquete.evaluation.metrics import regression_metrics


def run_validation(df: pd.DataFrame, grid: list[MLPConfig], max_epochs: int) -> dict:
    """Entrena con enero y mide en febrero la linea base y cada configuracion del MLP."""
    train = select_month(df, TRAIN_MONTH)
    val = select_month(df, TUNING_MONTH)

    linear = build_linear_baseline().fit(train[MODEL_FEATURES], train[TARGET])
    linear_val = regression_metrics(val[TARGET], linear.predict(val[MODEL_FEATURES]))

    grid_results = []
    for config in grid:
        bundle = fit_mlp(train, config, max_epochs, df_val=val)
        best_epoch = int(min(range(len(bundle.val_rmse_history)), key=bundle.val_rmse_history.__getitem__)) + 1
        grid_results.append(
            {
                "config": asdict(config),
                "best_epoch": best_epoch,
                "val_rmse_at_best_epoch": bundle.val_rmse_history[best_epoch - 1],
                "val_rmse_history": bundle.val_rmse_history,
            }
        )

    best = min(grid_results, key=lambda r: r["val_rmse_at_best_epoch"])
    return {
        "linear_validation": linear_val,
        "mlp_grid": grid_results,
        "selected_config": best["config"],
        "selected_epochs": best["best_epoch"],
        "train_rows": len(train),
        "validation_rows": len(val),
    }


def fit_final_models(df: pd.DataFrame, config: MLPConfig, epochs: int):
    """Reentrena ambos modelos con enero y febrero, usando la configuracion ya elegida."""
    trainval = pd.concat(
        [select_month(df, TRAIN_MONTH), select_month(df, TUNING_MONTH)], ignore_index=True
    )
    linear = build_linear_baseline().fit(trainval[MODEL_FEATURES], trainval[TARGET])
    mlp = fit_mlp(trainval, config, epochs)
    return linear, mlp
