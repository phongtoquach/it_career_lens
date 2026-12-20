"""Use the Linear Regression dataset and feature encoding for both range models."""
import numpy as np
from sklearn.base import BaseEstimator, RegressorMixin, TransformerMixin, clone
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, MultiLabelBinarizer

from ..salary_lookup.train_salary_model import (
    DEFAULT_DB_PATH, FEATURES, clean_job_postings, create_tabular_encoder,
    get_tabular_features, load_job_postings, parse_province_ids, parse_skill_slugs,
)

MODEL_FEATURES = FEATURES
TARGETS = ["salary_min", "salary_max"]
BASE_FEATURES = [name for name in FEATURES if name != "province_ids"]


def dataset():
    return clean_job_postings(load_job_postings(DEFAULT_DB_PATH))


class SalaryRangeRegressor(RegressorMixin, BaseEstimator):
    """Hai pipeline độc lập, cùng trả về một khoảng lương theo VND/tháng."""

    def __init__(self, estimator):
        self.estimator = estimator

    def fit(self, X, y):
        self.models_ = {}
        self.target_samples_ = {}
        for target in TARGETS:
            known = y[target].notna()
            if not known.any():
                raise ValueError(f"Không có dữ liệu để học {target}")
            pipeline = make_pipeline(preprocessor(), clone(self.estimator))
            self.models_[target] = pipeline.fit(X.loc[known], y.loc[known, target])
            self.target_samples_[target] = int(known.sum())
        self.target_names_ = tuple(TARGETS)
        self.salary_unit_ = "VND/month"
        self.train_samples_ = int(y[TARGETS].notna().any(axis=1).sum())
        return self

    def predict_raw(self, X):
        return np.column_stack([self.models_[name].predict(X) for name in TARGETS])

    def predict(self, X):
        # Khi hai dự đoán bị đảo, đưa cả hai về trung điểm để giữ thứ tự min ≤ max.
        values = self.predict_raw(X)
        crossed = values[:, 0] > values[:, 1]
        values[crossed] = values[crossed].mean(axis=1, keepdims=True)
        return values


class MultiLabelColumn(TransformerMixin, BaseEstimator):
    """Learn province or skill columns from the training rows only."""

    def __init__(self, parse):
        self.parse = parse

    def fit(self, column, y=None):
        self.encoder_ = MultiLabelBinarizer(sparse_output=True).fit(column.map(self.parse))
        self.known_ = set(self.encoder_.classes_)
        return self

    def transform(self, column):
        # Labels absent from training have no column in the fitted model.
        return self.encoder_.transform(
            [label for label in self.parse(value) if label in self.known_]
            for value in column
        )


def preprocessor(features=MODEL_FEATURES):
    parsers = {"province_ids": parse_province_ids, "skill_slugs": parse_skill_slugs}
    tabular = make_pipeline(FunctionTransformer(get_tabular_features), create_tabular_encoder())
    columns = [name for name in features if name not in parsers]
    blocks = [("tabular", tabular, columns)]
    for name, parse in parsers.items():
        if name in features:
            blocks.append((name, MultiLabelColumn(parse), name))
    return ColumnTransformer(blocks, sparse_threshold=1.0)
