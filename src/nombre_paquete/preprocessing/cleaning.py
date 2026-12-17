"""Limpieza de los viajes de taxis verdes.

Las reglas se fijaron revisando enero de 2024 y se aplican igual a todos los meses
(ver docs/data/data_summary.md, seccion "Revision de duraciones largas en enero").
"""

import pandas as pd

INVALID_ZONES = {264, 265}
START, END = pd.Timestamp("2024-01-01"), pd.Timestamp("2024-07-01")
MIN_DURATION_MIN, MAX_DURATION_MIN = 1.0, 180.0
MIN_DISTANCE_MI, MAX_DISTANCE_MI = 0.0, 100.0
# Mes cuyos valores observados definen las imputaciones (regla fijada con enero).
REFERENCE_MONTH = 1


def trip_duration_min(df: pd.DataFrame) -> pd.Series:
    """Diferencia en minutos entre la bajada y la subida del pasajero."""
    pickup = pd.to_datetime(df["lpep_pickup_datetime"])
    dropoff = pd.to_datetime(df["lpep_dropoff_datetime"])
    return (dropoff - pickup).dt.total_seconds() / 60.0


def valid_trip_mask(df: pd.DataFrame) -> pd.Series:
    """True para los viajes que cumplen las reglas de fecha, duracion, distancia y zona."""
    pickup = pd.to_datetime(df["lpep_pickup_datetime"])
    duration = trip_duration_min(df)
    return (
        (pickup >= START)
        & (pickup < END)
        & (duration > MIN_DURATION_MIN)
        & (duration <= MAX_DURATION_MIN)
        & (df["trip_distance"] > MIN_DISTANCE_MI)
        & (df["trip_distance"] <= MAX_DISTANCE_MI)
        & df["PULocationID"].notna()
        & df["DOLocationID"].notna()
        & ~df["PULocationID"].isin(INVALID_ZONES)
        & ~df["DOLocationID"].isin(INVALID_ZONES)
    )


def clean_and_enrich_trips(
    df_trips: pd.DataFrame, df_zones: pd.DataFrame
) -> pd.DataFrame:
    """Calcula duration_min, filtra anomalias, enriquece zonas y previene leakage."""
    df = df_trips.copy()
    df["lpep_pickup_datetime"] = pd.to_datetime(df["lpep_pickup_datetime"])
    df["lpep_dropoff_datetime"] = pd.to_datetime(df["lpep_dropoff_datetime"])

    df = df.loc[valid_trip_mask(df)].copy()
    df["duration_min"] = trip_duration_min(df)
    df["PULocationID"] = df["PULocationID"].astype("int32")
    df["DOLocationID"] = df["DOLocationID"].astype("int32")

    # Cruce con catalogo de zonas
    zone_map = df_zones[["LocationID", "Borough"]].drop_duplicates("LocationID")
    df = df.merge(
        zone_map.rename(columns={"LocationID": "PULocationID", "Borough": "PU_Borough"}),
        on="PULocationID",
        how="left",
    ).merge(
        zone_map.rename(columns={"LocationID": "DOLocationID", "Borough": "DO_Borough"}),
        on="DOLocationID",
        how="left",
    )
    df["PU_Borough"] = df["PU_Borough"].fillna("Unknown").astype("string")
    df["DO_Borough"] = df["DO_Borough"].fillna("Unknown").astype("string")

    # Variables temporales
    df["pickup_hour"] = df["lpep_pickup_datetime"].dt.hour.astype("int8")
    df["pickup_dayofweek"] = df["lpep_pickup_datetime"].dt.day_of_week.astype("int8")
    df["is_weekend"] = (df["pickup_dayofweek"] >= 5).astype("int8")
    df["pickup_month"] = df["lpep_pickup_datetime"].dt.month.astype("int8")

    # Imputacion controlada: la mediana se calcula solo con el mes de referencia
    reference = df["pickup_month"] == REFERENCE_MONTH
    passenger_median = df.loc[reference, "passenger_count"].median()
    df["passenger_count"] = df["passenger_count"].fillna(passenger_median).astype("float32")
    df["RatecodeID"] = df["RatecodeID"].fillna(1).astype("int8")
    df["VendorID"] = df["VendorID"].fillna(2).astype("int8")
    df["trip_distance"] = df["trip_distance"].astype("float64")
    df["duration_min"] = df["duration_min"].astype("float64")

    final_columns = [
        "duration_min",
        "PULocationID",
        "DOLocationID",
        "PU_Borough",
        "DO_Borough",
        "trip_distance",
        "pickup_hour",
        "pickup_dayofweek",
        "is_weekend",
        "pickup_month",
        "RatecodeID",
        "VendorID",
        "passenger_count",
    ]
    return df[final_columns].reset_index(drop=True)
