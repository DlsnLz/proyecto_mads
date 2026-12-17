"""Registra en MLflow los experimentos de validacion, la evaluacion final y el monitoreo.

No reentrena: lee los resultados que ya dejaron scripts/training/main.py,
scripts/evaluation/main.py y scripts/evaluation/drift.py en docs/modeling/metrics/.

Runs que crea en el experimento `nyc-green-taxi-duration`:
- validacion_lineal y validacion_mlp_emb{d}_h{a}x{b}: enero -> febrero, con la curva
  de RMSE por epoca para cada configuracion del MLP;
- final_lineal y final_mlp: reentrenados con enero y febrero, evaluados en marzo; el
  run de la linea base guarda el modelo de scikit-learn;
- monitoreo_{mes}: desempeno y PSI de abril a junio.

Uso:
    python scripts/evaluation/log_experiments.py

Variables de entorno:
    MLFLOW_TRACKING_URI  por defecto sqlite:///mlflow.db en la raiz del proyecto.
"""

import json
import os
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(PROJECT_ROOT / "src"))

import joblib
import mlflow
import mlflow.sklearn

METRICS_DIR = PROJECT_ROOT / "docs" / "modeling" / "metrics"
ARTIFACTS_DIR = PROJECT_ROOT / "artifacts"
EXPERIMENT_NAME = "nyc-green-taxi-duration"


def _load(name: str) -> dict:
    return json.loads((METRICS_DIR / name).read_text(encoding="utf-8"))


def _prefixed(metrics: dict, prefix: str) -> dict:
    return {f"{prefix}_{k}": v for k, v in metrics.items() if k != "n"}


def main() -> None:
    tracking_uri = os.getenv("MLFLOW_TRACKING_URI", f"sqlite:///{PROJECT_ROOT / 'mlflow.db'}")
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(EXPERIMENT_NAME)

    validation = _load("validation_metrics.json")
    test = _load("test_metrics.json")
    drift = _load("drift_metrics.json")
    selected = validation["selected_config"]

    with mlflow.start_run(run_name="validacion_lineal"):
        mlflow.set_tags({"etapa": "validacion", "modelo": "regresion_lineal"})
        mlflow.log_params({"codificacion": "one-hot", "entrenamiento": "enero", "validacion": "febrero"})
        mlflow.log_metrics(_prefixed(validation["linear_validation"], "val"))

    for item in validation["mlp_grid"]:
        cfg = item["config"]
        name = f"validacion_mlp_emb{cfg['emb_dim']}_h{'x'.join(map(str, cfg['hidden']))}"
        with mlflow.start_run(run_name=name):
            mlflow.set_tags(
                {"etapa": "validacion", "modelo": "mlp", "seleccionada": str(cfg == selected)}
            )
            mlflow.log_params({**cfg, "hidden": str(cfg["hidden"]), "max_epochs": len(item["val_rmse_history"])})
            for epoch, rmse in enumerate(item["val_rmse_history"], start=1):
                mlflow.log_metric("val_rmse", rmse, step=epoch)
            mlflow.log_metrics(
                {"val_rmse_best": item["val_rmse_at_best_epoch"], "best_epoch": item["best_epoch"]}
            )

    with mlflow.start_run(run_name="final_lineal"):
        mlflow.set_tags({"etapa": "evaluacion", "modelo": "regresion_lineal"})
        mlflow.log_params({"entrenamiento": "enero+febrero", "evaluacion": "marzo"})
        mlflow.log_metrics(_prefixed(test["linear"], "test"))
        mlflow.sklearn.log_model(joblib.load(ARTIFACTS_DIR / "linear_baseline.joblib"), name="model")

    with mlflow.start_run(run_name="final_mlp"):
        mlflow.set_tags({"etapa": "evaluacion", "modelo": "mlp"})
        mlflow.log_params(
            {**selected, "hidden": str(selected["hidden"]), "epochs": validation["selected_epochs"],
             "entrenamiento": "enero+febrero", "evaluacion": "marzo"}
        )
        mlflow.log_metrics(
            {**_prefixed(test["mlp"], "test"),
             "test_rmse_reduction_pct_vs_linear": test["rmse_reduction_pct_mlp_vs_linear"]}
        )
        mlflow.log_artifact(str(ARTIFACTS_DIR / "mlp_final.pt"))
        mlflow.log_artifact(str(METRICS_DIR / "test_route_errors.csv"))

    for month in drift["meses"]:
        if month["mes"] == 3:
            continue
        with mlflow.start_run(run_name=f"monitoreo_{month['nombre_mes']}"):
            mlflow.set_tags({"etapa": "monitoreo", "mes": month["nombre_mes"]})
            mlflow.log_param("referencia", drift["referencia"])
            mlflow.log_metrics(
                {k: float(v) for k, v in month.items()
                 if isinstance(v, (int, float)) and not isinstance(v, bool) and k != "mes"}
            )
            mlflow.set_tag("alerta_reentrenamiento", str(month["alerta_reentrenamiento"]))

    print(f"Experimentos registrados en {tracking_uri} ({EXPERIMENT_NAME})")


if __name__ == "__main__":
    main()
