# Reporte de Datos

Este documento contiene los resultados del análisis exploratorio de datos (EDA) realizado sobre los registros de viajes de taxis verdes (*Green Taxis*) de Nueva York correspondientes al primer semestre de 2024 (enero a junio). Se genera con `scripts/eda/main.py`.

Las estadísticas de este documento son descriptivas y usan los seis meses. Las decisiones que afectan a los modelos (reglas de limpieza, imputación y selección de variables) se tomaron solo con enero, como establece el *project charter*.

---

## Resumen general de los datos

* **Volumen inicial (crudo):** 339.807 observaciones distribuidas en 6 particiones mensuales y 20 variables originales, complementadas con un catálogo de 265 zonas geográficas TLC.
* **Volumen final procesado:** 315.128 observaciones válidas (92,74 % de retención), distribuidas en 13 columnas. Se establece `duration_min` como variable objetivo y se seleccionan cuatro variables de entrada para ambos modelos (`PULocationID`, `DOLocationID`, `pickup_hour` y `pickup_dayofweek`). Las ocho columnas restantes se conservan para procesos de limpieza, análisis exploratorio y partición temporal.
* **Tipología de variables en el dataset limpio:**
  * **Variable objetivo continua (1):** `duration_min`.
  * **Variables numéricas (2):** `trip_distance`, `passenger_count`.
  * **Variables categóricas (6):** `PULocationID` (238 zonas activas), `DOLocationID` (256 zonas activas), `PU_Borough`, `DO_Borough`, `RatecodeID`, `VendorID`.
  * **Variables temporales derivadas (4):** `pickup_hour`, `pickup_dayofweek`, `is_weekend`, `pickup_month`.

### Estadísticas descriptivas globales (dataset limpio)

| Variable         |   Conteo |   Media |   Desv. est. |   Mínimo |   Mediana |   Máximo |
|:-----------------|---------:|--------:|-------------:|---------:|----------:|---------:|
| duration_min     |  315.128 |   14,44 |        10,83 |     1,02 |     11,88 |   179,47 |
| trip_distance    |  315.128 |    2,82 |         2,80 |     0,01 |      1,93 |    59,89 |
| pickup_hour      |  315.128 |   14,03 |         5,26 |     0,00 |     15,00 |    23,00 |
| pickup_dayofweek |  315.128 |    2,89 |         1,91 |     0,00 |      3,00 |     6,00 |
| is_weekend       |  315.128 |    0,24 |         0,43 |     0,00 |      0,00 |     1,00 |
| passenger_count  |  315.128 |    1,31 |         0,97 |     0,00 |      1,00 |     9,00 |

---

## Resumen de calidad de los datos

Durante la auditoría sobre los 339.807 registros crudos se identificaron los siguientes hallazgos de calidad:

### 1. Valores faltantes en origen

| Columna              | Tipo    |   Nulos |   % nulos |
|:---------------------|:--------|--------:|----------:|
| store_and_fwd_flag   | str     |  14.219 |      4,18 |
| RatecodeID           | float64 |  14.219 |      4,18 |
| passenger_count      | float64 |  14.219 |      4,18 |
| ehail_fee            | float64 | 339.807 |    100,00 |
| payment_type         | float64 |  14.219 |      4,18 |
| trip_type            | float64 |  14.268 |      4,20 |
| congestion_surcharge | float64 |  14.219 |      4,18 |

Los faltantes de `store_and_fwd_flag`, `RatecodeID`, `passenger_count`, `payment_type` y `congestion_surcharge` coinciden en los mismos 14.219 registros.

### 2. Anomalías, valores extremos y duplicados detectados
* **Registros duplicados exactos:** 0 filas.
* **Errores de reloj del taxímetro (fechas fuera de enero a junio de 2024):** 6 registros.
* **Duraciones inválidas o extremas (≤ 1 min o > 180 min):** 11.624 registros.
* **Distancias inconsistentes (≤ 0 o > 100 millas):** 17.908 registros. La distancia máxima en crudo es de 201.421,68 millas, un valor imposible para un viaje urbano.
* **Zonas desconocidas o fuera de NYC (`PULocationID`/`DOLocationID` en 264 o 265):** 4.028 registros.

Un mismo registro puede incumplir varias reglas, por lo que estos conteos no se suman.

### 3. Revisión de duraciones largas en enero

El *project charter* pedía revisar los viajes de más de 60 minutos antes de fijar un límite. La revisión se hizo con los 56.555 registros crudos de enero:

