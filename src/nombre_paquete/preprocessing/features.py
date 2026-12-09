"""Extraccion y codificacion de caracteristicas para el modelo de duracion de viajes.

Solo se usan variables disponibles al momento de abordar el taxi: zona de origen,
zona de destino, hora y dia de la semana. Ver docs/modeling/baseline_models.md.
"""

import numpy as np
import pandas as pd
from sklearn.feature_selection import mutual_info_regression

TARGET = "duration_min"
MONTH_COLUMN = "pickup_month"

ZONE_FEATURES = ["PULocationID", "DOLocationID"]
TIME_FEATURES = ["pickup_hour", "pickup_dayofweek"]
MODEL_FEATURES = ZONE_FEATURES + TIME_FEATURES

# Candidatas disponibles al abordar. Se usan solo para el analisis de informacion mutua.
BOARDING_CANDIDATES = MODEL_FEATURES + ["VendorID", "passenger_count", "is_weekend"]

TRAIN_MONTH = 1  # enero: entrenamiento
TUNING_MONTH = 2  # febrero: validacion y seleccion de configuraciones
TEST_MONTH = 3  # marzo: evaluacion final


def select_month(df: pd.DataFrame, month: int) -> pd.DataFrame:
    """Devuelve los viajes cuyo mes de inicio coincide con `month`."""
    return df.loc[df[MONTH_COLUMN] == month].reset_index(drop=True)


def mutual_information_ranking(
    df_train: pd.DataFrame,
    candidates: list[str] = BOARDING_CANDIDATES,
    random_state: int = 42,
) -> pd.DataFrame:
    """Calcula la informacion mutua entre cada candidata y la duracion, sobre datos de entrenamiento."""
    mi = mutual_info_regression(
        df_train[candidates].to_numpy(dtype="float64"),
        df_train[TARGET].to_numpy(),
        discrete_features=True,
        random_state=random_state,
    )
    ranking = pd.DataFrame({"variable": candidates, "informacion_mutua": mi})
    return ranking.sort_values("informacion_mutua", ascending=False).reset_index(drop=True)


class ZoneVocabulary:
    """Asigna un indice entero a cada zona TLC vista en entrenamiento.

    El indice 0 queda reservado para zonas no vistas en entrenamiento.
    """

    def __init__(self, zone_ids) -> None:
        self.zone_ids = sorted({int(z) for z in zone_ids})
        self._index = {zone: i for i, zone in enumerate(self.zone_ids, start=1)}

    @property
    def size(self) -> int:
        return len(self.zone_ids) + 1

    def encode(self, zones: pd.Series) -> np.ndarray:
        return zones.astype("int64").map(self._index).fillna(0).astype("int64").to_numpy()


def cyclic_time_features(hour: np.ndarray, dayofweek: np.ndarray) -> np.ndarray:
    """Codifica hora (periodo 24) y dia de la semana (periodo 7) como seno y coseno."""
    hour_angle = 2 * np.pi * np.asarray(hour, dtype="float64") / 24.0
    day_angle = 2 * np.pi * np.asarray(dayofweek, dtype="float64") / 7.0
    return np.column_stack(
        [np.sin(hour_angle), np.cos(hour_angle), np.sin(day_angle), np.cos(day_angle)]
    ).astype("float32")
