# Reporte del Modelo Baseline

Este documento contiene los resultados del modelo baseline y de las configuraciones de la red neuronal evaluadas frente a él. Los números provienen de `scripts/training/main.py` y se guardaron en `docs/modeling/metrics/validation_metrics.json` y `docs/modeling/metrics/mutual_information_january.csv`.

## Descripción del modelo

El modelo baseline es una regresión lineal (`LinearRegression` de scikit-learn) con codificación *one-hot* de las cuatro variables de entrada. Es el modelo de referencia básico que se usa para medir si la red neuronal aporta una mejora.

Se compara con cuatro configuraciones de un perceptrón multicapa (MLP) con capas de *embedding* para las zonas de origen y destino (ver `model_report.md`). La selección de la configuración se hizo con febrero de 2024. El modelo final se evalúa en marzo, con datos que no se usaron para elegir nada.

Protocolo temporal:

| Etapa | Meses | Filas | Uso |
|---|---|---:|---|
| Entrenamiento | Enero 2024 | 52.500 | Ajuste de ambos modelos |
| Validación | Febrero 2024 | 49.678 | Comparación de la línea base y selección de la configuración del MLP |

## Variables de entrada


| Variable | Tipo | Tratamiento en la regresión lineal | Tratamiento en el MLP |
|---|---|---|---|
| `PULocationID` | Zona TLC de origen | *One-hot* según las categorías observadas en entrenamiento | *Embedding* aprendido |
| `DOLocationID` | Zona TLC de destino | *One-hot* según las categorías observadas en entrenamiento | *Embedding* aprendido (tabla compartida con el origen) |
| `pickup_hour` | Hora de inicio (0 a 23) | *One-hot* (24 columnas) | Seno y coseno del periodo de 24 horas |
| `pickup_dayofweek` | Día de la semana (0 a 6) | *One-hot* (7 columnas) | Seno y coseno del periodo de 7 días |

En el modelo final, entrenado con los datos de enero y febrero de 2024, la codificación *one-hot* genera 468 características, distribuidas en 192 categorías de origen, 245 categorías de destino, 24 categorías horarias y 7 categorías correspondientes a los días de la semana.

El MLP seleccionado utiliza *embeddings* de 16 dimensiones para cada zona y cuatro características temporales obtenidas mediante codificación cíclica, para un total de 36 entradas a la primera capa oculta.

Las zonas no observadas durante el entrenamiento se codifican como un vector de ceros en la regresión lineal o mediante el índice reservado 0 en el MLP.

### Selección de características

Se calculó la información mutua entre cada candidata y `duration_min`, usando solo los datos de enero para no filtrar información de los meses de evaluación.

| Variable | Información mutua (enero) | Decisión |
|---|---:|---|
| `DOLocationID` | 0,3043 | Se usa |
| `PULocationID` | 0,0920 | Se usa |
| `pickup_hour` | 0,0173 | Se usa |
| `passenger_count` | 0,0060 | No se usa |
| `VendorID` | 0,0040 | No se usa |
| `pickup_dayofweek` | 0,0019 | Se usa |
| `is_weekend` | 0,0005 | No se usa (derivada de `pickup_dayofweek`) |

Criterio de selección: solo se consideran variables conocidas al abordar. Por eso se excluyen `trip_distance`, `RatecodeID`, tarifas y pagos, que el taxímetro registra al terminar el viaje. Dentro de ese grupo, `DOLocationID`, `PULocationID` y `pickup_hour` tienen la mayor información mutua. `pickup_dayofweek` tiene una información mutua baja y el EDA mostró que su efecto individual sobre la duración es pequeño; se conserva porque el acta del proyecto lo define como entrada y su costo en el modelo es mínimo (dos variables cíclicas).

## Variable objetivo

`duration_min`: duración del viaje en minutos, calculada como la diferencia entre `lpep_dropoff_datetime` y `lpep_pickup_datetime`.

## Evaluación del modelo

### Métricas de evaluación

