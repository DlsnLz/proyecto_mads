"""Registra el MLP final en el Model Registry de MLflow.

Empaqueta artifacts/mlp_final.pt como modelo pyfunc, registra sus parametros y las
metricas de marzo ya calculadas en docs/modeling/metrics/test_metrics.json.

Uso:
    python scripts/deployment/register_model.py

Variables de entorno:
    MLFLOW_TRACKING_URI  servidor de MLflow (por ejemplo, la URL publica de ngrok).
                         Por defecto sqlite:///mlflow.db en la raiz del proyecto.
"""

import json
import os
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(PROJECT_ROOT / "src"))

import mlflow
import pandas as pd

from nombre_paquete.models.mlp import load_mlp

MODEL_PATH = PROJECT_ROOT / "artifacts" / "mlp_final.pt"
TEST_METRICS_PATH = PROJECT_ROOT / "docs" / "modeling" / "metrics" / "test_metrics.json"
EXPERIMENT_NAME = "nyc-green-taxi-duration"
REGISTERED_MODEL_NAME = "nyc-green-taxi-duration-mlp"


class TripDurationModel(mlflow.pyfunc.PythonModel):
    """Recibe PULocationID, DOLocationID, pickup_hour y pickup_dayofweek; devuelve minutos."""

    def load_context(self, context):
        from nombre_paquete.models.mlp import load_mlp

        self.bundle = load_mlp(Path(context.artifacts["checkpoint"]))

    def predict(self, context, model_input: pd.DataFrame, params=None):
        from nombre_paquete.models.mlp import predict_mlp

        return predict_mlp(self.bundle, model_input)


def main() -> None:
    tracking_uri = os.getenv("MLFLOW_TRACKING_URI", f"sqlite:///{PROJECT_ROOT / 'mlflow.db'}")
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(EXPERIMENT_NAME)

    bundle = load_mlp(MODEL_PATH)
    test_metrics = json.loads(TEST_METRICS_PATH.read_text(encoding="utf-8"))
    example = pd.DataFrame(
        {"PULocationID": [74], "DOLocationID": [75], "pickup_hour": [8], "pickup_dayofweek": [4]}
    )

    with mlflow.start_run(run_name="mlp_final_deployment") as run:
        mlflow.log_params({**vars(bundle.config), "known_zones": len(bundle.vocab.zone_ids)})
        mlflow.log_metrics(
            {
                "test_rmse": test_metrics["mlp"]["rmse"],
                "test_mae": test_metrics["mlp"]["mae"],
                "test_pct_within_5min": test_metrics["mlp"]["pct_within_5min"],
                "test_rmse_reduction_pct_vs_linear": test_metrics["rmse_reduction_pct_mlp_vs_linear"],
            }
        )
        mlflow.pyfunc.log_model(
            name="model",
            python_model=TripDurationModel(),
            artifacts={"checkpoint": str(MODEL_PATH)},
            code_paths=[str(PROJECT_ROOT / "src" / "nombre_paquete")],
            input_example=example,
            registered_model_name=REGISTERED_MODEL_NAME,
        )
        print(f"Tracking URI: {tracking_uri}")
        print(f"Run: {run.info.run_id}")
        print(f"Modelo registrado como '{REGISTERED_MODEL_NAME}'")


if __name__ == "__main__":
    main()
