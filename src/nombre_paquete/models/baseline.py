"""Modelo de referencia: regresion lineal con codificacion one-hot."""

from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from nombre_paquete.preprocessing.features import MODEL_FEATURES


def build_linear_baseline() -> Pipeline:
    """Regresion lineal sobre las cuatro entradas codificadas one-hot.

    Las zonas no vistas en entrenamiento se codifican como vector de ceros.
    """
    encoder = ColumnTransformer(
        [("onehot", OneHotEncoder(handle_unknown="ignore"), MODEL_FEATURES)]
    )
    return Pipeline([("encoder", encoder), ("regression", LinearRegression())])