- **RMSE (minutos):** métrica principal. Penaliza más los errores grandes.
- **MAE (minutos):** error absoluto medio. Indica cuántos minutos se desvía una estimación en promedio.
- **Porcentaje de viajes con error absoluto de hasta 5 minutos:** indica con qué frecuencia la estimación queda dentro de ese margen.
- **Reducción del RMSE frente a la línea base (%):** `(RMSE lineal - RMSE MLP) / RMSE lineal × 100`. Un valor positivo indica que el MLP tiene menor error.

### Resultados de evaluación

Resultados en febrero de 2024 (49.678 viajes). Todas las configuraciones del MLP se entrenaron hasta 30 épocas y se eligió la época con menor RMSE de validación.

| Modelo | Época óptima | RMSE (min) | MAE (min) | Viajes con error ≤ 5 min | Reducción RMSE vs. lineal |
|---|---:|---:|---:|---:|---:|
| Regresión lineal (baseline) | - | 8,560 | 5,043 | 67,09 % | - |
| MLP emb. 8, capas (64, 32) | 30 | 7,670 | - | - | 10,4 % |
| MLP emb. 8, capas (128, 64) | 29 | 7,546 | - | - | 11,8 % |
| MLP emb. 16, capas (64, 32) | 30 | 7,407 | - | - | 13,5 % |
| **MLP emb. 16, capas (128, 64) (seleccionado)** | 30 | **7,347** | - | - | **14,2 %** |

Nota: el MAE y el porcentaje de viajes dentro de 5 minutos solo se calcularon para la línea base y el modelo final. Para las configuraciones de la búsqueda se guardó únicamente el RMSE por época.

Configuración seleccionada: embedding de 16 dimensiones, capas ocultas de 128 y 64 neuronas, *dropout* 0,1, tasa de aprendizaje 1e-3, tamaño de lote 512, semilla 42.

## Análisis de los resultados

- **Fortalezas de la línea base:** es simple, rápida de entrenar y fácil de interpretar. Su RMSE de 8,56 minutos sirve como referencia para medir cualquier mejora.
- **Debilidades de la línea base:** no comparte información entre zonas. Con *one-hot*, cada zona de origen y destino tiene su propio coeficiente, y la relación entre hora, zona y duración se aproxima de forma aditiva. Esto limita el ajuste cuando el efecto de una hora depende de la zona.
- **Comparación con las configuraciones del MLP:** todas las configuraciones superan a la línea base en febrero. Las de mayor número de dimensiones de *embedding* y de capas ocultas obtuvieron mejores resultados, con una mejora de 14,2 % en el RMSE para la configuración seleccionada.
- **Límite de épocas:** la mejor época de casi todas las configuraciones fue la 30, que es el máximo probado. La validación seguía mejorando al final del entrenamiento, así que el MLP podría mejorar más con más épocas. Este punto no se probó.
- **Una sola semilla:** los resultados corresponden a la semilla 42. No se midió la variación entre semillas, por lo que la diferencia entre configuraciones cercanas (por ejemplo, 7,407 frente a 7,347) podría no ser estable.

## Conclusiones

El modelo baseline de regresión lineal con *one-hot* obtiene un RMSE de 8,56 minutos y un MAE de 5,04 minutos en febrero. Todas las configuraciones de la red neuronal reducen el error en febrero, entre 10 % y 14 %. Por eso se justifica pasar al modelo final con la red neuronal.

Áreas de mejora:

1. Entrenar el MLP con más épocas y un criterio de parada temprana.
2. Repetir el entrenamiento con varias semillas para medir la variación de los resultados.
3. Evaluar si las variables que se excluyeron (por ejemplo, `passenger_count`) mejoran el modelo al ser conocidas al abordar.

## Referencias

- New York City Taxi and Limousine Commission. *TLC Trip Record Data*. https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page
- New York City Taxi and Limousine Commission. *Data dictionary - LPEP trip records* (18 de marzo de 2025). https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_green.pdf
- Gorishniy, Y., Rubachev, I., Khrulkov, V., y Babenko, A. (2021). Revisiting deep learning models for tabular data. *Advances in Neural Information Processing Systems, 34*.
- Documentación de scikit-learn: `LinearRegression`, `OneHotEncoder`, `mutual_info_regression`.
- Documentación de PyTorch: `nn.Embedding`, `nn.Module`.
