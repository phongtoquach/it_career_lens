import argparse
import os
import sqlite3
from math import ceil, isfinite
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy.sparse import hstack
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_pinball_loss
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import MultiLabelBinarizer, OneHotEncoder

from ..salary_dataset import load_job_postings


SALARY_LOOKUP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SALARY_LOOKUP_DIR.parent.parent
ENV_PATH = PROJECT_ROOT / ".env"
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "it_career_lens_db.db"
DEFAULT_OUTPUT_DIR = SALARY_LOOKUP_DIR / "artifacts"

CATEGORICAL_FEATURES = ["job_role_code", "job_level", "education_level_code"]
EXPERIENCE_FEATURE = "experience_min_years"
FEATURES = [
    "job_role_code",
    "job_level",
    EXPERIENCE_FEATURE,
    "province_ids",
    "education_level_code",
    "skill_slugs",
]

LOWER_QUANTILE = 0.10
UPPER_QUANTILE = 0.90
RANDOM_STATE = 42
CALIBRATION_FRACTION = 0.20
MIN_CALIBRATION_ROWS = 9


def load_usd_to_vnd_rate() -> float:
    raw_rate = os.getenv("USD_TO_VND_RATE")
    if raw_rate is None and ENV_PATH.is_file():
        from dotenv import dotenv_values

        print("[load_usd_to_vnd_rate] ENV_PATH la : ", ENV_PATH)
        raw_rate = dotenv_values(ENV_PATH).get("USD_TO_VND_RATE")
        print("[load_usd_to_vnd_rate] raw_rate lay ra tu file .env : ", raw_rate)

    message = "Hãy đặt USD_TO_VND_RATE là số dương hữu hạn trong .env ở thư mục gốc."
    try:
        rate = float(raw_rate)
    except (TypeError, ValueError) as error:
        raise ValueError(message) from error
    if not isfinite(rate) or rate <= 0:
        raise ValueError(message)

    print("[load_usd_to_vnd_rate] bien rate sau khi convert thanh float : ", rate)
    return rate


def clean_job_postings(postings: pd.DataFrame) -> pd.DataFrame:
    """Làm sạch theo từng tin và tính mức lương đại diện theo VND/tháng."""
    cleaned = postings.copy()

    for column in CATEGORICAL_FEATURES + ["salary_currency"]:
        cleaned[column] = cleaned[column].astype("string").str.strip().str.upper()
        cleaned[column] = cleaned[column].replace("", pd.NA)

    salary_columns = ["salary_min", "salary_max"]
    for column in salary_columns + [EXPERIENCE_FEATURE]:
        cleaned[column] = pd.to_numeric(cleaned[column], errors="coerce")
        cleaned[column] = cleaned[column].replace([float("inf"), -float("inf")], float("nan"))

    salary_min = cleaned["salary_min"]
    salary_max = cleaned["salary_max"]
    valid_range = salary_min.gt(0) & salary_max.ge(salary_min)
    valid_min_only = salary_min.gt(0) & salary_max.isna()
    valid_max_only = salary_max.gt(0) & salary_min.isna()
    valid_currency = cleaned["salary_currency"].isin(["VND", "USD"])
    valid_salary = valid_currency & (valid_range | valid_min_only | valid_max_only)
    cleaned = cleaned.loc[cleaned["job_role_code"].notna() & valid_salary].copy()

    usd_rows = cleaned["salary_currency"].eq("USD")
    if usd_rows.any():
        rate = load_usd_to_vnd_rate()
        cleaned[salary_columns] = cleaned[salary_columns].astype(float)
        converted = cleaned.loc[usd_rows, salary_columns] * rate
        if converted.isin([float("inf"), -float("inf")]).any().any():
            raise ValueError("Mức lương USD sau quy đổi vượt phạm vi số. Kiểm tra dữ liệu và tỷ giá.")
        cleaned.loc[usd_rows, salary_columns] = converted
        cleaned.loc[usd_rows, "salary_currency"] = "VND"

    experience = cleaned[EXPERIENCE_FEATURE]
    cleaned[EXPERIENCE_FEATURE] = experience.where(experience.ge(0))
    salary_min = cleaned["salary_min"]
    salary_max = cleaned["salary_max"]
    midpoint = salary_min / 2 + salary_max / 2
    cleaned["salary"] = midpoint.fillna(salary_min).fillna(salary_max)
    return cleaned


def parse_province_ids(value: str) -> list[int]:
    return list(dict.fromkeys(int(item) for item in value.split(",") if item.strip()))


def parse_skill_slugs(value: str) -> list[str]:
    slugs = [item.strip() for item in value.split(",")]
    return [slug for slug in slugs if slug]