| Duración       |   Viajes |   % de enero |   Distancia mediana (mi) |   Velocidad mediana (mi/h) |
|:---------------|---------:|-------------:|-------------------------:|---------------------------:|
| 1 a 60 min     |   54.354 |        96,11 |                     1,82 |                      10,17 |
| 60 a 120 min   |      309 |         0,55 |                    11,22 |                       9,61 |
| 120 a 180 min  |       25 |         0,04 |                    11,09 |                       4,43 |
| Más de 180 min |      225 |         0,40 |                     2,46 |                       0,13 |

* Los viajes de 60 a 180 minutos tienen una distancia mediana de unas 11 millas y velocidades medianas plausibles para tráfico urbano. Son trayectos largos reales (por ejemplo, hacia aeropuertos o entre distritos) y se conservan.
* Los viajes de más de 180 minutos tienen una distancia mediana de pocas millas y una velocidad mediana cercana a cero. Su duración mediana es de 23,2 horas y el percentil 75 es de 23,6 horas: corresponden a taxímetros que no se apagaron al terminar el viaje. Por eso el límite superior se fijó en 180 minutos.
* Los viajes de 1 minuto o menos se excluyen porque no corresponden a un trayecto real (incluyen duraciones nulas o negativas).

La misma regla se aplicó después a febrero, marzo y a los meses de monitoreo.

### 4. Acciones tomadas
1. **Exclusión de variables nulas o post-viaje:** Se eliminó `ehail_fee` (100 % nula) y todas las variables financieras o de cierre (`fare_amount`, `total_amount`, `lpep_dropoff_datetime`, etc.) para evitar fuga de información.
2. **Filtrado de integridad física:** Se descartaron 24.679 registros (7,26 %) que incumplían los rangos de fecha, duración, distancia o zona válida.
3. **Imputación determinista:** Después del filtrado quedan 13.619 registros sin `passenger_count` y 13.619 sin `RatecodeID`. Se imputaron con la mediana de enero (1 pasajero) y con la tarifa estándar (código 1), respectivamente. Ninguna de las dos variables es entrada de los modelos.

---

## Variable objetivo

La variable objetivo **`duration_min`** representa el tiempo transcurrido en minutos entre `lpep_pickup_datetime` y `lpep_dropoff_datetime`.

| Métrica              | Valor      |
|:---------------------|:-----------|
| Conteo               | 315.128    |
| Media                | 14,44 min  |
| Desviación estándar  | 10,83 min  |
| Mínimo               | 1,02 min   |
| Percentil 25 (Q1)    | 7,83 min   |
| Mediana (Q2)         | 11,88 min  |
| Percentil 75 (Q3)    | 17,75 min  |
| Percentil 95         | 33,10 min  |
| Máximo               | 179,47 min |
| Asimetría (Skewness) | 3,52       |

* **Interpretación:** La distribución es unimodal con **asimetría positiva (cola larga hacia la derecha)**. La media (14,44 min) supera a la mediana (11,88 min) por los trayectos largos hacia aeropuertos o entre distritos. Por eso los modelos se evalúan con **MAE**, menos sensible a la cola larga, junto con **RMSE**.

![Distribución de duration_min](figures/01_target_distribution.png)

---

## Variables individuales

### 1. Distancia del viaje (`trip_distance`)
* Presenta alta asimetría positiva. En el dataset limpio la mediana es de 1,93 millas y el máximo de 59,89 millas.
* **Tratamiento de la variable:** La distancia recorrida se utiliza durante la limpieza para identificar registros inconsistentes y en el análisis exploratorio para estudiar su relación con la duración. La transformación `log1p(trip_distance)` permite visualizar su distribución reduciendo el efecto de la asimetría. Tanto `trip_distance` como `RatecodeID` se excluyen de las entradas de los modelos porque sus valores definitivos se conocen al finalizar el viaje (fuga de información o *data leakage*).

![Relación distancia y duración](figures/02_distance_vs_duration.png)

### 2. Variables temporales (`pickup_hour`, `pickup_dayofweek`, `is_weekend`)
* **Hora:** las duraciones medias más altas ocurren a las 14:00 (16,00 min), 15:00 (15,96 min), 16:00 (15,58 min), en la tarde laboral. Las más bajas ocurren a las 6:00 (11,89 min), 0:00 (12,47 min), 23:00 (12,55 min). La diferencia entre la hora más lenta y la más rápida es de 4,12 minutos.
* **Día de la semana:** la duración media va de 13,74 min (domingo) a 14,87 min (jueves). Los fines de semana promedian 14,09 min frente a 14,55 min entre semana. El efecto individual del día es pequeño frente al de la hora.
* **Transformación aplicada:** codificación cíclica (seno y coseno) de `pickup_hour` y `pickup_dayofweek` en el MLP, para que las 23:00 y las 0:00 queden cerca. La regresión lineal usa *one-hot*.

