# Despliegue de modelos

## Infraestructura

- **Nombre del modelo:** `nyc-green-taxi-duration-mlp`. Es el perceptrón multicapa (MLP) con *embeddings* de zonas descrito en `docs/modeling/model_report.md`. El checkpoint es `artifacts/mlp_final.pt` (72 KB). En el Model Registry de MLflow está registrado con ese mismo nombre.
- **Plataforma de despliegue:** despliegue local. La API REST está hecha con FastAPI y se sirve con uvicorn en `http://127.0.0.1:8000`. El modelo se registra en MLflow, en una base SQLite local (`mlflow.db`) o en el servidor de MLflow que el equipo expone con ngrok.
- **Requisitos técnicos:**
  - Python 3.9 o superior. Se probó con Python 3.15.2 en Windows.
  - Bibliotecas, declaradas en `pyproject.toml`:

    | Paquete | Uso | Versión probada |
    |---|---|---|
    | torch (CPU) | Inferencia del MLP | 2.15.0 |
    | pandas, numpy | Construcción de las variables de entrada | 3.1.1 |
    | fastapi | API REST y validación con Pydantic | 0.168.0 |
    | uvicorn | Servidor ASGI | 0.57.0 |
    | mlflow (extra `registro`) | Registro del modelo en el Model Registry | 3.18.1 |
    | httpx (extra `pruebas`) | Prueba de humo con `TestClient` | 0.29.0 |

  - Hardware: solo CPU, sin GPU. El modelo se carga una vez al arrancar y cada predicción es una pasada de una red de dos capas ocultas (128 y 64 neuronas).
  - El checkpoint `artifacts/mlp_final.pt` debe estar presente. Se genera con `scripts/training/main.py`.
- **Requisitos de seguridad:**
  - **Autenticación:** si se define la variable `API_KEY`, `POST /predict` exige la cabecera `X-API-Key` con ese valor y responde 401 si falta o no coincide. La comparación se hace con `secrets.compare_digest`. Sin `API_KEY` la API queda abierta, lo que solo es aceptable en local.
  - **Exposición de red:** por defecto el servidor escucha en `127.0.0.1`, así que solo se puede usar desde el mismo equipo. Para exponerlo con ngrok se debe definir `API_KEY`. ngrok entrega la URL pública por HTTPS, de modo que el tráfico viaja cifrado.
  - **Validación de entrada:** Pydantic rechaza con 422 las zonas fuera del rango 1 a 263 (las zonas 264 y 265, desconocida y fuera de NYC, se excluyeron en la limpieza), las fechas mal formadas y los campos faltantes.
  - **Datos personales:** la API no recibe ni guarda datos de pasajeros. Solo recibe dos identificadores de zona y una fecha y hora.
  - **Secretos:** `API_KEY` y la URL de MLflow se pasan como variables de entorno y no se guardan en el repositorio. `.gitignore` excluye `*.env`, `credentials*`, `mlflow.db` y `mlruns/`.
  - **Integridad del modelo:** `load_mlp` usa `torch.load(weights_only=False)`, que puede ejecutar código contenido en el archivo. Por eso solo se deben cargar checkpoints generados por el propio equipo. `GET /health` informa el SHA-256 abreviado del checkpoint cargado para confirmar cuál está en servicio.
- **Diagrama de arquitectura:**

```mermaid
flowchart LR
    subgraph Entrenamiento["Entrenamiento (fase III)"]
        D[("data/processed<br/>green_trips_2024_h1_clean.parquet<br/>versionado con DVC")] --> T["scripts/training/main.py"]
        T --> A[("artifacts/mlp_final.pt")]
    end

    subgraph Registro["Registro (MLflow)"]
        A --> R["scripts/deployment/register_model.py"]
        R --> MR[("Model Registry<br/>nyc-green-taxi-duration-mlp<br/>SQLite local o servidor vía ngrok")]
    end

    subgraph Servicio["Servicio local"]
        A --> API["FastAPI + uvicorn<br/>src/nombre_paquete/deployment/api.py"]
        API --> H["GET /health"]
        API --> P["POST /predict"]
    end

    C["Cliente<br/>(curl, navegador /docs, Python)"] -- "JSON: zonas + fecha y hora<br/>cabecera X-API-Key" --> P
    P -- "duration_min, eta" --> C
```

  Flujo de una petición a `POST /predict`:
  1. Pydantic valida el cuerpo JSON y, si `API_KEY` está definida, se verifica la cabecera.
  2. La fecha y hora se lleva a hora local de Nueva York. Si llega con zona horaria se convierte a `America/New_York`; si llega sin zona se toma tal cual.
  3. Se calculan `pickup_hour` y `pickup_dayofweek`, las mismas variables que se usaron en el entrenamiento.
  4. `predict_mlp` codifica las zonas con el vocabulario del entrenamiento, calcula el seno y el coseno de la hora y del día, ejecuta la red y revierte la estandarización del objetivo.
  5. La respuesta incluye la duración en minutos y la ETA (hora de salida más la duración).