def create_tabular_encoder() -> ColumnTransformer:
    return ColumnTransformer([
        ("categorical", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES),
        ("experience", SimpleImputer(strategy="median", add_indicator=True), [EXPERIENCE_FEATURE]),
    ])


def get_tabular_features(features: pd.DataFrame) -> pd.DataFrame:
    tabular = features[CATEGORICAL_FEATURES + [EXPERIENCE_FEATURE]].copy()
    for column in CATEGORICAL_FEATURES:
        tabular[column] = tabular[column].fillna("UNKNOWN")
    tabular[EXPERIENCE_FEATURE] = tabular[EXPERIENCE_FEATURE].astype(float)
    return tabular


def encode_features(artifact: dict, features: pd.DataFrame):
    """Dùng các bộ mã hóa đã fit để tạo ma trận đặc trưng CSR."""
    tabular = artifact["tabular_encoder"].transform(get_tabular_features(features))
    feature_blocks = [tabular]

    for column, encoder_key in (
        ("province_ids", "province_encoder"),
        ("skill_slugs", "skill_encoder"),
    ):
        encoder = artifact[encoder_key]
        known_values = set(encoder.classes_)
        values = features.get(column)
        if values is None:
            values = [()] * len(features)

        known_labels_per_row = [
            [label for label in labels if label in known_values]
            for labels in values
        ]
        feature_blocks.append(encoder.transform(known_labels_per_row))

    return hstack(feature_blocks, format="csr", dtype=np.float32)


def predict_salary_range(
    artifact: dict, features: pd.DataFrame
) -> tuple[np.ndarray, np.ndarray]:
    """Trả về hai mảng (lương dưới, lương trên) theo VND/tháng.

    province_ids và skill_slugs nhận danh sách, ví dụ [28] và ["php"].
    """
    lower, upper, _ = estimate_salary_bounds(artifact, features)
    return lower, upper


def estimate_salary_bounds(
    artifact: dict, features: pd.DataFrame
) -> tuple[np.ndarray, np.ndarray, int]:
    encoded = encode_features(artifact, features)
    p10 = artifact["lower_model"].predict(encoded)
    p90 = artifact["upper_model"].predict(encoded)
    crossing_count = np.count_nonzero(p10 > p90)
    lower = np.minimum(p10, p90)
    upper = np.maximum(p10, p90)

    calibration = artifact.get("calibration")
    if calibration is not None:
        lower = np.maximum(0, lower - calibration["lower_padding_vnd"])
        upper = upper + calibration["upper_padding_vnd"]
    return lower, upper, crossing_count


def calibration_padding(scores: np.ndarray, coverage: float) -> float:
    """Lấy phần tử theo hạng hiệu chỉnh conformal hữu hạn mẫu."""
    rank = ceil((len(scores) + 1) * coverage)
    padding = np.partition(scores, rank - 1)[rank - 1]
    return max(0.0, float(padding))


