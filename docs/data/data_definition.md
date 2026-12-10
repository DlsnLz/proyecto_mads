# Definición de los datos

## Origen de los datos

* **Fuente primaria:** New York City Taxi and Limousine Commission (NYC TLC) — *TLC Trip Record Data* (registros públicos de viajes de taxis verdes / *Street-Hail Livery - SHL*).
* **Portal oficial de obtención:** [NYC TLC Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page), complementado con el catálogo geográfico oficial *Taxi Zone Lookup Table*.
* **Cobertura temporal:** Primer semestre de 2024 (**enero a junio de 2024**, 6 particiones mensuales) con un volumen total de **339,807 registros crudos** y **265 zonas geográficas** catalogadas.
* **Método de obtención y versionamiento:** Los archivos originales en formato columna binario (`.parquet`) y el catálogo de zonas (`.csv`) fueron descargados desde el portal oficial de la TLC y registrados mediante **DVC (Data Version Control)** utilizando un almacenamiento remoto en **Google Drive**, garantizando reproducibilidad sin almacenar archivos pesados directamente en Git.

---

## Especificación de los scripts para la carga de datos

La ingesta, validación de esquema, limpieza inicial y generación del dataset consolidado se gestionan estrictamente mediante la estructura modular del repositorio:

* **`scripts/data_acquisition/main.py`**: Script orquestador encargado de verificar la disponibilidad de los insumos descargados mediante `dvc pull` en `data/raw/` y auditar el esquema físico, tipos de datos y conteo de nulos de los 6 archivos mensuales.
* **`scripts/preprocessing/main.py`**: Script encargado de ejecutar la limpieza, cálculo de la variable objetivo (`duration_min`), filtrado de anomalías, enriquecimiento geográfico y exportación del conjunto procesado en `data/processed/` (**315,128 registros válidos**, `92.74%` de retención).
* **`src/nombre_paquete/database/loader.py`**: Módulo reutilizable con funciones para carga eficiente de archivos `.parquet`, lectura del catálogo `taxi_zone_lookup.csv` y extracción de metadatos de esquema.
* **`src/nombre_paquete/preprocessing/cleaning.py`**: Módulo que implementa las reglas deterministas de filtrado, imputación controlada y prevención de *data leakage*.

---

## Referencias a rutas o bases de datos origen y destino

El flujo de datos sigue una arquitectura local respaldada por control de versiones de datos (DVC):

* **Almacenamiento remoto (DVC Remote):** Carpeta institucional en Google Drive vinculada en `.dvc/config` y rastreada por `data/raw.dvc`.
* **Ruta de origen local:** `data/raw/`
* **Ruta de destino local:** `data/processed/`

### Rutas de origen de datos

#### 1. Ubicación de los archivos de origen
Todos los insumos crudos residen en el directorio `data/raw/` (gestionado por DVC):
* `data/raw/green_tripdata_2024-01.parquet`
* `data/raw/green_tripdata_2024-02.parquet`
* `data/raw/green_tripdata_2024-03.parquet`
* `data/raw/green_tripdata_2024-04.parquet`
* `data/raw/green_tripdata_2024-05.parquet`
* `data/raw/green_tripdata_2024-06.parquet`
* `data/raw/taxi_zone_lookup.csv`

#### 2. Estructura de los archivos de origen

**A. Registros de viajes (`green_tripdata_2024-01.parquet` a `green_tripdata_2024-06.parquet`)**

El conjunto de datos original contiene 339.807 registros distribuidos en 20 columnas, correspondientes a los viajes realizados durante el primer semestre de 2024.

