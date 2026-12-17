"""Monitoreo de drift: compara la distribucion de cada mes con la de entrenamiento."""

from __future__ import annotations

import numpy as np
import pandas as pd

# Umbrales habituales del indice de estabilidad poblacional (PSI).
PSI_MODERATE = 0.10
PSI_HIGH = 0.25
_EPS = 1e-4


def psi(reference: pd.Series, current: pd.Series, categories=None) -> float:
    """Indice de estabilidad poblacional entre dos variables discretas.

    PSI = sum((p_actual - p_ref) * ln(p_actual / p_ref)). Las categorias ausentes en
    un lado reciben una proporcion minima para evitar divisiones por cero.
    """
    if categories is None:
        categories = sorted(set(reference.unique()) | set(current.unique()))
    p_ref = reference.value_counts(normalize=True).reindex(categories, fill_value=0).to_numpy()
    p_cur = current.value_counts(normalize=True).reindex(categories, fill_value=0).to_numpy()
    p_ref = np.clip(p_ref, _EPS, None)
    p_cur = np.clip(p_cur, _EPS, None)
    return float(np.sum((p_cur - p_ref) * np.log(p_cur / p_ref)))


def psi_level(value: float) -> str:
    if value < PSI_MODERATE:
        return "estable"
    if value < PSI_HIGH:
        return "moderado"
    return "alto"


def duration_bins(reference: pd.Series, n_bins: int = 10) -> np.ndarray:
    """Cortes por deciles de la duracion de referencia, abiertos en los extremos."""
    edges = np.unique(np.quantile(reference, np.linspace(0, 1, n_bins + 1)))
    edges[0], edges[-1] = -np.inf, np.inf
    return edges


def binned(series: pd.Series, edges: np.ndarray) -> pd.Series:
    return pd.Series(pd.cut(series, edges, labels=False, include_lowest=True), index=series.index)
