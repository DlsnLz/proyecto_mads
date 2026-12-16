# Imagen del servicio de prediccion de duracion de viajes en taxis verdes de NYC.
#
#   docker build -t nyc-taxi-eta .
#   docker run --rm -p 8000:8000 -e API_KEY=una-clave-larga nyc-taxi-eta
#
# La imagen incluye el checkpoint del modelo, de modo que el contenedor no necesita
# ni los datos ni DVC para responder predicciones.

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# PyTorch en su version de CPU: evita descargar las dependencias de CUDA, que
# multiplicarian el tamano de la imagen sin aportar nada en inferencia.
RUN pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.2,<3"

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install .

COPY artifacts/mlp_final.pt ./artifacts/mlp_final.pt

ENV MODEL_PATH=/app/artifacts/mlp_final.pt \
    PORT=8000

EXPOSE 8000

# Sin curl en la imagen slim: la comprobacion se hace con la biblioteca estandar.
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request,os,sys; sys.exit(0 if urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/health').status==200 else 1)"

# Dos workers para aprovechar mas de un nucleo. Cada worker carga su propia copia
# de PyTorch (~300 MB de RAM), asi que conviene ajustarlo al tamano de la maquina.
CMD ["sh", "-c", "uvicorn nombre_paquete.deployment.api:app --host 0.0.0.0 --port ${PORT} --workers 2"]
