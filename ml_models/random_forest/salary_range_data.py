"""Use the Linear Regression dataset and feature encoding for both range models."""
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, MultiLabelBinarizer

from ..salary_lookup.train_salary_model import (
    DEFAULT_DB_PATH, FEATURES, clean_job_postings, create_tabular_encoder,
    get_tabular_features, load_job_postings, parse_province_ids, parse_skill_slugs,
)

MODEL_FEATURES = FEATURES
BASE_FEATURES = [name for name in FEATURES if name != "province_ids"]


def dataset():
    return clean_job_postings(load_job_postings(DEFAULT_DB_PATH))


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
