# Rendimiento de la API de duración de viajes

**15600 de 15600 respuestas válidas** en 24 rondas de medición. Se registraron 0 errores.

Con 20 clientes, dos procesos atendieron 602.6 solicitudes válidas por segundo frente a 369.2 con uno. La relación de rendimiento fue de 1.63×. El P95 pasó de 67.9 a 38.8 ms. Los dos procesos devolvieron 1300 y 1700 respuestas válidas, respectivamente. Para esta carga conviene usar dos procesos si hay memoria suficiente. Con un solo cliente, el P95 fue de 3.69 ms con un proceso y de 4.24 ms con dos. Conviene dimensionar según la concurrencia esperada.

![Rendimiento y latencia por número de clientes](figures/06_rendimiento.png)

## Resultados por nivel de concurrencia

| Clientes | Procesos | Solicitudes | Válidas | Errores | Media (ms) | P95 (ms) | Válidas/s |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | 300 | 300 | 0 | 3.04 | 3.69 | 326.6 |
| 1 | 2 | 300 | 300 | 0 | 3.18 | 4.24 | 312.3 |
| 5 | 1 | 1500 | 1500 | 0 | 14.89 | 20.83 | 333.6 |
| 5 | 2 | 1500 | 1500 | 0 | 9.55 | 14.41 | 443.7 |
| 10 | 1 | 3000 | 3000 | 0 | 27.43 | 35.55 | 360.3 |
| 10 | 2 | 3000 | 3000 | 0 | 19.30 | 29.48 | 450.1 |
| 20 | 1 | 3000 | 3000 | 0 | 53.36 | 67.91 | 369.2 |
| 20 | 2 | 3000 | 3000 | 0 | 29.13 | 38.76 | 602.6 |

[Resultados de cada ronda en CSV](benchmark.csv)

## Método y alcance

- Ejecución local del 2026-12-16T19:38:48-05:00. Windows 11, 28 CPU lógicas, Python 3.12.10, PyTorch 2.16.0+cpu, FastAPI 0.168.1 y Uvicorn 0.58.0.
- El cliente y los procesos de la API compartieron el equipo. Cada proceso cargó el checkpoint `a4d0badf2f9d`. Se verificaron la versión y las predicciones de control.
- Se probó primero un proceso y luego dos. Para cada configuración se hicieron 3 rondas por nivel de concurrencia, alternando el orden ascendente y descendente de los niveles. Cada ronda incluyó 100, 500, 1000 o 1000 solicitudes para 1, 5, 10 o 20 clientes.
- Cada cliente rotó entre cinco viajes y envió una solicitud a la vez por HTTP local con conexión persistente y clave temporal. Se excluyeron el arranque y cinco solicitudes de calentamiento por cliente y ronda.
- Se contó como válida una respuesta HTTP 200 cuyo JSON completo coincidiera con el control del mismo viaje. Los fallos de transporte, el tiempo de espera de 10 s, los códigos distintos de 200 y las respuestas inconsistentes se contabilizaron como errores.
- La latencia abarca el envío hasta la recepción del cuerpo completo. El P95 es el tiempo que cubre al menos al 95 % de las respuestas válidas agrupadas de las tres rondas. El rendimiento divide el total de respuestas válidas por la suma de los tiempos de cada ronda.
- La prueba caracteriza estas solicitudes locales con el modelo en memoria. La distribución de conexiones entre procesos puede variar. El tráfico de Internet, el arranque en frío, Docker y la capacidad máxima de producción quedan fuera de la medición.

## Reproducción

Desde la raíz del repositorio, con las dependencias instaladas, ejecutar `python scripts/deployment/benchmark.py`. El comando actualiza este informe, el gráfico y el CSV. La opción `--quick` solo comprueba el funcionamiento.
