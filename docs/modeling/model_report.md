# Reporte del Modelo Final

## Resumen Ejecutivo

El modelo final es un perceptrón multicapa (MLP) con capas de *embedding* para las zonas de origen y destino. Estima la duración de un viaje en taxi verde de Nueva York en minutos, a partir de la zona de origen, la zona de destino, la hora y el día de la semana.

Se evaluó con viajes de marzo de 2024 (53.362 viajes), que no se usaron en el entrenamiento ni en la selección de configuraciones.

| Métrica | Regresión lineal (línea base) | MLP (modelo final) |
|---|---:|---:|
| RMSE (minutos) | 8,950 | **7,549** |
| MAE (minutos) | 5,087 | **3,898** |
| Viajes con error absoluto ≤ 5 min | 67,31 % | **79,00 %** |

El RMSE del MLP es 15,7 % menor que el de la regresión lineal. En las rutas con al menos 30 viajes, el MLP tiene menor RMSE en 236 de 284 rutas. Estas rutas cubren 34.449 de los 39.771 viajes incluidos en ese análisis.

## Descripción del Problema

El pasajero de un taxi verde quiere saber cuánto tardará el viaje cuando lo aborda e indica su destino. El modelo estima la duración en minutos. Sumar esa duración a la hora de salida da la hora estimada de llegada (ETA).

El modelo solo usa variables que se conocen al abordar: zona de origen, zona de destino, hora y día de la semana. Se excluyen `trip_distance`, `RatecodeID`, tarifas y pagos, porque el taxímetro los registra al terminar el viaje. Incluirlos daría una estimación que no se puede obtener al abordar.

La zona de destino en los datos históricos es la zona donde terminó el viaje. Para el experimento se asume que coincide con el destino que el pasajero indicó al abordar.

Los datos cubren de enero a junio de 2024 (315.128 viajes limpios, retención de 92,74 % sobre los 339.807 registros crudos). Para este reporte se usaron enero, febrero y marzo.

## Descripción del Modelo

### Protocolo

1. **Entrenamiento:** enero de 2024 (52.500 viajes).
2. **Validación y selección:** febrero de 2024 (49.678 viajes). Se comparó la línea base con cuatro configuraciones del MLP y se eligió la de menor RMSE de validación.
3. **Reentrenamiento:** enero y febrero juntos, con la configuración elegida y el número de épocas de la mejor validación (30).
4. **Evaluación final:** marzo de 2024 (53.362 viajes).

### Arquitectura del MLP

- **Entradas:**
  - Vector de 16 dimensiones para la zona de origen.
  - Vector de 16 dimensiones para la zona de destino.
  - Seno y coseno de la hora (periodo de 24 horas) y del día de la semana (periodo de 7 días).
- **Embeddings:** una sola tabla para origen y destino, porque ambos son zonas del mismo mapa. Una zona vista en entrenamiento tiene el mismo vector sin importar si es origen o destino.
- **Capas ocultas:** 128 y 64 neuronas con activación ReLU y *dropout* de 0,1.
- **Salida:** un valor continuo, la duración en minutos. El objetivo se estandariza con la media y desviación estándar del entrenamiento y se revierte al predecir.
- **Entrenamiento:** optimizador Adam, tasa de aprendizaje 1e-3, lotes de 512 viajes, función de pérdida de error cuadrático medio, semilla 42. Corre en CPU con PyTorch.

### Línea base

Regresión lineal con codificación *one-hot* de las mismas cuatro variables. Se describe en `baseline_models.md`.

### Técnicas de extracción y selección de características

- **Selección por información mutua:** se calculó sobre enero para justificar las variables. `DOLocationID`, `PULocationID` y `pickup_hour` tienen la mayor información mutua con la duración.
- **Embeddings:** se utiliza una tabla de representaciones vectoriales aprendidas, compartida entre las zonas de origen y destino. Cada zona se representa mediante un vector denso de 16 dimensiones. La concatenación de ambos vectores genera 32 características espaciales que, junto con las cuatro características temporales obtenidas mediante codificación cíclica, conforman las 36 entradas de la primera capa oculta del MLP. Esta representación permite reducir la dimensionalidad respecto a la codificación *one-hot* y aprender relaciones entre zonas durante el entrenamiento.
- **Codificación cíclica:** la hora y el día de la semana se representan con seno y coseno, para que las horas 23 y 0 queden cerca.

Código: `src/nombre_paquete/preprocessing/features.py` y `src/nombre_paquete/models/mlp.py`.

## Evaluación del Modelo

### Métricas

- **RMSE** (métrica principal), **MAE** y **porcentaje de viajes con error de hasta 5 minutos**.
- **Reducción del RMSE** del MLP frente a la línea base: `(RMSE lineal − RMSE MLP) / RMSE lineal × 100`.

### Resultados en marzo de 2024

| Métrica | Regresión lineal | MLP | Diferencia |
|---|---:|---:|---:|
| RMSE (min) | 8,950 | 7,549 | 15,7 % de reducción |
| MAE (min) | 5,087 | 3,898 | 23,4 % de reducción |
| Viajes con error ≤ 5 min | 67,31 % | 79,00 % | +11,7 puntos |

