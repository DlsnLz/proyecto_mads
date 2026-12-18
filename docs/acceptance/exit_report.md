# Informe de salida

## Resumen Ejecutivo

El proyecto estima, en el momento de abordar un taxi verde de Nueva York, cuántos minutos durará el viaje. El modelo solo usa la zona de origen, la zona de destino, la hora y el día de la semana. Al sumar la duración a la hora de salida se obtiene la hora estimada de llegada (ETA).

Se comparó un perceptrón multicapa (MLP) con *embeddings* de zonas contra una regresión lineal con codificación *one-hot*. Ambos se entrenaron con enero y febrero de 2024 y se evaluaron con los 53.362 viajes de marzo.

| Métrica (marzo de 2024) | Regresión lineal | MLP |
|---|---:|---:|
| RMSE (min) | 8,950 | **7,549** |
| MAE (min) | 5,087 | **3,898** |
| Viajes con error absoluto ≤ 5 min | 67,31 % | **79,00 %** |

El MLP reduce el RMSE un 15,7 % (intervalo de confianza *bootstrap* del 95 %: 14,6 % a 16,7 %) y el MAE un 23,4 %. Deja dentro del margen de cinco minutos 6.238 viajes más que la línea base. De abril a junio, sin reentrenar, la reducción del RMSE se mantuvo entre 15,3 % y 15,5 %, y el RMSE del MLP no subió más de 7,2 % frente a marzo. El modelo quedó registrado en MLflow y se sirve con una API FastAPI (`POST /predict`).

## Resultados del proyecto

### Entregables por etapa

| Etapa (TDSP) | Entregable | Ubicación |
|---|---|---|
| Entendimiento del negocio | *Project charter* con problema, alcance, cronograma y presupuesto | `docs/business_understanding/project_charter.md` |
| Adquisición y entendimiento de los datos | Descarga de los Parquet de enero a junio de 2024 y del catálogo de zonas, versionados con DVC. Definición, diccionario y resumen de los datos con EDA | `scripts/data_acquisition/`, `data/*.dvc`, `docs/data/` |
| Preparación | Limpieza reproducible: 315.128 viajes válidos de 339.807 (92,74 % de retención). Se descartaron duraciones de 1 minuto o menos y de más de 180 minutos, zonas 264 y 265, y variables registradas al terminar el viaje | `src/nombre_paquete/preprocessing/`, `scripts/preprocessing/` |
| Modelamiento | Línea base lineal y MLP con *embeddings*. Selección de variables por información mutua. Búsqueda de cuatro configuraciones del MLP en febrero | `docs/modeling/baseline_models.md`, `scripts/training/` |
| Evaluación | Métricas en marzo, comparación por ruta y monitoreo de abril a junio con PSI | `docs/modeling/model_report.md`, `scripts/evaluation/` |
| Despliegue | Registro en el Model Registry de MLflow, API FastAPI con autenticación opcional, Dockerfile, pruebas con pytest en GitHub Actions y prueba de rendimiento | `docs/deployment/`, `src/nombre_paquete/deployment/`, `tests/` |

### Selección del modelo

Con enero como entrenamiento y febrero como validación, la regresión lineal obtuvo un RMSE de 8,560 minutos. Las configuraciones del MLP obtuvieron:

| *Embedding* | Capas ocultas | Mejor época | RMSE en febrero (min) |
|---:|---|---:|---:|
| 8 | 64, 32 | 30 | 7,670 |
| 8 | 128, 64 | 29 | 7,546 |
| 16 | 64, 32 | 30 | 7,407 |
| **16** | **128, 64** | **30** | **7,347** |

Se eligió la configuración de menor RMSE en febrero (*embedding* de 16 dimensiones y capas de 128 y 64 neuronas, 30 épocas). Luego se reentrenaron ambos modelos con enero y febrero y se evaluaron una sola vez sobre marzo. La reducción del RMSE fue de 14,2 % en febrero y de 15,7 % en marzo, así que el resultado no depende del mes usado para elegir la configuración.

### Incertidumbre de la comparación

