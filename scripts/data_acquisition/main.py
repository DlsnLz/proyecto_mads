"""Obtiene y audita los datos crudos de taxis verdes (enero a junio de 2024).

Uso:
    dvc pull                                       # opcion 1: remoto de DVC del equipo
    python scripts/data_acquisition/main.py --download   # opcion 2: portal publico de la TLC
    python scripts/data_acquisition/main.py              # solo auditoria

Con --download se bajan los archivos que falten desde el portal de la TLC. Los archivos
publicados tienen el mismo MD5 que los versionados con DVC; la auditoria imprime el MD5
de cada archivo para poder comprobarlo.
"""

import argparse
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(PROJECT_ROOT / "src"))

from nombre_paquete.database.loader import (
    EXPECTED_PARQUET_FILES,
    ZONE_LOOKUP_FILE,
    download_raw_files,
    extract_schema_summary,
    file_md5,
    load_raw_trips,
    load_zone_lookup,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--download", action="store_true",
                        help="Descarga los archivos faltantes desde el portal de la TLC.")
    args = parser.parse_args()
    raw_dir = PROJECT_ROOT / "data" / "raw"

    if args.download:
        print("=== DESCARGA DESDE EL PORTAL DE LA TLC ===")
        downloaded = download_raw_files(raw_dir)
        print(f"Archivos descargados: {len(downloaded)}")

    print("=== AUDITORÍA DE ADQUISICIÓN DE DATOS ===")
    for name in EXPECTED_PARQUET_FILES + [ZONE_LOOKUP_FILE]:
        print(f"  {name}  md5={file_md5(raw_dir / name)}")

    df_raw = load_raw_trips(raw_dir)
    df_zones = load_zone_lookup(raw_dir)
    print(f"\nTotal registros crudos (ene-jun 2024): {len(df_raw):,}")
    print(f"Total zonas en catálogo TLC: {len(df_zones):,}\n")
    print(extract_schema_summary(df_raw).to_string(index=False))


if __name__ == "__main__":
    main()
