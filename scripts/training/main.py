import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(PROJECT_ROOT / "src"))

import joblib
import pandas as pd

from nombre_paquete.models.mlp import MLPConfig, save_mlp
from nombre_paquete.preprocessing.features import (
    mutual_information_ranking,
    select_month,
    TRAIN_MONTH,
)
from nombre_paquete.training.protocol import fit_final_models, run_validation

SEED = 42
MAX_EPOCHS = 30
MLP_GRID = [
    MLPConfig(emb_dim=emb, hidden=hidden, seed=SEED)
    for emb in (8, 16)
    for hidden in ((64, 32), (128, 64))
]

PROCESSED_PATH = PROJECT_ROOT / "data" / "processed" / "green_trips_2024_h1_clean.parquet"
ARTIFACTS_DIR = PROJECT_ROOT / "artifacts"
METRICS_DIR = PROJECT_ROOT / "docs" / "modeling" / "metrics"


def main() -> None:
    METRICS_DIR.mkdir(parents=True, exist_ok=True)
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_parquet(PROCESSED_PATH)

    print("=== SELECCION DE CARACTERISTICAS (informacion mutua, solo enero) ===")
    ranking = mutual_information_ranking(select_month(df, TRAIN_MONTH))
    ranking.to_csv(METRICS_DIR / "mutual_information_january.csv", index=False)
    print(ranking.to_string(index=False))

    print("\n=== VALIDACION: entrenar enero, ajustar en febrero ===")
    validation = run_validation(df, MLP_GRID, MAX_EPOCHS)
    with open(METRICS_DIR / "validation_metrics.json", "w", encoding="utf-8") as f:
        json.dump(validation, f, indent=2, ensure_ascii=False)
    print(json.dumps(validation["linear_validation"], indent=2))
    for item in validation["mlp_grid"]:
        print(item["config"]["emb_dim"], item["config"]["hidden"],
              "mejor epoca:", item["best_epoch"],
              "RMSE val:", round(item["val_rmse_at_best_epoch"], 3))
    print("Configuracion seleccionada:", validation["selected_config"],
          "epocas:", validation["selected_epochs"])

    print("\n=== REENTRENAMIENTO: enero + febrero ===")
    selected = MLPConfig(**validation["selected_config"])
    linear, mlp = fit_final_models(df, selected, validation["selected_epochs"])
    joblib.dump(linear, ARTIFACTS_DIR / "linear_baseline.joblib")
    save_mlp(mlp, ARTIFACTS_DIR / "mlp_final.pt")
    print(f"Modelos guardados en: {ARTIFACTS_DIR}")


if __name__ == "__main__":
    main()