## Código de despliegue

- **Archivo principal:** `src/nombre_paquete/deployment/api.py`. Define la aplicación FastAPI, los esquemas de entrada y salida, la autenticación y los endpoints. Para levantarla en local se usa `scripts/deployment/main.py`.
- **Rutas de acceso a los archivos:**

  | Ruta | Contenido |
  |---|---|
  | `src/nombre_paquete/deployment/api.py` | Aplicación FastAPI: `GET /health` y `POST /predict` |
  | `src/nombre_paquete/models/mlp.py` | Arquitectura del MLP, `load_mlp` y `predict_mlp`, que la API reutiliza |
  | `src/nombre_paquete/preprocessing/features.py` | Vocabulario de zonas y codificación cíclica de hora y día |
  | `scripts/deployment/main.py` | Arranque del servidor uvicorn |
  | `scripts/deployment/register_model.py` | Registro del MLP como modelo `pyfunc` en el Model Registry de MLflow |
  | `scripts/deployment/smoke_test.py` | Prueba de humo de la API, sin levantar el servidor |
  | `artifacts/mlp_final.pt` | Pesos del MLP, vocabulario de zonas, configuración y media y desviación del objetivo |
  | `docs/modeling/metrics/test_metrics.json` | Métricas de marzo que se adjuntan al registro en MLflow |
  | `pyproject.toml` | Dependencias del proyecto |

- **Variables de entorno:**

  | Variable | Usada por | Valor por defecto | Descripción |
  |---|---|---|---|
  | `HOST` | `scripts/deployment/main.py` | `127.0.0.1` | Dirección en la que escucha el servidor |
  | `PORT` | `scripts/deployment/main.py` | `8000` | Puerto del servidor |
  | `MODEL_PATH` | `api.py` | `artifacts/mlp_final.pt` | Checkpoint que se carga al arrancar |
  | `API_KEY` | `api.py` | sin definir (API abierta) | Clave que se exige en la cabecera `X-API-Key` |
  | `MLFLOW_TRACKING_URI` | `register_model.py` | `sqlite:///mlflow.db` | Servidor de MLflow, por ejemplo la URL de ngrok |

## Documentación del despliegue

- **Instrucciones de instalación:**
  1. Clonar el repositorio y crear un entorno virtual en la raíz:
     ```powershell
     python -m venv .venv
     .venv\Scripts\Activate.ps1
     ```
  2. Instalar el paquete con las dependencias de despliegue, registro y pruebas:
     ```powershell
     pip install -e ".[registro,pruebas]"
     ```
     Para obtener los datos con DVC se agrega el extra `datos` y se ejecuta `dvc pull`. La API no necesita los datos, solo el checkpoint.
  3. Confirmar que existe `artifacts/mlp_final.pt`. Si no existe, generarlo con `python scripts/training/main.py`, que requiere `data/processed/green_trips_2024_h1_clean.parquet`.

- **Instrucciones de configuración:**
  1. Para usar la API solo en el mismo equipo no hace falta configurar nada.
  2. Para exigir autenticación, definir la clave antes de arrancar:
     ```powershell
     $env:API_KEY = "una-clave-larga-y-aleatoria"
     ```
  3. Para servir otro checkpoint, definir `MODEL_PATH`. Para cambiar el puerto, definir `PORT`.
  4. Para registrar el modelo en el servidor de MLflow del equipo, definir su URL antes de ejecutar el registro:
     ```powershell
     $env:MLFLOW_TRACKING_URI = "https://<subdominio>.ngrok-free.app"
     python scripts/deployment/register_model.py
     ```
     Sin `MLFLOW_TRACKING_URI`, el modelo se registra en `mlflow.db`, en la raíz del proyecto. Cada ejecución crea una nueva versión de `nyc-green-taxi-duration-mlp`. Para revisarla en la interfaz de MLflow: `mlflow ui --backend-store-uri sqlite:///mlflow.db`.