Viajes evaluados: 53.362. Viajes con zona de origen o destino no vista en enero y febrero: 1.

### Incertidumbre de las métricas

Para saber si la diferencia entre los modelos puede deberse al azar de la muestra de marzo, se calcularon intervalos de confianza del 95 % con *bootstrap* pareado: 1.000 remuestreos con reemplazo de los 53.362 viajes, usando en cada remuestreo los mismos viajes para ambos modelos (semilla 42).

| Métrica | Regresión lineal | MLP |
|---|---:|---:|
| RMSE (min), IC 95 % | 8,69 a 9,23 | 7,27 a 7,85 |
| MAE (min), IC 95 % | 5,03 a 5,15 | 3,84 a 3,96 |

| Diferencia MLP frente a la regresión lineal | IC 95 % |
|---|---:|
| Reducción del RMSE | 14,6 % a 16,7 % |
| Aumento de viajes con error ≤ 5 min | 11,3 a 12,1 puntos |

Los intervalos de ambos modelos no se solapan y el intervalo de la reducción del RMSE está lejos de cero. La ventaja del MLP no se explica por la variación de la muestra. El remuestreo es por viaje; no tiene en cuenta que los viajes de una misma ruta u hora pueden estar correlacionados, así que los intervalos reales pueden ser algo más anchos.

### Errores por ruta

Se comparó el RMSE de cada modelo para cada par de zonas (origen, destino) con al menos 30 viajes en marzo. Esto da 284 rutas y 39.771 viajes, el 74,53 % de los viajes del mes.

| Resultado por ruta | Rutas | Viajes |
|---|---:|---:|
| El MLP tiene menor RMSE | 236 | 34.449 |
| La regresión lineal tiene menor RMSE | 48 | 5.322 |

Con al menos 200 viajes por ruta hay 52 rutas (22.837 viajes). El MLP tiene menor RMSE en 49 de ellas y la regresión lineal en 3.

Las rutas con más viajes muestran la mejora del MLP. Por ejemplo:

| Origen | Destino | Viajes | Duración media (min) | RMSE lineal | RMSE MLP |
|---:|---:|---:|---:|---:|---:|
| 74 | 75 | 1.944 | 9,12 | 3,21 | 3,06 |
| 75 | 74 | 1.404 | 6,31 | 2,76 | 2,79 |
| 74 | 236 | 1.236 | 12,27 | 3,43 | 3,30 |
| 74 | 166 | 925 | 12,20 | 2,97 | 2,66 |
| 82 | 138 | 651 | 12,43 | 4,49 | 3,84 |

Las cinco rutas con mayor RMSE del MLP tienen entre 30 y 107 viajes. La de mayor error es 55 a 55, con duración media de 50,9 minutos y RMSE de 44,2 minutos. Con tan pocos viajes, esas estimaciones son menos confiables. Los resultados por ruta están en `docs/modeling/metrics/test_route_errors.csv`.

## Análisis de los resultados

- **Mejora general:** El MLP reduce el RMSE en un 15,65 % y el MAE en un 23,38 % frente a la regresión lineal. Asimismo, el porcentaje de viajes con un error absoluto de hasta cinco minutos aumenta del 67,31 % al 79,00 %, lo que representa una mejora de 11,69 puntos porcentuales. Sobre los 53.362 viajes evaluados en marzo de 2024, esto equivale a 6.238 predicciones adicionales dentro del margen de error establecido. Estos resultados evidencian una mejora tanto en la precisión promedio como en la proporción de estimaciones que cumplen el criterio definido para el pasajero.
- **Coherencia con febrero:** la reducción del RMSE fue de 14,2 % en la validación y de 15,7 % en marzo. El resultado no depende solo del mes usado para elegir la configuración.
- **Rutas:** el MLP mejora en la gran mayoría de las rutas frecuentes. En las 52 rutas con al menos 200 viajes, la regresión lineal gana en 3. Con este número de rutas no se hizo una prueba estadística de diferencias.
- **Zonas no vistas:** solo 1 de los 106.724 registros de zona (origen y destino) de marzo tiene una zona que no aparece en enero y febrero. Su efecto sobre el resultado es mínimo.

## Monitoreo de abril a junio de 2024

El acta reserva abril, mayo y junio para el seguimiento de *drift*. Se aplicaron los modelos finales, sin reentrenar, a cada mes. La referencia para el *drift* de datos es enero y febrero, los meses con que se entrenaron.

Para cada variable se calculó el índice de estabilidad poblacional (PSI). Por convención, un PSI menor que 0,10 indica una distribución estable, entre 0,10 y 0,25 un cambio moderado, y mayor que 0,25 un cambio alto. La duración se agrupó en los deciles de enero y febrero. Como regla de alerta se fijó reentrenar si el RMSE del MLP sube más de 10 % frente a marzo.

