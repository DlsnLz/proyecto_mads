"""Levanta la API de prediccion en local con uvicorn.

Uso:
    python scripts/deployment/main.py

Variables de entorno opcionales: HOST (127.0.0.1), PORT (8000), MODEL_PATH, API_KEY.
"""

import os
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(PROJECT_ROOT / "src"))

import uvicorn

from nombre_paquete.deployment.api import app


def main() -> None:
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    print(f"API disponible en http://{host}:{port} (documentacion en /docs)")
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