Con 1.000 remuestreos *bootstrap* pareados de los viajes de marzo, el RMSE de la regresión lineal queda entre 8,69 y 9,23 minutos y el del MLP entre 7,27 y 7,85 (IC 95 %). Los intervalos no se solapan. La reducción del RMSE queda entre 14,6 % y 16,7 %, y el aumento de viajes dentro de cinco minutos entre 11,3 y 12,1 puntos. La ventaja del MLP no depende de la muestra de marzo.

### Evaluación por ruta

En las 284 rutas (par origen y destino) con al menos 30 viajes en marzo, que suman 39.771 viajes, el MLP tiene menor RMSE en 236 rutas (34.449 viajes) y la regresión lineal en 48 (5.322 viajes). Con al menos 200 viajes por ruta, el MLP gana en 49 de 52 rutas. Los mayores errores se concentran en rutas con pocos viajes y trayectos largos. La peor es la ruta 55 a 55, con 107 viajes, duración media de 50,9 minutos y RMSE de 44,2 minutos en el MLP (47,3 en la regresión lineal).

### Monitoreo de abril a junio

| Mes | Viajes | RMSE lineal | RMSE MLP | Cambio del RMSE MLP vs. marzo | PSI máximo (variable) |
|---|---:|---:|---:|---:|---|
| Abril | 52.156 | 8,641 | 7,302 | −3,3 % | 0,040 (origen) |
| Mayo | 56.616 | 9,576 | 8,095 | +7,2 % | 0,074 (origen) |
| Junio | 50.816 | 9,319 | 7,898 | +4,6 % | 0,095 (origen) |

Ningún mes supera la regla de alerta (aumento del RMSE mayor que 10 %) y todos los PSI están por debajo de 0,10. El aumento de mayo coincide con viajes más largos (15,29 minutos de media frente a 13,90 en enero y febrero) y afecta por igual a los dos modelos. La distribución de la zona de origen es la que más cambia y en junio queda cerca del umbral de cambio moderado.

### Relevancia para el negocio

Para el pasajero, el MLP acierta con un margen de cinco minutos en cerca de 4 de cada 5 viajes, frente a 2 de cada 3 con la línea base. Como usa solo información disponible al abordar, la estimación se puede dar antes de iniciar el trayecto. La API respondió 15.600 solicitudes sin errores en la prueba local, con un P95 de 3,7 ms para un cliente y de 38,8 ms para 20 clientes con dos procesos. Esa latencia es suficiente para una consulta en el momento del abordaje.

## Lecciones aprendidas

### Desafíos encontrados

- **Fuga de información.** El conjunto de la TLC incluye `trip_distance`, tarifas y tipo de pago, que explican gran parte de la duración pero se registran al terminar el viaje. Se excluyeron de las entradas. Sin esa decisión el modelo habría mostrado métricas que no se pueden obtener al abordar.
- **Destino supuesto.** La TLC registra la zona donde terminó el viaje. Se asumió que coincide con el destino indicado por el pasajero. En uso real ambos pueden diferir.
- **Valores extremos.** Hay viajes de varias horas y duraciones no positivas. Las reglas de limpieza se fijaron con enero y se aplicaron igual a los demás meses para no ajustar el filtro a los datos de evaluación.
- **Rutas con pocos viajes.** El error es alto y poco estable en rutas poco frecuentes, y con pocos viajes la comparación por ruta pierde confiabilidad.

### Datos

- La partición por meses (enero entrena, febrero valida, marzo evalúa) reproduce el uso real del modelo, que siempre predice viajes posteriores a los de entrenamiento.
- Versionar los datos con DVC y las reglas de limpieza en código permitió regenerar el mismo conjunto en distintos equipos.
- Abril a junio sirvieron para comprobar que el modelo se mantiene estable sin reentrenar.

### Modelamiento

