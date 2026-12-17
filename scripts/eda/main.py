"""Analisis exploratorio: genera las figuras de docs/data/figures y docs/data/data_summary.md.

Uso:
    python scripts/eda/main.py
"""

from pathlib import Path
import sys

import numpy as np
import pandas as pd
from sklearn.feature_selection import mutual_info_regression

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(PROJECT_ROOT / "src"))

from nombre_paquete.database.loader import extract_schema_summary, load_raw_trips
from nombre_paquete.preprocessing.cleaning import (
    MAX_DISTANCE_MI,
    MAX_DURATION_MIN,
    MIN_DURATION_MIN,
    trip_duration_min,
    valid_trip_mask,
)
from nombre_paquete.visualization.eda_plots import generate_eda_figures

LONG_TRIP_BINS = [(MIN_DURATION_MIN, 60), (60, 120), (120, MAX_DURATION_MIN), (MAX_DURATION_MIN, np.inf)]


def num(value, decimals: int = 0) -> str:
    """Formato numerico en espanol: punto de miles y coma decimal."""
    text = f"{value:,.{decimals}f}"
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def md_table(df: pd.DataFrame, decimals: int = 2) -> str:
    """Tabla Markdown con los numeros en formato espanol y alineados a la derecha."""
    out = df.copy()
    numeric = out.select_dtypes("number").columns
    for col in numeric:
        is_int = pd.api.types.is_integer_dtype(out[col]) or (out[col] % 1 == 0).all()
        out[col] = out[col].map(lambda v: num(v, 0 if is_int else decimals))
    align = ["right" if c in numeric else "left" for c in out.columns]
    return out.to_markdown(index=False, colalign=align)


def long_trip_review(df_raw: pd.DataFrame) -> tuple[str, dict]:
    """Revisa en enero los viajes largos antes de fijar el limite superior de duracion."""
    pickup = pd.to_datetime(df_raw["lpep_pickup_datetime"])
    jan = df_raw.loc[(pickup >= "2024-01-01") & (pickup < "2024-02-01")].copy()
    jan["duration_min"] = trip_duration_min(jan)
    rows = []
    for low, high in LONG_TRIP_BINS:
        part = jan[(jan["duration_min"] > low) & (jan["duration_min"] <= high)]
        speed = part["trip_distance"] / (part["duration_min"] / 60.0)
        label = f"Más de {num(low)} min" if np.isinf(high) else f"{num(low)} a {num(high)} min"
        rows.append(
            {
                "Duración": label,
                "Viajes": len(part),
                "% de enero": len(part) / len(jan) * 100,
                "Distancia mediana (mi)": part["trip_distance"].median(),
                "Velocidad mediana (mi/h)": speed.median(),
            }
        )
    over = jan[jan["duration_min"] > MAX_DURATION_MIN]["duration_min"] / 60.0
    facts = {
        "jan_rows": len(jan),
        "over_median_h": over.median(),
        "over_p75_h": over.quantile(0.75),
    }
    return md_table(pd.DataFrame(rows)), facts