| Columna | Tipo de dato | Nulos (%) | Descripción |
|---|---|---:|---|
| `VendorID` | `int32` | 0.00% | Identificador del proveedor tecnológico LPEP. |
| `lpep_pickup_datetime` | `datetime64[us]` | 0.00% | Fecha y hora de inicio del viaje. |
| `lpep_dropoff_datetime` | `datetime64[us]` | 0.00% | Fecha y hora de finalización del viaje. |
| `store_and_fwd_flag` | `str` | 4.18% | Indicador de almacenamiento temporal del registro. |
| `RatecodeID` | `float64` | 4.18% | Código de tarifa vigente al finalizar el viaje. |
| `PULocationID` | `int32` | 0.00% | Identificador de la zona de origen. |
| `DOLocationID` | `int32` | 0.00% | Identificador de la zona de destino. |
| `passenger_count` | `float64` | 4.18% | Número de pasajeros reportado. |
| `trip_distance` | `float64` | 0.00% | Distancia efectivamente recorrida en millas. |
| `fare_amount` | `float64` | 0.00% | Tarifa base del servicio en USD. |
| `extra` | `float64` | 0.00% | Recargos adicionales aplicados. |
| `mta_tax` | `float64` | 0.00% | Impuesto correspondiente a la MTA. |
| `tip_amount` | `float64` | 0.00% | Propina registrada mediante pagos con tarjeta. |
| `tolls_amount` | `float64` | 0.00% | Valor de los peajes pagados. |
| `ehail_fee` | `float64` | 100.00% | Cargo asociado a solicitudes electrónicas. |
| `improvement_surcharge` | `float64` | 0.00% | Recargo por mejoras del servicio. |
| `total_amount` | `float64` | 0.00% | Valor total cobrado al pasajero. |
| `payment_type` | `float64` | 4.18% | Código del método de pago. |
| `trip_type` | `float64` | 4.20% | Tipo de solicitud del servicio. |
| `congestion_surcharge` | `float64` | 4.18% | Recargo asociado a la congestión vehicular. |

**B. Catálogo de zonas (`taxi_zone_lookup.csv`) — 265 filas × 4 columnas:**

| Columna | Tipo de dato | Descripción breve |
| :--- | :--- | :--- |
| `LocationID` | `int64` | Llave primaria de la zona TLC (`1` a `265`), enlazable con `PULocationID` y `DOLocationID`. |
| `Borough` | `string` | Distrito (*borough*) de NYC (`Manhattan`, `Brooklyn`, `Queens`, `Bronx`, `Staten Island`, `EWR`). |
| `Zone` | `string` | Nombre específico del barrio o zona operativa TLC. |
| `service_zone` | `string` | Categoría de zona de servicio (`Yellow Zone`, `Boro Zone`, `Airports`, `EWR`). |


| Columna | Tipo de dato | Uso en el proyecto | Descripción |
|---|---|---|---|
| `duration_min` | `float64` | Variable objetivo | Duración observada del viaje en minutos. |
| `PULocationID` | `int32` | Entrada del modelo | Zona TLC de origen, tratada como categoría. |
| `DOLocationID` | `int32` | Entrada del modelo | Zona TLC de destino, bajo el supuesto indicado arriba. |
| `PU_Borough` | `string` | Análisis exploratorio | Distrito de origen. |
| `DO_Borough` | `string` | Análisis exploratorio | Distrito de destino. |
| `trip_distance` | `float64` | Limpieza y análisis exploratorio | Millas efectivamente recorridas según el taxímetro. Se usan para filtrar distancias inconsistentes y estudiar su relación con la duración. |
| `pickup_hour` | `int8` | Entrada del modelo | Hora de inicio del viaje, de 0 a 23. |
| `pickup_dayofweek` | `int8` | Entrada del modelo | Día de inicio del viaje, de 0 (lunes) a 6 (domingo). |
| `is_weekend` | `int8` | Análisis exploratorio | Indicador de sábado o domingo derivado del día de la semana. |
| `pickup_month` | `int8` | Partición temporal | Mes de inicio usado para separar los periodos de entrenamiento, validación y evaluación. |
| `RatecodeID` | `int8` | Análisis exploratorio | Código de tarifa final del viaje. |
| `VendorID` | `int8` | Análisis exploratorio | Identificador del proveedor del sistema de registro. |
| `passenger_count` | `float32` | Análisis exploratorio | Número de pasajeros reportado, con imputación por mediana. |