| Mes | Viajes | Duración media (min) | RMSE lineal | RMSE MLP | Reducción del RMSE | Cambio del RMSE MLP vs. marzo | Viajes ≤ 5 min (MLP) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Marzo | 53.362 | 14,19 | 8,950 | 7,549 | 15,7 % | — | 79,00 % |
| Abril | 52.156 | 14,27 | 8,641 | 7,302 | 15,5 % | −3,3 % | 78,76 % |
| Mayo | 56.616 | 15,29 | 9,576 | 8,095 | 15,5 % | +7,2 % | 75,31 % |
| Junio | 50.816 | 14,99 | 9,319 | 7,898 | 15,3 % | +4,6 % | 76,16 % |

| Mes | PSI origen | PSI destino | PSI hora | PSI día | PSI duración |
|---|---:|---:|---:|---:|---:|
| Marzo | 0,016 | 0,013 | 0,004 | 0,021 | 0,001 |
| Abril | 0,040 | 0,022 | 0,004 | 0,015 | 0,002 |
| Mayo | 0,074 | 0,031 | 0,008 | 0,011 | 0,018 |
| Junio | 0,095 | 0,035 | 0,012 | 0,034 | 0,012 |

![Monitoreo de marzo a junio](figures/01_drift_monitoring.png)

- **Desempeño:** ningún mes supera la alerta de 10 %. El mayor aumento del RMSE del MLP es de 7,2 % en mayo, el mes con la duración media más alta (15,29 minutos frente a 13,90 de enero y febrero). Ambos modelos empeoran en los mismos meses, así que el aumento se explica por viajes más largos y no por una falla propia del MLP.
- **Ventaja sobre la línea base:** la reducción del RMSE se mantiene entre 15,3 % y 15,7 % en los cuatro meses.
- **Drift de datos:** todos los PSI quedan por debajo de 0,10. La zona de origen crece de forma continua (0,016 en marzo a 0,095 en junio) y en junio queda cerca del umbral de cambio moderado. Es la variable que conviene vigilar.
- **Zonas no vistas:** entre 6 y 10 registros de zona por mes no aparecen en enero y febrero. El MLP les asigna el vector reservado para zonas desconocidas.

Código: `scripts/evaluation/drift.py` y `src/nombre_paquete/evaluation/drift.py`. Resultados en `docs/modeling/metrics/drift_metrics.json` y `drift_monthly.csv`.

## Conclusiones y Recomendaciones

### Puntos fuertes

- Mejora de 15,7 % en el RMSE y de 23,4 % en el MAE frente a la regresión lineal.
- Usa solo información disponible al abordar, por lo que la estimación se puede calcular en el momento que el pasajero lo necesita.
- Mantiene buen desempeño en marzo, un mes que no se usó para elegir la configuración.

### Debilidades y limitaciones

- **Épocas:** la validación seguía mejorando en la época 30, que fue el máximo probado. Más épocas podrían reducir el error, pero no se probó.
- **Una semilla:** no se midió la variación entre entrenamientos. La diferencia entre configuraciones cercanas podría no ser estable.
- **Rutas con pocos viajes:** el error es alto y poco confiable en rutas con pocos viajes y en trayectos largos.
- **Destino supuesto:** la zona de destino se toma de la zona donde terminó el viaje. En un uso real, el destino lo indica el pasajero y puede diferir.
- **Variables no usadas:** `passenger_count` y `VendorID` tienen poca información mutua con la duración y no se incluyeron.
- **Periodo de datos:** el modelo se evaluó con marzo de 2024 y se monitoreó de abril a junio. No se sabe si el comportamiento se mantiene en la segunda mitad del año o en otras condiciones de tránsito.

### Escenarios de aplicación

- Estimación de la duración y la hora de llegada para pasajeros de taxis verdes en el momento de abordar.
- Información de referencia para operadores de flota.

No se recomienda usarlo para tarifas ni para asignar conductores, porque esos usos quedan fuera del alcance del proyecto.

### Recomendaciones

1. Entrenar con más épocas y parada temprana, y revisar si la mejora continúa.
2. Repetir el entrenamiento con varias semillas y reportar media y desviación estándar.
3. Mantener el monitoreo mensual con `scripts/evaluation/drift.py` y reentrenar si el RMSE del MLP sube más de 10 % frente a marzo o si el PSI de alguna zona supera 0,10.

## Referencias

- New York City Taxi and Limousine Commission. *TLC Trip Record Data*. https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page
- New York City Taxi and Limousine Commission. *Data dictionary - LPEP trip records* (18 de marzo de 2025). https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_green.pdf
- Gorishniy, Y., Rubachev, I., Khrulkov, V., y Babenko, A. (2021). Revisiting deep learning models for tabular data. *Advances in Neural Information Processing Systems, 34*.
- Paszke, A. et al. (2019). PyTorch: An imperative style, high-performance deep learning library. *Advances in Neural Information Processing Systems, 32*.
- Pedregosa, F. et al. (2011). Scikit-learn: Machine learning in Python. *Journal of Machine Learning Research, 12*.