- La regresión lineal final utiliza 468 características mediante codificación *one-hot*. Por su parte, el MLP utiliza una tabla de *embeddings* compartida que representa cada zona de origen y destino mediante un vector de 16 dimensiones. Al concatenar ambos vectores con las cuatro características temporales de codificación cíclica, se obtienen 36 entradas para la primera capa oculta. Esta arquitectura permite aprender relaciones no lineales entre las zonas y las características temporales.
- El RMSE de validación seguía bajando en la época 30, el máximo probado. No se exploraron más épocas ni parada temprana.
- Se entrenó con una sola semilla. No se midió la variación entre entrenamientos, así que las diferencias entre configuraciones cercanas (7,347 frente a 7,407) pueden no ser estables.

### Implementación

- Empaquetar el checkpoint con su vocabulario de zonas y la media y desviación del objetivo permite predecir sin depender del código de entrenamiento.
- Las pruebas de la API en GitHub Actions detectan cambios que rompen el contrato de `POST /predict` antes de integrarlos.
- El registro de experimentos en MLflow se completó al final del proyecto a partir de los resultados guardados en `docs/modeling/metrics/`. Conviene registrar cada corrida desde el script de entrenamiento desde el inicio.

### Recomendaciones para futuros proyectos

1. Revisar desde el entendimiento del negocio qué variables existen en el momento de la predicción.
2. Fijar la partición temporal y las reglas de limpieza antes de mirar los meses de evaluación.
3. Registrar en MLflow cada experimento en el momento de ejecutarlo.
4. Repetir el entrenamiento con varias semillas y reportar media y desviación estándar.
5. Definir desde el inicio la métrica y el umbral de monitoreo que disparan un reentrenamiento.

## Impacto del proyecto

### Impacto en el negocio

- Los pasajeros de taxis verdes pueden recibir una ETA al abordar, con un error absoluto de cinco minutos o menos en el 79 % de los viajes de marzo.
- Los operadores de flota pueden consultar la API para informar a sus pasajeros. La API no recibe datos personales, solo dos zonas y una fecha y hora.
- El proyecto se ejecutó con recursos ya disponibles. El costo de cómputo, almacenamiento y licencias fue de USD 0, como estimaba el *project charter*.

### Áreas de mejora y desarrollo futuro

- **Ampliaciones del acta no ejecutadas:** la comparación con XGBoost, la búsqueda de hiperparámetros con Optuna y la evaluación hasta diciembre de 2024.
- **Entrenamiento:** más épocas con parada temprana y varias semillas.
- **Variables:** festivos y eventos conocidos de antemano. El tráfico y el clima en tiempo real siguen fuera del alcance definido.
- **Operación:** desplegar la API en un servicio en la nube con el reentrenamiento mensual automatizado según la regla de monitoreo.
- **Rutas poco frecuentes:** agrupar rutas por distrito (*borough*) o reportar un intervalo de incertidumbre cuando la ruta tiene pocos viajes de entrenamiento.

## Conclusiones

- El MLP con *embeddings* de zonas supera a la regresión lineal en marzo de 2024 en las tres métricas definidas: 15,7 % menos RMSE, 23,4 % menos MAE y 11,7 puntos porcentuales más de viajes dentro de cinco minutos.
- La ventaja se mantiene en la gran mayoría de rutas frecuentes y en abril, mayo y junio, sin reentrenar.
- El objetivo general se cumplió con todos los entregables del alcance: datos reproducibles con DVC, dos modelos con las mismas entradas, experimentos y modelo registrados en MLflow, API FastAPI e informe de evaluación.
- Se recomienda poner el MLP en servicio con monitoreo mensual y reentrenar cuando el RMSE suba más de 10 % frente a marzo o el PSI de alguna variable supere 0,10. El modelo no debe usarse para tarifas ni para asignar conductores, porque esos usos quedan fuera del alcance.

## Agradecimientos

- A los integrantes del equipo, Dilson Lazaro Ospino, Daniel Esteban Molina Sánchez y Sebastian Paez Rojas, por su trabajo en datos, modelamiento y despliegue.
- Al docente y al equipo del *Programa de Formación en Machine Learning y Data Science* de la Universidad Nacional de Colombia, por la guía metodológica y la plantilla TDSP.
- A la New York City Taxi and Limousine Commission, por publicar los registros de viajes y el catálogo de zonas que hicieron posible el proyecto. El proyecto no tuvo patrocinadores ni financiación externa.
