"""Prueba HTTP del MLP en CPU. Ejecutar desde la raíz con Python 3.12.

python scripts/deployment/benchmark.py --quick    # comprueba el circuito, sin publicar datos
python scripts/deployment/benchmark.py            # genera el informe y el CSV por ronda
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import json
import math
import multiprocessing as mp
import os
import platform
import secrets
import socket
import statistics
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime
from http.client import HTTPConnection, HTTPException
from importlib.metadata import version
from pathlib import Path
from threading import Barrier, BrokenBarrierError
from time import perf_counter

import uvicorn

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "artifacts" / "mlp_final.pt"
OUT = ROOT / "docs" / "deployment"
CASES = ((1, 100), (5, 500), (10, 1000), (20, 1000))
ROUNDS = 3
TRIPS = [
    {"PULocationID": a, "DOLocationID": b, "pickup_datetime": when}
    for a, b, when in [
        (74, 75, "2024-03-15T08:30:00"),
        (74, 166, "2024-03-04T17:00:00"),
        (75, 74, "2024-03-09T12:45:00"),
        (166, 42, "2024-03-17T20:10:00"),
        (42, 75, "2024-03-26T06:20:00"),
    ]
]
BODIES = [json.dumps(t).encode() for t in TRIPS]


def worker(sock, count, index, ready, stop, key):
    """Cada proceso carga el mismo checkpoint y sirve el puerto local compartido."""
    if sys.platform == "win32":
        with sock as pipe:
            sock = socket.fromshare(pipe.recv_bytes())
    sys.path.insert(0, str(ROOT / "src"))
    os.environ.update(MODEL_PATH=str(MODEL), API_KEY=key)
    config = uvicorn.Config(
        "nombre_paquete.deployment.api:app", workers=count,
        log_level="warning", access_log=False, headers=[("X-Worker", str(index))],
    )
    server = uvicorn.Server(config)

    async def serve():
        task = asyncio.create_task(server.serve(sockets=[sock]))
        while not server.started and not task.done():
            await asyncio.sleep(0.05)
        if server.started:
            ready.set()
            while not stop.is_set() and not task.done():
                await asyncio.sleep(0.1)
        server.should_exit = True
        await task

    if sys.platform == "win32":
        # El bucle Proactor de Windows no permite compartir el mismo listener entre procesos.
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
            runner.run(serve())
    else:
        asyncio.run(serve())


@contextmanager
def local_api(count):
    """Usa un puerto libre de loopback. El servicio del usuario queda intacto."""
    ctx = mp.get_context("spawn")
    stop, children = ctx.Event(), []
    key = secrets.token_urlsafe(24)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen(128)
        try:
            for i in range(1, count + 1):
                ready = ctx.Event()
                # En Windows se duplica el socket para el PID del proceso de destino.
                endpoint, send = ctx.Pipe(duplex=False) if sys.platform == "win32" else (sock, None)
                p = ctx.Process(target=worker, args=(endpoint, count, i, ready, stop, key), daemon=True)
                p.start()
                children.append((p, ready))
                if send is not None:
                    endpoint.close()
                    with send:
                        send.send_bytes(sock.share(p.pid))
            until = perf_counter() + 90
            for p, ready in children:
                while not ready.wait(0.1):
                    if not p.is_alive() or perf_counter() > until:
                        raise RuntimeError("No inició un proceso de Uvicorn. Revisa el error anterior.")
            yield sock.getsockname(), {"Content-Type": "application/json", "X-API-Key": key}
            if not all(p.is_alive() for p, _ in children):
                raise RuntimeError("Un proceso dejó de responder durante la medición.")
        finally:
            stop.set()
            for p, _ in children:
                p.join(5)
                if p.is_alive():
                    p.terminate()
                    p.join(5)


def reference(address, headers, model_id):
    """Verifica el modelo y obtiene predicciones de control antes de medir."""
    conn = HTTPConnection(*address, timeout=10)
    try:
        conn.request("GET", "/health")
        resp = conn.getresponse()
        state = json.loads(resp.read())
        if resp.status != 200 or state["status"] != "ok" or state["model_version"] != model_id:
            raise RuntimeError("La versión activa no coincide con el checkpoint.")
        values = []
        for body in BODIES:
            conn.request("POST", "/predict", body, headers)
            resp = conn.getresponse()
            data = json.loads(resp.read())
            if resp.status != 200 or data["model_version"] != model_id or not data["duration_min"] > 0:
                raise RuntimeError("Falló la predicción de control.")
            values.append(data)
        return values
    finally:
        conn.close()


def measure(address, headers, expected, clients, total):
    """Un hilo por cliente, conexiones persistentes y una petición en vuelo por cliente."""
    start = []
    barrier = Barrier(clients, action=lambda: start.append(perf_counter()), timeout=30)

    def client(index):
        conn = HTTPConnection(*address, timeout=10)
        times, errors, hits = [], Counter(), Counter()
        try:
            # Un ciclo de cinco viajes calienta cada conexión antes de la barrera.
            for body in BODIES:
                conn.request("POST", "/predict", body, headers)
                response = conn.getresponse()
                response.read()
                if response.status != 200:
                    raise RuntimeError(f"Falló el calentamiento HTTP {response.status}")
            barrier.wait()
            for i in range(total // clients):
                k = (index + i) % len(BODIES)
                before = perf_counter()
                try:
                    conn.request("POST", "/predict", BODIES[k], headers)
                    response = conn.getresponse()
                    raw = response.read()
                    elapsed = (perf_counter() - before) * 1000
                    if response.status != 200:
                        errors[f"HTTP {response.status}"] += 1
                    elif json.loads(raw) != expected[k]:
                        errors["Respuesta distinta al control"] += 1
                    else:
                        times.append(elapsed)
                        hits[response.getheader("X-Worker", "?")] += 1
                except (OSError, HTTPException, ValueError) as exc:
                    errors[type(exc).__name__] += 1
                    conn.close()
            return times, errors, hits, perf_counter()
        except BrokenBarrierError:
            raise
        except Exception as exc:
            print(f"Error del cliente {index}: {exc!r}", flush=True)
            barrier.abort()
            raise
        finally:
            conn.close()

    if total % clients:
        raise ValueError("Cada cliente debe recibir igual número de viajes.")
    with ThreadPoolExecutor(max_workers=clients) as pool:
        samples = list(pool.map(client, range(clients)))
    times = [t for sample in samples for t in sample[0]]
    errors = sum((s[1] for s in samples), Counter())
    hits = sum((s[2] for s in samples), Counter())
    seconds = max(s[3] for s in samples) - start[0]
    return times, errors, hits, seconds


def summarize(data):
    """P95 por rango más próximo. Solo respuestas válidas suman trabajo útil."""
    times = sorted(t for sample in data for t in sample[0])
    errors = sum((s[1] for s in data), Counter())
    hits = sum((s[2] for s in data), Counter())
    seconds = sum(s[3] for s in data)
    if not times:
        raise RuntimeError(f"No hubo respuestas válidas. {dict(errors)}")
    return dict(
        solicitudes=len(times) + sum(errors.values()), validas=len(times), errores=sum(errors.values()),
        media_ms=round(statistics.mean(times), 3), p95_ms=round(times[math.ceil(0.95 * len(times)) - 1], 3),
        validas_s=round(len(times) / seconds, 3), segundos=round(seconds, 6),
        proceso_1=hits["1"], proceso_2=hits["2"], detalle_errores=json.dumps(dict(errors)),
    )


def run(quick):
    model_id = hashlib.sha256(MODEL.read_bytes()).hexdigest()[:12]
    results, rows, expected = {}, [], None
    for workers in (1, 2):
        print(f"Iniciando {workers} proceso(s) de Uvicorn...", flush=True)
        with local_api(workers) as (address, headers):
            control = reference(address, headers, model_id)
            if expected is not None and expected != control:
                raise RuntimeError("Las predicciones cambian entre configuraciones.")
            expected = control
            for r in range(1, 2 if quick else ROUNDS + 1):
                for clients, total in (CASES if r % 2 else CASES[::-1]):
                    sample = measure(address, headers, expected, clients, clients * 5 if quick else total)
                    results.setdefault((workers, clients), []).append(sample)
                    row = dict(procesos=workers, clientes=clients, ronda=r, **summarize([sample]))
                    rows.append(row)
                    print(f"  ronda {r}, concurrencia {clients:2}, {row['validas_s']:.1f} válidas/s, "
                          f"P95 {row['p95_ms']:.1f} ms, errores {row['errores']}", flush=True)
    summary = {key: summarize(samples) for key, samples in results.items()}
    for count in (1, 2):
        busiest = summary[count, 20]
        distribution = [busiest["proceso_1"], busiest["proceso_2"]][:count]
        print(f"Respuestas válidas por proceso con 20 clientes: {distribution}", flush=True)
        if not all(distribution):
            raise RuntimeError("Algún proceso no recibió tráfico. Repite la prueba.")
    if not quick:
        report(model_id, rows, summary)
    if any(item["errores"] for item in rows):
        raise SystemExit("Se detectaron errores. Revisa el detalle antes de publicar.")


def report(model_id, rows, summary):
    """Conserva las rondas individuales y calcula el resumen con todas las latencias."""
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "benchmark.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    from benchmark_plot import plot
    plot(summary, OUT / "figures" / "06_rendimiento.png")
    total = sum(r["solicitudes"] for r in rows)
    errors = sum(r["errores"] for r in rows)
    one, two = summary[1, 20], summary[2, 20]
    ratio = two["validas_s"] / one["validas_s"]
    result = (
        f"Con 20 clientes, dos procesos atendieron {two['validas_s']:.1f} solicitudes válidas por segundo "
        f"frente a {one['validas_s']:.1f} con uno. La relación de rendimiento fue de {ratio:.2f}×. "
        f"El P95 pasó de {one['p95_ms']:.1f} a {two['p95_ms']:.1f} ms. "
        f"Los dos procesos devolvieron {two['proceso_1']} y "
        f"{two['proceso_2']} respuestas válidas, respectivamente."
    )
    solo = summary[1, 1]
    doble = summary[2, 1]
    if two["validas_s"] > one["validas_s"] and two["p95_ms"] < one["p95_ms"]:
        result += " Para esta carga conviene usar dos procesos si hay memoria suficiente."
    result += (
        f" Con un solo cliente, el P95 fue de {solo['p95_ms']:.2f} ms con un proceso "
        f"y de {doble['p95_ms']:.2f} ms con dos. Conviene dimensionar según la concurrencia esperada."
    )
    if errors:
        result = "Hubo errores. Se debe revisar el CSV por ronda antes de elegir una configuración."

    lines = [
        "# Rendimiento de la API de duración de viajes",
        "",
        f"**{total - errors} de {total} respuestas válidas** en {len(rows)} rondas de medición. "
        f"Se registraron {errors} errores.",
        "",
        result, "",
        "![Rendimiento y latencia por número de clientes](figures/06_rendimiento.png)", "",
        "## Resultados por nivel de concurrencia", "",
        "| Clientes | Procesos | Solicitudes | Válidas | Errores | Media (ms) | P95 (ms) | Válidas/s |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for clients, _ in CASES:
        for count in (1, 2):
            m = summary[count, clients]
            lines.append(
                f"| {clients} | {count} | {m['solicitudes']} | {m['validas']} | {m['errores']} "
                f"| {m['media_ms']:.2f} | {m['p95_ms']:.2f} | {m['validas_s']:.1f} |"
            )
    lines += [
        "", "[Resultados de cada ronda en CSV](benchmark.csv)", "",
        "## Método y alcance", "",
        f"- Ejecución local del {datetime.now().astimezone().isoformat(timespec='seconds')}. "
        f"{platform.system()} {platform.release()}, {os.cpu_count()} CPU lógicas, "
        f"Python {platform.python_version()}, PyTorch {version('torch')}, "
        f"FastAPI {version('fastapi')} y Uvicorn {version('uvicorn')}.",
        f"- El cliente y los procesos de la API compartieron el equipo. Cada proceso cargó el "
        f"checkpoint `{model_id}`. Se verificaron la versión y las predicciones de control.",
        f"- Se probó primero un proceso y luego dos. Para cada configuración se hicieron {ROUNDS} rondas "
        "por nivel de concurrencia, alternando el orden ascendente y descendente de los niveles. "
        "Cada ronda incluyó 100, 500, 1000 o 1000 solicitudes para 1, 5, 10 o 20 clientes.",
        "- Cada cliente rotó entre cinco viajes y envió una solicitud a la vez por HTTP local con "
        "conexión persistente y clave temporal. Se excluyeron el arranque y cinco solicitudes "
        "de calentamiento por cliente y ronda.",
        "- Se contó como válida una respuesta HTTP 200 cuyo JSON completo coincidiera con el control "
        "del mismo viaje. Los fallos de transporte, el tiempo de espera de 10 s, los códigos distintos "
        "de 200 y las respuestas inconsistentes se contabilizaron como errores.",
        "- La latencia abarca el envío hasta la recepción del cuerpo completo. El P95 es el tiempo "
        "que cubre al menos al 95 % de las respuestas válidas agrupadas de las tres rondas. "
        "El rendimiento divide el total de respuestas válidas por la suma de los tiempos de cada ronda.",
        "- La prueba caracteriza estas solicitudes locales con el modelo en memoria. La distribución "
        "de conexiones entre procesos puede variar. El tráfico de Internet, el arranque en frío, "
        "Docker y la capacidad máxima de producción quedan fuera de la medición.", "",
        "## Reproducción", "",
        "Desde la raíz del repositorio, con las dependencias instaladas, ejecutar "
        "`python scripts/deployment/benchmark.py`. El comando actualiza este informe, el gráfico y "
        "el CSV. La opción `--quick` solo comprueba el funcionamiento.", "",
    ]
    (OUT / "rendimiento.md").write_text("\n".join(lines), encoding="utf-8")
    print("Informe en docs/deployment/rendimiento.md", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true", help="Prueba corta sin cambiar el informe.")
    run(parser.parse_args().quick)
