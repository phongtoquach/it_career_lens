from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy.sparse import hstack


CATEGORICAL_COLUMNS = ("job_role_code", "job_level", "education_level_code")
EXPERIENCE_COLUMN = "experience_min_years"


def load_models(directory):
    directory = Path(directory)
    return {
        "ridge": joblib.load(directory / "salary_ridge_log.joblib"),
        "quantile": joblib.load(directory / "salary_quantile.joblib"),
    }


def supported_values(models):
    supported = []
    for artifact in models.values():
        encoder = artifact["tabular_encoder"].named_transformers_["categorical"]
        values = dict(zip(CATEGORICAL_COLUMNS, map(set, encoder.categories_), strict=True))
        values["province_ids"] = set(artifact["province_encoder"].classes_)
        values["skill_slugs"] = set(artifact["skill_encoder"].classes_)
        supported.append(values)
    return {column: supported[0][column] & supported[1][column] for column in supported[0]}


def encode_features(artifact, rows, *, dtype=None):
    # Preserve the feature order and missing-value conventions used in training.
    features = pd.DataFrame(rows)
    tabular = features[[*CATEGORICAL_COLUMNS, EXPERIENCE_COLUMN]].copy()
    for column in CATEGORICAL_COLUMNS:
        tabular[column] = tabular[column].fillna("UNKNOWN")
    tabular[EXPERIENCE_COLUMN] = tabular[EXPERIENCE_COLUMN].astype(float)

    return hstack(
        [
            artifact["tabular_encoder"].transform(tabular),
            artifact["province_encoder"].transform(features["province_ids"]),
            artifact["skill_encoder"].transform(features["skill_slugs"]),
        ],
        format="csr",
        dtype=dtype,
    )


def predict_salary(artifact, rows):
    predictions = artifact["model"].predict(encode_features(artifact, rows))
    if not np.isfinite(predictions).all():
        raise ArithmeticError("Salary model produced a non-finite prediction")
    return [round(max(float(value), 0)) for value in predictions]


def predict_salary_range(artifact, row):
    encoded = encode_features(artifact, [row], dtype=np.float32)
    first = float(artifact["lower_model"].predict(encoded)[0])
    second = float(artifact["upper_model"].predict(encoded)[0])
    if not np.isfinite([first, second]).all():
        raise ArithmeticError("Salary model produced a non-finite prediction")
    lower, upper = sorted([first, second])
    calibration = artifact.get("calibration")
    if calibration is not None:
        lower = max(0, lower - calibration["lower_padding_vnd"])
        upper += calibration["upper_padding_vnd"]
    return round(lower), round(upper)