#### 3. Procedimientos de transformación y limpieza en origen
1. **Unificación temporal:** Concatenación vertical de las 6 tablas mensuales y filtrado al intervalo `2024-01-01 00:00:00 <= lpep_pickup_datetime < 2024-07-01 00:00:00`.
2. **Cálculo de la variable objetivo (`duration_min`):**
   `duration_min = (lpep_dropoff_datetime - lpep_pickup_datetime)` expresado en minutos.
3. **Filtrado de calidad e integridad (reteniendo 315,128 de 339,807 registros — 92.74%):**
   * Exclusión de viajes con duración no válida o extrema (`duration_min <= 1` o `duration_min > 180`).
   * Exclusión de distancias inconsistentes (`trip_distance <= 0` o `trip_distance > 100` millas).
   * Exclusión de códigos de zona nulos o fuera del catálogo válido (`PULocationID` o `DOLocationID` nulos o en `{264, 265}`).
4. **Prevención de fuga de información (*Data Leakage*):** Descarte de variables post-viaje (`lpep_dropoff_datetime`, `fare_amount`, `extra`, `mta_tax`, `tip_amount`, `tolls_amount`, `improvement_surcharge`, `total_amount`, `payment_type`, `congestion_surcharge`, `ehail_fee`).

---

### Base de datos de destino

#### 1. Ubicación de destino
La salida consolidada y limpia se almacena como archivo columnar en:
* **Archivo maestro limpio:** `data/processed/green_trips_2024_h1_clean.parquet` (`315,128` filas × `13` columnas).

#### 2. Estructura de la tabla de destino (`green_trips_2024_h1_clean.parquet`)


| Columna | Tipo de dato | Uso en el proyecto | Descripción |
|---|---|---|---|
| `duration_min` | `float64` | Variable objetivo | Duración observada del viaje en minutos. |
| `PULocationID` | `int32` | Entrada del modelo | Zona TLC de origen, tratada como categoría. |
| `DOLocationID` | `int32` | Entrada del modelo | Zona TLC de destino, bajo el supuesto indicado arriba. |
| `PU_Borough` | `string` | Análisis exploratorio | Distrito de origen. |
| `DO_Borough` | `string` | Análisis exploratorio | Distrito de destino. |
| `trip_distance` | `float64` | Limpieza y análisis exploratorio | Millas efectivamente recorridas según el taxímetro. Se usan para filtrar distancias inconsistentes y estudiar su relación con la duración. |
| `pickup_hour` | `int8` | Entrada del modelo | Hora de inicio del viaje, de 0 a 23. |
| `pickup_dayofweek` | `int8` | Entrada del modelo | Día de inicio del viaje, de 0 (lunes) a 6 (domingo). |
| `is_weekend` | `int8` | Análisis exploratorio | Indicador de sábado o domingo derivado del día de la semana. |
| `pickup_month` | `int8` | Partición temporal | Mes de inicio usado para separar los periodos de entrenamiento, validación y evaluación. |
| `RatecodeID` | `int8` | Análisis exploratorio | Código de tarifa final del viaje. |
| `VendorID` | `int8` | Análisis exploratorio | Identificador del proveedor del sistema de registro. |
| `passenger_count` | `float32` | Análisis exploratorio | Número de pasajeros reportado, con imputación por mediana. |


#### 3. Procedimientos de carga y transformación en destino
1. **Enriquecimiento geográfico:** Unión (*left join*) de `PULocationID` y `DOLocationID` contra `taxi_zone_lookup.csv` para anexar `PU_Borough` y `DO_Borough`.
2. **Ingeniería de características temporales:** Extracción de `pickup_hour`, `pickup_dayofweek`, `is_weekend` y `pickup_month` a partir de `lpep_pickup_datetime`.
3. **Imputación controlada:** Imputación determinista de los `14,219` registros con valores faltantes en `passenger_count` (mediana) y `RatecodeID` (código estándar `1`).
4. **Serialización optimizada:** Compresión en formato `.parquet` (`snappy`) en `data/processed/green_trips_2024_h1_clean.parquet`.
