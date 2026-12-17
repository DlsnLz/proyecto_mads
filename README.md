# Predicción de la duración de viajes en taxis verdes de Nueva York

[![CI](https://github.com/DlsnLz/proyecto_mads/actions/workflows/ci.yml/badge.svg)](https://github.com/DlsnLz/proyecto_mads/actions/workflows/ci.yml)

Proyecto aplicado del *Programa de Formación en Machine Learning y Data Science* de la
Universidad Nacional de Colombia, desarrollado sobre la plantilla
[TDSP](https://github.com/mindlab-unal/tdsp_template).

Cuando un pasajero aborda un taxi verde e indica su destino, quiere saber cuánto tardará en
llegar. El proyecto estima la duración del trayecto en minutos a partir de **la zona de
origen, la zona de destino, la hora y el día de la semana**, es decir, solo con información
disponible en el momento de abordar. Al sumar esa duración a la hora de salida se obtiene la
hora estimada de llegada (ETA).

## Resultados

Evaluación sobre marzo de 2024 (53.362 viajes), entrenando con enero y febrero:

| Modelo | RMSE (min) | MAE (min) | Viajes con error ≤ 5 min |
|---|---:|---:|---:|
| Regresión lineal (*one-hot* de zonas) | 8,95 | 5,09 | 67,3 % |
| **MLP con *embeddings* de zonas** | **7,55** | **3,90** | **79,0 %** |

El MLP reduce el RMSE un 15,7 % frente a la línea base. El detalle está en
[`docs/modeling/model_report.md`](docs/modeling/model_report.md).

## Estructura

| Carpeta | Contenido |
|---|---|
| `src/nombre_paquete/` | Código del proyecto: limpieza, variables, modelos, evaluación y API |
| `scripts/` | Scripts ejecutables, uno por etapa del pipeline |
| `docs/` | Documentación TDSP: negocio, datos, modelamiento, despliegue y reporte final |
| `artifacts/` | Modelos entrenados (`mlp_final.pt`, `linear_baseline.joblib`) |
| `data/` | Datos versionados con DVC (no viven en Git) |
| `tests/` | Pruebas automáticas de la API y del pipeline (limpieza, variables, métricas y drift) |

## Instalación

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[datos,registro,pruebas]"
```

Los datos se obtienen con DVC (`dvc pull`). Si no se tiene acceso al remoto de DVC, se pueden
descargar del portal público de la TLC con `python scripts/data_acquisition/main.py --download`;
los archivos son idénticos (mismo MD5) a los versionados. Para levantar la API no hacen falta: basta el
checkpoint `artifacts/mlp_final.pt`, que está versionado en el repositorio.

## Pipeline

Los scripts se ejecutan en este orden desde la raíz:

```powershell
python scripts/data_acquisition/main.py --download  # descarga (si faltan) y audita los Parquet de la TLC
python scripts/preprocessing/main.py      # limpieza y variables derivadas
python scripts/eda/main.py                # figuras del análisis exploratorio
python scripts/training/main.py           # entrena la línea base y el MLP
python scripts/evaluation/main.py         # métricas sobre marzo
python scripts/evaluation/drift.py        # monitoreo de desempeño y drift, abril a junio
python scripts/evaluation/log_experiments.py  # registra validación, evaluación y monitoreo en MLflow
python scripts/deployment/register_model.py   # registra el MLP final en el Model Registry
```

Para revisar los experimentos en la interfaz de MLflow:

```powershell
mlflow ui --backend-store-uri sqlite:///mlflow.db
```

## API de predicción

```powershell
python scripts/deployment/main.py
```

La documentación interactiva queda en `http://127.0.0.1:8000/docs`.

```powershell
curl.exe -X POST http://127.0.0.1:8000/predict `
  -H "Content-Type: application/json" `
  -d '{\"PULocationID\": 74, \"DOLocationID\": 75, \"pickup_datetime\": \"2024-03-15T08:30:00\"}'
```

```json
{"duration_min": 9.38, "eta": "2024-03-15T08:39:22", "unseen_zones": [], "model_version": "a4d0badf2f9d"}
```

También se puede levantar en contenedor:

```powershell
docker build -t nyc-taxi-eta .
docker run --rm -p 8000:8000 nyc-taxi-eta
```

Las variables de entorno disponibles están en `.env.example`. El despliegue completo, con
costos, escalabilidad y mantenimiento, se documenta en
[`docs/deployment/deploymentdoc.md`](docs/deployment/deploymentdoc.md).

## Pruebas

```powershell
pytest
```

Se ejecutan también en GitHub Actions en cada *push* y *pull request* a `main`.

## Documentación

- [Project charter](docs/business_understanding/project_charter.md) — problema, alcance, equipo y presupuesto
- [Definición de datos](docs/data/data_definition.md) y [diccionario](docs/data/data_dictionary.md)
- [Resumen de datos y EDA](docs/data/data_summary.md)
- [Modelos de línea base](docs/modeling/baseline_models.md) y [reporte del modelo final](docs/modeling/model_report.md)
- [Despliegue](docs/deployment/deploymentdoc.md)
- [Reporte de salida](docs/acceptance/exit_report.md)

## Equipo

| Integrante | Formación |
|---|---|
| Dilson Lazaro Ospino | Estadístico e ingeniero de sistemas |
| Daniel Esteban Molina Sánchez | Ingeniero de ciencias computacionales |
| Sebastian Paez Rojas | Ingeniero químico |

## Datos

Viajes de taxis verdes de enero a junio de 2024 publicados por la
[NYC Taxi & Limousine Commission](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page),
junto con el catálogo oficial de zonas `taxi_zone_lookup.csv`. Abril a junio se reservan para
el monitoreo de *drift*.