def main() -> None:
    raw_dir = PROJECT_ROOT / "data" / "raw"
    clean_path = PROJECT_ROOT / "data" / "processed" / "green_trips_2024_h1_clean.parquet"
    docs_data_dir = PROJECT_ROOT / "docs" / "data"
    figures_dir = docs_data_dir / "figures"
    summary_path = docs_data_dir / "data_summary.md"

    print("1. Cargando datasets crudo y limpio...")
    df_raw = load_raw_trips(raw_dir)
    df_clean = pd.read_parquet(clean_path)

    # Auditoria de calidad en crudo
    raw_dups = int(df_raw.duplicated().sum())
    df_raw["lpep_pickup_datetime"] = pd.to_datetime(df_raw["lpep_pickup_datetime"])
    df_raw["lpep_dropoff_datetime"] = pd.to_datetime(df_raw["lpep_dropoff_datetime"])
    raw_dur = trip_duration_min(df_raw)
    out_date = int(
        ((df_raw["lpep_pickup_datetime"] < "2024-01-01")
         | (df_raw["lpep_pickup_datetime"] >= "2024-07-01")).sum()
    )
    bad_dur = int(((raw_dur <= MIN_DURATION_MIN) | (raw_dur > MAX_DURATION_MIN)).sum())
    bad_dist = int(((df_raw["trip_distance"] <= 0.0) | (df_raw["trip_distance"] > MAX_DISTANCE_MI)).sum())
    bad_zone = int(
        (df_raw["PULocationID"].isin([264, 265]) | df_raw["DOLocationID"].isin([264, 265])).sum()
    )
    raw_dist_max = df_raw["trip_distance"].max()

    schema_raw = extract_schema_summary(df_raw)
    nulls_table = md_table(schema_raw[schema_raw["Nulos"] > 0].rename(columns={"Porcentaje_Nulos": "% nulos"}))
    raw_null_pc = int(df_raw["passenger_count"].isna().sum())
    kept = df_raw.loc[valid_trip_mask(df_raw)]
    imputed_pc = int(kept["passenger_count"].isna().sum())
    imputed_rc = int(kept["RatecodeID"].isna().sum())

    review_table, review = long_trip_review(df_raw)

    # Estadisticas de la variable objetivo
    target = df_clean["duration_min"]
    target_table = md_table(
        pd.DataFrame(
            [
                ("Conteo", num(len(target))),
                ("Media", f"{num(target.mean(), 2)} min"),
                ("Desviación estándar", f"{num(target.std(), 2)} min"),
                ("Mínimo", f"{num(target.min(), 2)} min"),
                ("Percentil 25 (Q1)", f"{num(target.quantile(0.25), 2)} min"),
                ("Mediana (Q2)", f"{num(target.median(), 2)} min"),
                ("Percentil 75 (Q3)", f"{num(target.quantile(0.75), 2)} min"),
                ("Percentil 95", f"{num(target.quantile(0.95), 2)} min"),
                ("Máximo", f"{num(target.max(), 2)} min"),
                ("Asimetría (Skewness)", num(target.skew(), 2)),
            ],
            columns=["Métrica", "Valor"],
        )
    )

    num_features = ["duration_min", "trip_distance", "pickup_hour", "pickup_dayofweek",
                    "is_weekend", "passenger_count"]
    desc_num = md_table(
        df_clean[num_features].describe().T[["count", "mean", "std", "min", "50%", "max"]]
        .reset_index()
        .rename(columns={"index": "Variable", "count": "Conteo", "mean": "Media", "std": "Desv. est.",
                         "min": "Mínimo", "50%": "Mediana", "max": "Máximo"})
    )

    pu_borough_table = md_table(
        df_clean.groupby("PU_Borough")["duration_min"]
        .agg(Viajes="count", Media_min="mean", Mediana_min="median")
        .sort_values("Viajes", ascending=False)
        .reset_index()
    )

    # Patrones temporales observados
    by_hour = df_clean.groupby("pickup_hour")["duration_min"].mean()
    by_day = df_clean.groupby("pickup_dayofweek")["duration_min"].mean()
    by_weekend = df_clean.groupby("is_weekend")["duration_min"].mean()
    peak_hours = by_hour.sort_values(ascending=False).head(3)
    low_hours = by_hour.sort_values().head(3)
    day_names = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]

    # Ranking de variables: Informacion Mutua + Correlacion Spearman
    print("2. Calculando ranking de importancia predictiva...")
    features_for_rank = ["trip_distance", "DOLocationID", "PULocationID", "pickup_hour", "RatecodeID",
                         "pickup_dayofweek", "is_weekend", "VendorID", "passenger_count"]
    sample_mi = df_clean.sample(n=min(50000, len(df_clean)), random_state=42)
    mi_scores = mutual_info_regression(
        sample_mi[features_for_rank],
        sample_mi["duration_min"],
        discrete_features=[False, True, True, True, True, True, True, True, False],
        random_state=42,
    )
    spearman_corr = [
        abs(df_clean[col].corr(df_clean["duration_min"], method="spearman"))
        for col in features_for_rank
    ]
    importance_df = (
        pd.DataFrame(
            {
                "Variable": features_for_rank,
                "Mutual_Information": np.round(mi_scores, 4),
                "Corr_Spearman_Abs": np.round(spearman_corr, 4),
            }
        )
        .sort_values("Mutual_Information", ascending=False)
        .reset_index(drop=True)
    )
    ranking_table = md_table(
        importance_df.rename(columns={"Mutual_Information": "Información mutua",
                                      "Corr_Spearman_Abs": "Spearman (valor absoluto)"}),
        decimals=4,
    )

    print("3. Generando gráficos en docs/data/figures/...")
    fig_paths = generate_eda_figures(df_clean, importance_df, figures_dir)
    mi_january = pd.read_csv(
        PROJECT_ROOT / "docs" / "modeling" / "metrics" / "mutual_information_january.csv"
    ).set_index("variable")["informacion_mutua"]

    retention = len(df_clean) / len(df_raw) * 100
    print(f"4. Escribiendo reporte completo en {summary_path}...")
    report_md = rf"""# Reporte de Datos

Este documento contiene los resultados del análisis exploratorio de datos (EDA) realizado sobre los registros de viajes de taxis verdes (*Green Taxis*) de Nueva York correspondientes al primer semestre de 2024 (enero a junio). Se genera con `scripts/eda/main.py`.

Las estadísticas de este documento son descriptivas y usan los seis meses. Las decisiones que afectan a los modelos (reglas de limpieza, imputación y selección de variables) se tomaron solo con enero, como establece el *project charter*.

---

## Resumen general de los datos

* **Volumen inicial (crudo):** {num(len(df_raw))} observaciones distribuidas en 6 particiones mensuales y 20 variables originales, complementadas con un catálogo de 265 zonas geográficas TLC.
* **Volumen final procesado:** {num(len(df_clean))} observaciones válidas ({num(retention, 2)} % de retención), distribuidas en 13 columnas. Se establece `duration_min` como variable objetivo y se seleccionan cuatro variables de entrada para ambos modelos (`PULocationID`, `DOLocationID`, `pickup_hour` y `pickup_dayofweek`). Las ocho columnas restantes se conservan para procesos de limpieza, análisis exploratorio y partición temporal.
* **Tipología de variables en el dataset limpio:**
  * **Variable objetivo continua (1):** `duration_min`.
  * **Variables numéricas (2):** `trip_distance`, `passenger_count`.
  * **Variables categóricas (6):** `PULocationID` ({df_clean["PULocationID"].nunique()} zonas activas), `DOLocationID` ({df_clean["DOLocationID"].nunique()} zonas activas), `PU_Borough`, `DO_Borough`, `RatecodeID`, `VendorID`.
  * **Variables temporales derivadas (4):** `pickup_hour`, `pickup_dayofweek`, `is_weekend`, `pickup_month`.

### Estadísticas descriptivas globales (dataset limpio)

{desc_num}

---

## Resumen de calidad de los datos

Durante la auditoría sobre los {num(len(df_raw))} registros crudos se identificaron los siguientes hallazgos de calidad:

### 1. Valores faltantes en origen

{nulls_table}

Los faltantes de `store_and_fwd_flag`, `RatecodeID`, `passenger_count`, `payment_type` y `congestion_surcharge` coinciden en los mismos {num(raw_null_pc)} registros.

### 2. Anomalías, valores extremos y duplicados detectados
* **Registros duplicados exactos:** {num(raw_dups)} filas.
* **Errores de reloj del taxímetro (fechas fuera de enero a junio de 2024):** {num(out_date)} registros.
* **Duraciones inválidas o extremas (≤ {num(MIN_DURATION_MIN)} min o > {num(MAX_DURATION_MIN)} min):** {num(bad_dur)} registros.
* **Distancias inconsistentes (≤ 0 o > {num(MAX_DISTANCE_MI)} millas):** {num(bad_dist)} registros. La distancia máxima en crudo es de {num(raw_dist_max, 2)} millas, un valor imposible para un viaje urbano.
* **Zonas desconocidas o fuera de NYC (`PULocationID`/`DOLocationID` en 264 o 265):** {num(bad_zone)} registros.

Un mismo registro puede incumplir varias reglas, por lo que estos conteos no se suman.

### 3. Revisión de duraciones largas en enero

El *project charter* pedía revisar los viajes de más de 60 minutos antes de fijar un límite. La revisión se hizo con los {num(review["jan_rows"])} registros crudos de enero:

{review_table}

* Los viajes de 60 a 180 minutos tienen una distancia mediana de unas 11 millas y velocidades medianas plausibles para tráfico urbano. Son trayectos largos reales (por ejemplo, hacia aeropuertos o entre distritos) y se conservan.
* Los viajes de más de 180 minutos tienen una distancia mediana de pocas millas y una velocidad mediana cercana a cero. Su duración mediana es de {num(review["over_median_h"], 1)} horas y el percentil 75 es de {num(review["over_p75_h"], 1)} horas: corresponden a taxímetros que no se apagaron al terminar el viaje. Por eso el límite superior se fijó en 180 minutos.
* Los viajes de 1 minuto o menos se excluyen porque no corresponden a un trayecto real (incluyen duraciones nulas o negativas).

La misma regla se aplicó después a febrero, marzo y a los meses de monitoreo.

### 4. Acciones tomadas
1. **Exclusión de variables nulas o post-viaje:** Se eliminó `ehail_fee` (100 % nula) y todas las variables financieras o de cierre (`fare_amount`, `total_amount`, `lpep_dropoff_datetime`, etc.) para evitar fuga de información.
2. **Filtrado de integridad física:** Se descartaron {num(len(df_raw) - len(df_clean))} registros ({num(100 - retention, 2)} %) que incumplían los rangos de fecha, duración, distancia o zona válida.
3. **Imputación determinista:** Después del filtrado quedan {num(imputed_pc)} registros sin `passenger_count` y {num(imputed_rc)} sin `RatecodeID`. Se imputaron con la mediana de enero (1 pasajero) y con la tarifa estándar (código 1), respectivamente. Ninguna de las dos variables es entrada de los modelos.

---

## Variable objetivo

La variable objetivo **`duration_min`** representa el tiempo transcurrido en minutos entre `lpep_pickup_datetime` y `lpep_dropoff_datetime`.

{target_table}

* **Interpretación:** La distribución es unimodal con **asimetría positiva (cola larga hacia la derecha)**. La media ({num(target.mean(), 2)} min) supera a la mediana ({num(target.median(), 2)} min) por los trayectos largos hacia aeropuertos o entre distritos. Por eso los modelos se evalúan con **MAE**, menos sensible a la cola larga, junto con **RMSE**.

![Distribución de duration_min]({fig_paths["target"]})

---

## Variables individuales

### 1. Distancia del viaje (`trip_distance`)
* Presenta alta asimetría positiva. En el dataset limpio la mediana es de {num(df_clean["trip_distance"].median(), 2)} millas y el máximo de {num(df_clean["trip_distance"].max(), 2)} millas.
* **Tratamiento de la variable:** La distancia recorrida se utiliza durante la limpieza para identificar registros inconsistentes y en el análisis exploratorio para estudiar su relación con la duración. La transformación `log1p(trip_distance)` permite visualizar su distribución reduciendo el efecto de la asimetría. Tanto `trip_distance` como `RatecodeID` se excluyen de las entradas de los modelos porque sus valores definitivos se conocen al finalizar el viaje (fuga de información o *data leakage*).

![Relación distancia y duración]({fig_paths["distance"]})

### 2. Variables temporales (`pickup_hour`, `pickup_dayofweek`, `is_weekend`)
* **Hora:** las duraciones medias más altas ocurren a las {", ".join(f"{h}:00 ({num(v, 2)} min)" for h, v in peak_hours.items())}, en la tarde laboral. Las más bajas ocurren a las {", ".join(f"{h}:00 ({num(v, 2)} min)" for h, v in low_hours.items())}. La diferencia entre la hora más lenta y la más rápida es de {num(by_hour.max() - by_hour.min(), 2)} minutos.
* **Día de la semana:** la duración media va de {num(by_day.min(), 2)} min ({day_names[by_day.idxmin()]}) a {num(by_day.max(), 2)} min ({day_names[by_day.idxmax()]}). Los fines de semana promedian {num(by_weekend.get(1, np.nan), 2)} min frente a {num(by_weekend.get(0, np.nan), 2)} min entre semana. El efecto individual del día es pequeño frente al de la hora.
* **Transformación aplicada:** codificación cíclica (seno y coseno) de `pickup_hour` y `pickup_dayofweek` en el MLP, para que las 23:00 y las 0:00 queden cerca. La regresión lineal usa *one-hot*.

![Patrones temporales]({fig_paths["temporal"]})

### 3. Variables espaciales (`PULocationID`, `DOLocationID`, `PU_Borough`, `DO_Borough`)
* Alta cardinalidad: {df_clean["PULocationID"].nunique()} zonas de origen y {df_clean["DOLocationID"].nunique()} de destino con viajes. La operación de taxis verdes se concentra en el norte de Manhattan, Queens y Brooklyn.
* **Transformación aplicada:** *embeddings* densos para `PULocationID` y `DOLocationID` en el MLP y *one-hot* en la regresión lineal. Otras opciones para modelos tabulares, como *target encoding* o agrupamiento por frecuencia, no se usaron en este proyecto.

#### Distribución por distrito de origen (`PU_Borough`)

{pu_borough_table}

---

## Ranking de variables

Para cuantificar la capacidad predictiva individual de cada variable (relaciones lineales y no lineales) se calcularon la **información mutua** y la **correlación absoluta de Spearman** respecto a `duration_min`. La información mutua se estimó sobre una muestra aleatoria de 50.000 viajes de los seis meses:

{ranking_table}

![Ranking de variables]({fig_paths["ranking"]})

* **Hallazgo clave:** La distancia recorrida es la variable con mayor información mutua con la duración. Como solo se conoce al terminar el viaje, se excluye del modelamiento. Entre las variables disponibles al abordar, la zona de destino (`DOLocationID`) y la zona de origen (`PULocationID`) tienen la mayor información mutua. Este resultado motiva el uso de *embeddings* para las zonas y de codificación cíclica para las variables temporales.
* **Relación con la selección de variables:** este ranking es descriptivo. La selección de variables para los modelos se recalculó solo con enero (`docs/modeling/metrics/mutual_information_january.csv`, descrita en `docs/modeling/baseline_models.md`). Por eso los valores difieren; por ejemplo, `pickup_dayofweek` obtiene {num(importance_df.set_index("Variable").loc["pickup_dayofweek", "Mutual_Information"], 4)} en esta muestra y {num(mi_january.loc["pickup_dayofweek"], 4)} en enero. El orden de las tres variables principales (destino, origen y hora) es el mismo en ambos cálculos.

---

## Relación entre variables explicativas y variable objetivo

![Matriz de correlación]({fig_paths["correlation"]})

* **Relación distancia–tiempo:** Existe una fuerte correlación monótona positiva entre `trip_distance` y `duration_min` (Spearman de {num(importance_df.set_index("Variable").loc["trip_distance", "Corr_Spearman_Abs"], 2)}). La dispersión vertical crece a medida que aumenta la distancia, lo que refleja la velocidad variable según la hora del día y el corredor vial.
* **Interacción espacio-temporal:** la regresión lineal con *one-hot* suma un efecto por zona y otro por hora, así que no puede representar que la hora afecte distinto a cada ruta. El MLP con *embeddings* sí puede aprender esa interacción; la comparación entre ambos modelos mide cuánto aporta.

---

## Conclusiones clave

1. Se conserva el {num(retention, 2)} % de los registros crudos. Las exclusiones corresponden a fechas fuera de rango, taxímetros sin apagar, distancias imposibles y zonas desconocidas.
2. La duración tiene cola larga a la derecha. Se evalúa con RMSE y MAE, y con el porcentaje de viajes con error de hasta 5 minutos.
3. Las zonas de origen y destino son las variables disponibles al abordar con mayor información sobre la duración. La hora aporta un efecto menor pero claro y el día de la semana un efecto pequeño.
4. La distancia, la tarifa y el tipo de pago se excluyen de las entradas porque se conocen al terminar el viaje.
"""

    summary_path.write_text(report_md, encoding="utf-8")
    print("   -> Reporte docs/data/data_summary.md generado exitosamente.")


if __name__ == "__main__":
    main()