def train_salary_range_model(
    cleaned: pd.DataFrame, *, include_misses: bool = False
) -> tuple[dict, dict]:
    if len(cleaned) < 3:
        raise ValueError("Cần ít nhất 3 tin có lương hợp lệ để chia train/test.")

    cleaned = cleaned.reset_index(drop=True)
    features = cleaned[FEATURES].copy()
    features["province_ids"] = features["province_ids"].fillna("").map(parse_province_ids)
    features["skill_slugs"] = features["skill_slugs"].fillna("").map(parse_skill_slugs)
    X_train, X_test, y_train, y_test = train_test_split(
        features, cleaned["salary"], test_size=0.2, random_state=RANDOM_STATE
    )

    X_calibration = None
    if len(X_train) * CALIBRATION_FRACTION >= MIN_CALIBRATION_ROWS:
        X_train, X_calibration, y_train, y_calibration = train_test_split(
            X_train,
            y_train,
            test_size=CALIBRATION_FRACTION,
            random_state=RANDOM_STATE + 1,
        )

    tabular_encoder = create_tabular_encoder()
    tabular_encoder.fit(get_tabular_features(X_train))
    province_encoder = MultiLabelBinarizer(sparse_output=True)
    province_encoder.fit(X_train["province_ids"])
    skill_encoder = MultiLabelBinarizer(sparse_output=True)
    skill_encoder.fit(X_train["skill_slugs"])

    artifact = {
        "tabular_encoder": tabular_encoder,
        "province_encoder": province_encoder,
        "skill_encoder": skill_encoder,
    }
    X_train_encoded = encode_features(artifact, X_train)
    for model_key, quantile in (
        ("lower_model", LOWER_QUANTILE),
        ("upper_model", UPPER_QUANTILE),
    ):
        model = GradientBoostingRegressor(
            loss="quantile",
            alpha=quantile,
            max_depth=4,
            min_samples_leaf=12,
            n_estimators=150,
            learning_rate=0.05,
            random_state=RANDOM_STATE,
        )
        model.fit(X_train_encoded, y_train)
        artifact[model_key] = model

    if X_calibration is not None:
        lower, upper = predict_salary_range(artifact, X_calibration)
        observed_calibration = y_calibration.to_numpy()
        artifact["calibration"] = {
            "count": len(X_calibration),
            "lower_padding_vnd": calibration_padding(lower - observed_calibration, 1 - LOWER_QUANTILE),
            "upper_padding_vnd": calibration_padding(observed_calibration - upper, UPPER_QUANTILE),
        }

    lower, upper, crossing_count = estimate_salary_bounds(artifact, X_test)
    observed = y_test.to_numpy()
    below = observed < lower
    above = observed > upper
    missed = below | above
    metrics = {
        "test_count": len(X_test),
        "coverage": np.mean((lower <= observed) & (observed <= upper)),
        "below_count": np.count_nonzero(below),
        "above_count": np.count_nonzero(above),
        "mean_width_vnd": np.mean(upper - lower),
        "pinball_p10_vnd": mean_pinball_loss(y_test, lower, alpha=LOWER_QUANTILE),
        "pinball_p90_vnd": mean_pinball_loss(y_test, upper, alpha=UPPER_QUANTILE),
        "crossing_count": crossing_count,
    }
    if include_misses:
        report = cleaned.loc[X_test.index[missed]].copy()
        report["predicted_lower_vnd"] = lower[missed]
        report["predicted_upper_vnd"] = upper[missed]
        report["outside_range"] = np.where(below[missed], "BELOW_LOWER", "ABOVE_UPPER")
        report["distance_vnd"] = np.maximum(lower - observed, observed - upper)[missed]
        metrics["misses"] = report.sort_values("distance_vnd", ascending=False)

    return artifact, metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Huấn luyện khoảng lương P10–P90 từ SQLite.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH, help="Đường dẫn database SQLite")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="Thư mục đầu ra")
    parser.add_argument(
        "--export-misses", action="store_true", help="Xuất CSV các tin kiểm tra nằm ngoài khoảng dự đoán"
    )
    args = parser.parse_args()

    try:
        postings = load_job_postings(args.db)
    except (OSError, sqlite3.Error, pd.errors.DatabaseError) as error:
        parser.exit(1, f"Không đọc được dữ liệu SQLite. {error}\n")

    try:
        cleaned = clean_job_postings(postings)
        artifact, metrics = train_salary_range_model(cleaned, include_misses=args.export_misses)
    except (ValueError, ImportError) as error:
        parser.exit(1, f"Không thể huấn luyện model. {error}\n")

    models_dir = args.output_dir / "models"
    models_dir.mkdir(parents=True, exist_ok=True)
    model_path = models_dir / "salary_quantile.joblib"
    joblib.dump(artifact, model_path)

    print(f"Giữ lại {len(cleaned):,}/{len(postings):,} tin có vị trí và lương hợp lệ.")
    calibration = artifact.get("calibration")
    if calibration is None:
        print("Dữ liệu quá ít để hiệu chỉnh hai cận.")
    else:
        print(f"Số tin hiệu chỉnh: {calibration['count']:,}")
        print(f"Phần nới cận dưới: {calibration['lower_padding_vnd']:,.0f} VND/tháng")
        print(f"Phần nới cận trên: {calibration['upper_padding_vnd']:,.0f} VND/tháng")
    print(f"Số tin kiểm tra: {metrics['test_count']:,}")
    print(f"Tỷ lệ lương nằm trong khoảng: {metrics['coverage']:.1%} (mục tiêu 80%)")
    test_count = metrics["test_count"]
    below_count = metrics["below_count"]
    above_count = metrics["above_count"]
    print(f"Dưới cận dưới: {below_count:,}/{test_count:,} ({below_count / test_count:.1%})")
    print(f"Trên cận trên: {above_count:,}/{test_count:,} ({above_count / test_count:.1%})")
    print(f"Độ rộng trung bình: {metrics['mean_width_vnd']:,.0f} VND/tháng")
    print(f"Pinball loss P10: {metrics['pinball_p10_vnd']:,.0f} VND/tháng")
    print(f"Pinball loss P90: {metrics['pinball_p90_vnd']:,.0f} VND/tháng")
    print(f"Số tin có P10 > P90 trước khi sắp xếp: {metrics['crossing_count']:,}")
    print(f"Model và bộ mã hóa: {model_path.resolve()}")
    if args.export_misses:
        report_path = args.output_dir / "datasets" / "salary_quantile_misses.csv"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        metrics["misses"].to_csv(report_path, index=False, encoding="utf-8-sig")
        print(f"CSV các tin nằm ngoài khoảng: {report_path.resolve()}")


if __name__ == "__main__":
    main()
