"""Figura reproducible del informe de rendimiento del servicio HTTP."""

from pathlib import Path


def plot(summary: dict, path: Path) -> None:
    from matplotlib.figure import Figure
    from matplotlib.patches import Patch

    colors = ["#355773", "#00796D"]
    levels = sorted({c for _, c in summary})
    fig = Figure(figsize=(11.5, 5), dpi=155, facecolor="white")
    axes = fig.subplots(1, 2)
    fig.subplots_adjust(top=0.73, bottom=0.18, left=0.055, right=0.985, wspace=0.18)
    fig.text(0.025, 0.912, "Predicción de viajes en CPU", weight="bold", color="#163149", size=17)
    fig.text(0.025, 0.849, "POST /predict   ·   HTTP local   ·   Tres rondas por configuración",
             color="#52697B", size=10.5)
    fig.legend(handles=[Patch(color=col, label=lbl) for col, lbl in
                         zip(colors, ["1 proceso", "2 procesos"])],
               loc="upper right", bbox_to_anchor=(0.99, 0.965), ncol=2, frameon=False)
    specs = [("validas_s", "Respuestas válidas por segundo", "Mayor es mejor"),
             ("p95_ms", "Latencia P95 en milisegundos", "Menor es mejor")]
    for ax, (key, title, hint) in zip(axes, specs):
        top = max(m[key] for m in summary.values())
        ax.set_ylim(0, top * 1.22)
        ax.set_title(title, loc="left", size=12, weight="bold", color="#163149", pad=11)
        for count, color, offset in zip([1, 2], colors, [-0.19, 0.19]):
            ys = [summary[count, c][key] for c in levels]
            bars = ax.bar([i + offset for i in range(len(levels))], ys, width=0.355, color=color)
            labels = [f"{v:.1f}" if key == "p95_ms" else f"{v:.0f}" for v in ys]
            ax.bar_label(bars, labels=labels, padding=4, color=color, size=9, weight="bold")
        ax.set_xticks(range(len(levels)), labels=levels)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#E4EBF0", linewidth=0.8)
        ax.tick_params(length=0, labelsize=9, labelcolor="#496175")
        ax.set_xlabel("Clientes simultáneos", labelpad=9, color="#496175")
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.text(0, -0.265, hint, transform=ax.transAxes, size=10, color="#163149")
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
