import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(PROJECT_ROOT / "src"))

import joblib
import pandas as pd

from nombre_paquete.evaluation.metrics import paired_bootstrap, regression_metrics, route_comparison
from nombre_paquete.models.mlp import load_mlp, predict_mlp
from nombre_paquete.preprocessing.features import (
    MODEL_FEATURES,
    TARGET,
    TEST_MONTH,
    select_month,
)

PROCESSED_PATH = PROJECT_ROOT / "data" / "processed" / "green_trips_2024_h1_clean.parquet"
ARTIFACTS_DIR = PROJECT_ROOT / "artifacts"
METRICS_DIR = PROJECT_ROOT / "docs" / "modeling" / "metrics"
MIN_TRIPS_PER_ROUTE = 30


def main() -> None:
    METRICS_DIR.mkdir(parents=True, exist_ok=True)
    test = select_month(pd.read_parquet(PROCESSED_PATH), TEST_MONTH)

    linear = joblib.load(ARTIFACTS_DIR / "linear_baseline.joblib")
    mlp = load_mlp(ARTIFACTS_DIR / "mlp_final.pt")

    pred_linear = linear.predict(test[MODEL_FEATURES])
    pred_mlp = predict_mlp(mlp, test)

    metrics = {
        "linear": regression_metrics(test[TARGET], pred_linear),
        "mlp": regression_metrics(test[TARGET], pred_mlp),
    }
    rmse_lin, rmse_mlp = metrics["linear"]["rmse"], metrics["mlp"]["rmse"]
    metrics["rmse_reduction_pct_mlp_vs_linear"] = (rmse_lin - rmse_mlp) / rmse_lin * 100
    metrics["zones_unseen_in_training"] = int(
        (~test["PULocationID"].isin(mlp.vocab.zone_ids)).sum()
        + (~test["DOLocationID"].isin(mlp.vocab.zone_ids)).sum()
    )
    metrics["bootstrap"] = paired_bootstrap(test[TARGET], pred_linear, pred_mlp)

    routes = route_comparison(test, pred_linear, pred_mlp, MIN_TRIPS_PER_ROUTE)
    routes.to_csv(METRICS_DIR / "test_route_errors.csv", index=False)
    with open(METRICS_DIR / "test_metrics.json", "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2, ensure_ascii=False)

    print("=== EVALUACION EN MARZO ===")
    print(json.dumps(metrics, indent=2, ensure_ascii=False))
    print(f"\nRutas con >= {MIN_TRIPS_PER_ROUTE} viajes: {len(routes)} "
          f"({routes['viajes'].sum():,} viajes, "
          f"{routes['viajes'].sum() / len(test) * 100:.2f}% de marzo)")
    print(routes.head(10).round(2).to_string(index=False))


if __name__ == "__main__":
    main()
