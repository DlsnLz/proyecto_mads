"""Perceptron multicapa con embeddings para las zonas de origen y destino."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from torch import nn
from nombre_paquete.evaluation.metrics import regression_metrics
from nombre_paquete.preprocessing.features import (
    TARGET,
    ZoneVocabulary,
    cyclic_time_features,
)


@dataclass
class MLPConfig:
    emb_dim: int = 16
    hidden: tuple = (64, 32)
    dropout: float = 0.1
    lr: float = 1e-3
    batch_size: int = 512
    seed: int = 42


class ZoneEmbeddingMLP(nn.Module):
    """Un vector aprendido por zona (origen y destino comparten tabla) mas cuatro variables temporales."""

    def __init__(self, n_zones: int, emb_dim: int, hidden: tuple, dropout: float) -> None:
        super().__init__()
        self.zone_embedding = nn.Embedding(n_zones, emb_dim)
        layers: list[nn.Module] = []
        in_dim = 2 * emb_dim + 4
        for width in hidden:
            layers += [nn.Linear(in_dim, width), nn.ReLU(), nn.Dropout(dropout)]
            in_dim = width
        layers.append(nn.Linear(in_dim, 1))
        self.head = nn.Sequential(*layers)

    def forward(self, zones: torch.Tensor, time_feats: torch.Tensor) -> torch.Tensor:
        embedded = self.zone_embedding(zones).flatten(1)
        return self.head(torch.cat([embedded, time_feats], dim=1)).squeeze(1)


@dataclass
class MLPBundle:
    """Modelo entrenado junto con los parametros necesarios para predecir."""

    model: ZoneEmbeddingMLP
    vocab: ZoneVocabulary
    y_mean: float
    y_std: float
    config: MLPConfig
    val_rmse_history: list = field(default_factory=list)


def _to_tensors(df: pd.DataFrame, vocab: ZoneVocabulary):
    zones = np.column_stack(
        [vocab.encode(df["PULocationID"]), vocab.encode(df["DOLocationID"])]
    )
    time = cyclic_time_features(df["pickup_hour"], df["pickup_dayofweek"])
    return torch.as_tensor(zones, dtype=torch.long), torch.as_tensor(time)


def predict_mlp(bundle: MLPBundle, df: pd.DataFrame) -> np.ndarray:
    """Devuelve la duracion estimada en minutos."""
    zones, time = _to_tensors(df, bundle.vocab)
    bundle.model.eval()
    with torch.no_grad():
        scaled = bundle.model(zones, time).numpy()
    return scaled * bundle.y_std + bundle.y_mean


def fit_mlp(
    df_train: pd.DataFrame,
    config: MLPConfig,
    n_epochs: int,
    df_val: pd.DataFrame | None = None,
) -> MLPBundle:
    """Entrena el MLP durante `n_epochs`.

    Si se entrega `df_val`, registra el RMSE en minutos de validacion en cada epoca.
    """
    torch.manual_seed(config.seed)
    np.random.seed(config.seed)

    vocab = ZoneVocabulary(pd.concat([df_train["PULocationID"], df_train["DOLocationID"]]))
    y_mean = float(df_train[TARGET].mean())
    y_std = float(df_train[TARGET].std())

    zones, time = _to_tensors(df_train, vocab)
    target = torch.as_tensor(
        ((df_train[TARGET].to_numpy() - y_mean) / y_std), dtype=torch.float32
    )

    model = ZoneEmbeddingMLP(vocab.size, config.emb_dim, config.hidden, config.dropout)
    optimizer = torch.optim.Adam(model.parameters(), lr=config.lr)
    loss_fn = nn.MSELoss()
    generator = torch.Generator().manual_seed(config.seed)

    bundle = MLPBundle(model, vocab, y_mean, y_std, config)
    n = len(target)
    for _ in range(n_epochs):
        model.train()
        order = torch.randperm(n, generator=generator)
        for start in range(0, n, config.batch_size):
            idx = order[start : start + config.batch_size]
            optimizer.zero_grad()
            loss = loss_fn(model(zones[idx], time[idx]), target[idx])
            loss.backward()
            optimizer.step()

        if df_val is not None:
            pred = predict_mlp(bundle, df_val)
            rmse = float(np.sqrt(np.mean((pred - df_val[TARGET].to_numpy()) ** 2)))
            bundle.val_rmse_history.append(rmse)
    return bundle


def save_mlp(bundle: MLPBundle, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "state_dict": bundle.model.state_dict(),
            "zone_ids": bundle.vocab.zone_ids,
            "config": asdict(bundle.config),
            "y_mean": bundle.y_mean,
            "y_std": bundle.y_std,
        },
        path,
    )


def load_mlp(path: Path) -> MLPBundle:
    checkpoint = torch.load(path, weights_only=False)
    config = MLPConfig(**checkpoint["config"])
    vocab = ZoneVocabulary(checkpoint["zone_ids"])
    model = ZoneEmbeddingMLP(vocab.size, config.emb_dim, tuple(config.hidden), config.dropout)
    model.load_state_dict(checkpoint["state_dict"])
    return MLPBundle(model, vocab, checkpoint["y_mean"], checkpoint["y_std"], config)
