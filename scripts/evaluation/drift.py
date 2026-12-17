"""Monitoreo de drift con abril, mayo y junio de 2024.

Aplica los modelos finales (entrenados con enero y febrero) a cada mes de marzo a junio y
mide dos cosas:
- desempeno: RMSE, MAE y porcentaje de viajes con error de hasta 5 minutos;
- drift de datos: PSI de cada entrada y de la duracion frente a enero y febrero.

Uso:
    python scripts/evaluation/drift.py
"""

import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(PROJECT_ROOT / "src"))

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from nombre_paquete.evaluation.drift import binned, duration_bins, psi, psi_level
from nombre_paquete.evaluation.metrics import regression_metrics
from nombre_paquete.models.mlp import load_mlp, predict_mlp
from nombre_paquete.preprocessing.features import (
    MODEL_FEATURES,
    TARGET,
    TEST_MONTH,
    TRAIN_MONTH,
    TUNING_MONTH,
    select_month,
)

PROCESSED_PATH = PROJECT_ROOT / "data" / "processed" / "green_trips_2024_h1_clean.parquet"
ARTIFACTS_DIR = PROJECT_ROOT / "artifacts"
METRICS_DIR = PROJECT_ROOT / "docs" / "modeling" / "metrics"
FIGURES_DIR = PROJECT_ROOT / "docs" / "modeling" / "figures"

MONITORED_MONTHS = [TEST_MONTH, 4, 5, 6]
MONTH_NAMES = {3: "marzo", 4: "abril", 5: "mayo", 6: "junio"}
# Se recomienda reentrenar si el RMSE del MLP sube mas de este porcentaje frente a marzo.
RMSE_ALERT_PCT = 10.0


def main() -> None:
    METRICS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_parquet(PROCESSED_PATH)
    reference = pd.concat(
        [select_month(df, TRAIN_MONTH), select_month(df, TUNING_MONTH)], ignore_index=True
    )
    linear = joblib.load(ARTIFACTS_DIR / "linear_baseline.joblib")
    mlp = load_mlp(ARTIFACTS_DIR / "mlp_final.pt")
    edges = duration_bins(reference[TARGET])
    ref_duration_bins = binned(reference[TARGET], edges)

    rows = []
    for month in MONITORED_MONTHS:
        current = select_month(df, month)
        m_lin = regression_metrics(current[TARGET], linear.predict(current[MODEL_FEATURES]))
        m_mlp = regression_metrics(current[TARGET], predict_mlp(mlp, current))
        row = {
            "mes": month,
            "nombre_mes": MONTH_NAMES[month],
            "viajes": m_mlp["n"],
            "duracion_media_min": float(current[TARGET].mean()),
            "rmse_lineal": m_lin["rmse"],
            "rmse_mlp": m_mlp["rmse"],
            "mae_lineal": m_lin["mae"],
            "mae_mlp": m_mlp["mae"],
            "pct_5min_lineal": m_lin["pct_within_5min"],
            "pct_5min_mlp": m_mlp["pct_within_5min"],
            "reduccion_rmse_pct": (m_lin["rmse"] - m_mlp["rmse"]) / m_lin["rmse"] * 100,
            "zonas_no_vistas": int(
                (~current["PULocationID"].isin(mlp.vocab.zone_ids)).sum()
                + (~current["DOLocationID"].isin(mlp.vocab.zone_ids)).sum()
            ),
        }
        for col in MODEL_FEATURES:
            row[f"psi_{col}"] = psi(reference[col], current[col])
        row["psi_duration_min"] = psi(ref_duration_bins, binned(current[TARGET], edges))
        rows.append(row)

    table = pd.DataFrame(rows)
    rmse_march = table.loc[table["mes"] == TEST_MONTH, "rmse_mlp"].iloc[0]
    table["cambio_rmse_mlp_vs_marzo_pct"] = (table["rmse_mlp"] - rmse_march) / rmse_march * 100
    table["alerta_reentrenamiento"] = table["cambio_rmse_mlp_vs_marzo_pct"] > RMSE_ALERT_PCT

    psi_cols = [c for c in table.columns if c.startswith("psi_")]
    summary = {
        "referencia": "enero y febrero de 2024",
        "viajes_referencia": len(reference),
        "umbral_alerta_rmse_pct": RMSE_ALERT_PCT,
        "meses": table.to_dict(orient="records"),
        "nivel_psi": {
            MONTH_NAMES[r["mes"]]: {c: psi_level(r[c]) for c in psi_cols} for r in rows
        },
    }
    table.to_csv(METRICS_DIR / "drift_monthly.csv", index=False)
    with open(METRICS_DIR / "drift_metrics.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False, default=float)

    plot(table, psi_cols)

    print("=== MONITOREO MARZO A JUNIO (referencia: enero y febrero) ===")
    cols = ["nombre_mes", "viajes", "duracion_media_min", "rmse_lineal", "rmse_mlp",
            "reduccion_rmse_pct", "cambio_rmse_mlp_vs_marzo_pct", "alerta_reentrenamiento"]
    print(table[cols].round(3).to_string(index=False))
    print("\nPSI por variable:")
    print(table[["nombre_mes"] + psi_cols].round(4).to_string(index=False))


def plot(table: pd.DataFrame, psi_cols: list[str]) -> None:
    labels = table["nombre_mes"].str.capitalize()
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))

    axes[0].plot(labels, table["rmse_lineal"], marker="o", label="Regresion lineal")
    axes[0].plot(labels, table["rmse_mlp"], marker="o", label="MLP")
    axes[0].set_title("RMSE mensual de los modelos finales")
    axes[0].set_ylabel("RMSE (minutos)")
    axes[0].grid(alpha=0.3)
    axes[0].legend()

    width = 0.8 / len(psi_cols)
    x = range(len(table))
    for i, col in enumerate(psi_cols):
        axes[1].bar([p + i * width for p in x], table[col], width, label=col.removeprefix("psi_"))
    axes[1].axhline(0.10, color="orange", linestyle="--", linewidth=1, label="PSI 0,10")
    axes[1].axhline(0.25, color="red", linestyle="--", linewidth=1, label="PSI 0,25")
    axes[1].set_xticks([p + width * (len(psi_cols) - 1) / 2 for p in x])
    axes[1].set_xticklabels(labels)
    axes[1].set_title("PSI frente a enero y febrero")
    axes[1].set_ylabel("PSI")
    axes[1].legend(fontsize=8)
    axes[1].grid(alpha=0.3, axis="y")

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "01_drift_monitoring.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()