![Patrones temporales](figures/03_temporal_patterns.png)

### 3. Variables espaciales (`PULocationID`, `DOLocationID`, `PU_Borough`, `DO_Borough`)
* Alta cardinalidad: 238 zonas de origen y 256 de destino con viajes. La operación de taxis verdes se concentra en el norte de Manhattan, Queens y Brooklyn.
* **Transformación aplicada:** *embeddings* densos para `PULocationID` y `DOLocationID` en el MLP y *one-hot* en la regresión lineal. Otras opciones para modelos tabulares, como *target encoding* o agrupamiento por frecuencia, no se usaron en este proyecto.

#### Distribución por distrito de origen (`PU_Borough`)

| PU_Borough    |   Viajes |   Media_min |   Mediana_min |
|:--------------|---------:|------------:|--------------:|
| Manhattan     |  192.474 |       13,21 |         11,28 |
| Queens        |   77.447 |       15,01 |         11,78 |
| Brooklyn      |   41.986 |       18,64 |         15,37 |
| Bronx         |    3.208 |       18,82 |         15,00 |
| Staten Island |       13 |       26,79 |         21,52 |

---

## Ranking de variables

Para cuantificar la capacidad predictiva individual de cada variable (relaciones lineales y no lineales) se calcularon la **información mutua** y la **correlación absoluta de Spearman** respecto a `duration_min`. La información mutua se estimó sobre una muestra aleatoria de 50.000 viajes de los seis meses:

| Variable         |   Información mutua |   Spearman (valor absoluto) |
|:-----------------|--------------------:|----------------------------:|
| trip_distance    |              0,6953 |                      0,8481 |
| DOLocationID     |              0,2917 |                      0,1629 |
| PULocationID     |              0,0842 |                      0,0436 |
| pickup_hour      |              0,0132 |                      0,0361 |
| RatecodeID       |              0,0118 |                      0,0741 |
| passenger_count  |              0,0107 |                      0,0074 |
| VendorID         |              0,0014 |                      0,0016 |
| is_weekend       |              0,0000 |                      0,0116 |
| pickup_dayofweek |              0,0000 |                      0,0014 |

![Ranking de variables](figures/04_feature_ranking.png)

* **Hallazgo clave:** La distancia recorrida es la variable con mayor información mutua con la duración. Como solo se conoce al terminar el viaje, se excluye del modelamiento. Entre las variables disponibles al abordar, la zona de destino (`DOLocationID`) y la zona de origen (`PULocationID`) tienen la mayor información mutua. Este resultado motiva el uso de *embeddings* para las zonas y de codificación cíclica para las variables temporales.
* **Relación con la selección de variables:** este ranking es descriptivo. La selección de variables para los modelos se recalculó solo con enero (`docs/modeling/metrics/mutual_information_january.csv`, descrita en `docs/modeling/baseline_models.md`). Por eso los valores difieren; por ejemplo, `pickup_dayofweek` obtiene 0,0000 en esta muestra y 0,0019 en enero. El orden de las tres variables principales (destino, origen y hora) es el mismo en ambos cálculos.

---

## Relación entre variables explicativas y variable objetivo

![Matriz de correlación](figures/05_correlation_matrix.png)

* **Relación distancia–tiempo:** Existe una fuerte correlación monótona positiva entre `trip_distance` y `duration_min` (Spearman de 0,85). La dispersión vertical crece a medida que aumenta la distancia, lo que refleja la velocidad variable según la hora del día y el corredor vial.
* **Interacción espacio-temporal:** la regresión lineal con *one-hot* suma un efecto por zona y otro por hora, así que no puede representar que la hora afecte distinto a cada ruta. El MLP con *embeddings* sí puede aprender esa interacción; la comparación entre ambos modelos mide cuánto aporta.

---

## Conclusiones clave

1. Se conserva el 92,74 % de los registros crudos. Las exclusiones corresponden a fechas fuera de rango, taxímetros sin apagar, distancias imposibles y zonas desconocidas.
2. La duración tiene cola larga a la derecha. Se evalúa con RMSE y MAE, y con el porcentaje de viajes con error de hasta 5 minutos.
3. Las zonas de origen y destino son las variables disponibles al abordar con mayor información sobre la duración. La hora aporta un efecto menor pero claro y el día de la semana un efecto pequeño.
4. La distancia, la tarifa y el tipo de pago se excluyen de las entradas porque se conocen al terminar el viaje.
