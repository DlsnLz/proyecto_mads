"""Descarga, carga y auditoria de los archivos crudos de la TLC."""

import hashlib
from pathlib import Path
import urllib.request

import pandas as pd

EXPECTED_PARQUET_FILES = [
    f"green_tripdata_2024-{month:02d}.parquet" for month in range(1, 7)
]
ZONE_LOOKUP_FILE = "taxi_zone_lookup.csv"

# Portal publico de la TLC (https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page).
TLC_TRIP_URL = "https://d37ci6vzurychx.cloudfront.net/trip-data/{filename}"
TLC_ZONE_URL = "https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv"


def file_md5(path: Path) -> str:
    digest = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_raw_files(raw_dir: Path, overwrite: bool = False) -> list[Path]:
    """Descarga los Parquet de enero a junio de 2024 y el catalogo de zonas.

    Alternativa a `dvc pull` para quien no tenga acceso al remoto de DVC. Los archivos
    publicados por la TLC tienen el mismo MD5 que los registrados en `data/raw.dvc`.
    Solo descarga los archivos que falten, salvo que `overwrite` sea True.
    """
    raw_dir.mkdir(parents=True, exist_ok=True)
    targets = [(TLC_TRIP_URL.format(filename=f), raw_dir / f) for f in EXPECTED_PARQUET_FILES]
    targets.append((TLC_ZONE_URL, raw_dir / ZONE_LOOKUP_FILE))

    downloaded = []
    for url, path in targets:
        if path.exists() and not overwrite:
            continue
        tmp = path.with_suffix(path.suffix + ".part")
        urllib.request.urlretrieve(url, tmp)
        tmp.replace(path)
        downloaded.append(path)
    return downloaded


def load_raw_trips(raw_dir: Path) -> pd.DataFrame:
    """Carga y concatena los archivos Parquet de enero a junio de 2024."""
    frames = []
    for filename in EXPECTED_PARQUET_FILES:
        file_path = raw_dir / filename
        if not file_path.exists():
            raise FileNotFoundError(
                f"No se encontró {file_path}. Ejecuta 'dvc pull' o "
                "'python scripts/data_acquisition/main.py --download'."
            )
        frames.append(pd.read_parquet(file_path))
    return pd.concat(frames, ignore_index=True)


def load_zone_lookup(raw_dir: Path) -> pd.DataFrame:
    """Carga el catálogo oficial de zonas TLC."""
    lookup_path = raw_dir / ZONE_LOOKUP_FILE
    if not lookup_path.exists():
        raise FileNotFoundError(
            f"No se encontró {lookup_path}. Ejecuta 'dvc pull' o "
            "'python scripts/data_acquisition/main.py --download'."
        )
    return pd.read_csv(lookup_path)


def extract_schema_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Devuelve nombre de columna, tipo de dato, nulos y porcentaje de nulos."""
    return pd.DataFrame(
        {
            "Columna": df.columns,
            "Tipo": [str(dtype) for dtype in df.dtypes],
            "Nulos": df.isna().sum().values,
            "Porcentaje_Nulos": (df.isna().mean() * 100).round(2).values,
        }
    )