- **Instrucciones de uso:**
  1. Levantar la API:
     ```powershell
     python scripts/deployment/main.py
     ```
  2. Abrir `http://127.0.0.1:8000/docs` para ver la documentación interactiva (Swagger) y probar los endpoints desde el navegador.
  3. Consultar el estado del servicio:
     ```powershell
     curl.exe http://127.0.0.1:8000/health
     ```
     ```json
     {"status": "ok", "model_path": ".../artifacts/mlp_final.pt", "model_version": "a4d0badf2f9d", "known_zones": 246}
     ```
  4. Pedir una predicción. Los campos de entrada son `PULocationID` (zona de origen, de 1 a 263), `DOLocationID` (zona de destino, de 1 a 263) y `pickup_datetime` (fecha y hora de salida en ISO 8601):
     ```powershell
     curl.exe -X POST http://127.0.0.1:8000/predict `
       -H "Content-Type: application/json" `
       -H "X-API-Key: $env:API_KEY" `
       -d '{\"PULocationID\": 74, \"DOLocationID\": 75, \"pickup_datetime\": \"2024-03-15T08:30:00\"}'
     ```
     ```json
     {
       "duration_min": 9.38,
       "pickup_datetime": "2024-03-15T08:30:00",
       "eta": "2024-03-15T08:39:22.781525",
       "unseen_zones": [],
       "model_version": "a4d0badf2f9d"
     }
     ```
     `unseen_zones` lista las zonas de la petición que no aparecieron en el entrenamiento (enero y febrero de 2024). Para esas zonas el modelo usa un vector genérico y la estimación es menos confiable.
  5. Desde Python, el modelo registrado en MLflow también se puede cargar directamente. En este caso la entrada ya debe traer la hora y el día de la semana:
     ```python
     import mlflow, pandas as pd
     mlflow.set_tracking_uri("sqlite:///mlflow.db")
     model = mlflow.pyfunc.load_model("models:/nyc-green-taxi-duration-mlp/1")
     model.predict(pd.DataFrame({"PULocationID": [74], "DOLocationID": [75],
                                 "pickup_hour": [8], "pickup_dayofweek": [4]}))
     ```
  6. Códigos de respuesta: 200 si la predicción es correcta, 401 si la API key falta o no coincide y 422 si la entrada no es válida.

- **Instrucciones de mantenimiento:**
  1. **Verificación tras cada cambio:** ejecutar `python scripts/deployment/smoke_test.py`. La prueba comprueba que `/health` responde y que `/predict` da el mismo valor que `predict_mlp`. También verifica que una hora en UTC se convierte a la de Nueva York, que la zona 264 se rechaza y que la API key se exige cuando está definida.
  2. **Reentrenamiento:** cuando haya datos nuevos, se agregan con DVC y se ejecutan en orden `scripts/preprocessing/main.py`, `scripts/training/main.py` y `scripts/evaluation/main.py`. Si el nuevo modelo mejora el RMSE, se registra con `scripts/deployment/register_model.py`, que crea una nueva versión en el Model Registry, y se reinicia la API. El valor de `model_version` en `/health` cambia con cada checkpoint nuevo.
  3. **Reversión:** cada versión registrada en MLflow conserva su checkpoint. Para volver a una versión anterior, se descarga su artefacto (`mlflow artifacts download`) y se apunta `MODEL_PATH` a ese archivo, o se recupera `artifacts/mlp_final.pt` con DVC o Git.
  4. **Monitoreo:** el charter reserva los meses de abril a junio de 2024 para medir el *drift*. El seguimiento previsto compara el RMSE y el porcentaje de viajes con error de hasta 5 minutos de cada mes contra los de marzo (7,55 min y 79,0 %), además de la proporción de zonas no vistas. Ese análisis forma parte de la evaluación y la interpretación de resultados de la entrega final.
  5. **Dependencias:** las versiones probadas están en la tabla de requisitos técnicos. Al actualizar torch, se debe volver a ejecutar la prueba de humo, porque el checkpoint guarda el `state_dict` de PyTorch.
