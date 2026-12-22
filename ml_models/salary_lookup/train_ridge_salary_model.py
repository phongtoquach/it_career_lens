import warnings

import argparse
import os
import sqlite3
from math import isfinite
from pathlib import Path
from statistics import mean

import joblib
import numpy as np
import pandas as pd
from scipy.sparse import hstack
from sklearn.compose import ColumnTransformer, TransformedTargetRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error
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


def predict_salary(artifact: dict, features: pd.DataFrame):
    """Dự đoán VND/tháng với list ID tỉnh và list slug kỹ năng."""
    tabular = artifact["tabular_encoder"].transform(get_tabular_features(features))
    provinces = artifact["province_encoder"].transform(features["province_ids"])
    feature_blocks = [tabular, provinces]

    if "skill_encoder" in artifact:
        skill_slugs = features.get("skill_slugs", [[] for _ in range(len(features))])
        feature_blocks.append(artifact["skill_encoder"].transform(skill_slugs))

    return artifact["model"].predict(hstack(feature_blocks, format="csr"))


def measure_feature_importance(
    artifact: dict, X_test: pd.DataFrame, y_test: pd.Series, baseline_mae: float
) -> list[dict]:
    """Đo MAE tăng bao nhiêu khi xáo trộn từng cột gốc trên tập test."""
    results = []
    for feature in FEATURES:
        shuffled_features = X_test.copy()
        mae_increases = []
        for seed in range(42, 47):
            shuffled_values = X_test[feature].sample(frac=1, random_state=seed)
            shuffled_features[feature] = shuffled_values.to_numpy()
            predictions = predict_salary(artifact, shuffled_features)
            mae_increases.append(mean_absolute_error(y_test, predictions) - baseline_mae)

        results.append({"feature": feature, "mae_increase_vnd": mean(mae_increases)})

    return sorted(results, key=lambda row: row["mae_increase_vnd"], reverse=True)


def train_salary_model(
    cleaned: pd.DataFrame, *, include_feature_importance: bool = False, log_target: bool = False
) -> tuple[dict, float, int]:
    if len(cleaned) < 3:
        raise ValueError("Cần ít nhất 3 tin có khoảng lương hợp lệ để chia train/test.")

    features = cleaned[FEATURES].copy()
    features["province_ids"] = features["province_ids"].map(parse_province_ids)
    features["skill_slugs"] = features["skill_slugs"].map(parse_skill_slugs)
    X_train, X_test, y_train, y_test = train_test_split(
        features, cleaned["salary"], test_size=0.2, random_state=42
    )

    print("[train_salary_model] X_train ban đầu : ", X_train)

    tabular_encoder = create_tabular_encoder()
    province_encoder = MultiLabelBinarizer(sparse_output=True)
    skill_encoder = MultiLabelBinarizer(sparse_output=True)
    train_tabular = tabular_encoder.fit_transform(get_tabular_features(X_train))
    train_provinces = province_encoder.fit_transform(X_train["province_ids"])
    train_skills = skill_encoder.fit_transform(X_train["skill_slugs"])
    X_train_encoded = hstack([train_tabular, train_provinces, train_skills], format="csr")

    print("Số dòng và số cột sau mã hóa:", X_train_encoded.shape)
    print("5 dòng đầu tiên:")
    print(X_train_encoded[:30].toarray())

    if log_target:
        model = TransformedTargetRegressor(
            regressor=Ridge(alpha=10), func=np.log1p, inverse_func=np.expm1
        )
    else:
        model = Ridge(alpha=30)
    model.fit(X_train_encoded, y_train)
    artifact = {
        "model": model,
        "tabular_encoder": tabular_encoder,
        "province_encoder": province_encoder,
        "skill_encoder": skill_encoder,
    }

    predictions = predict_salary(artifact, X_test)
    mae = mean_absolute_error(y_test, predictions)
    artifact["test_mae_vnd"] = float(mae)

    if include_feature_importance:
        artifact["feature_importance"] = measure_feature_importance(artifact, X_test, y_test, mae)
    return artifact, mae, len(X_test)


def main() -> None:
    # BỎ QUA CÁC WARNING về việc : MultiLabelBinarizer gặp ID tỉnh hoặc slug kỹ năng có trong tập test
    # nhưng chưa từng xuất hiện trong tập train
    warnings.filterwarnings(
        "ignore",
        message=r"unknown class\(es\).*will be ignored",
        category=UserWarning,
        module=r"sklearn\.preprocessing\._label",
    )

    parser = argparse.ArgumentParser(description="Huấn luyện model lương IT từ SQLite.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH, help="Đường dẫn database SQLite")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="Thư mục đầu ra")
    parser.add_argument("--log-target", action="store_true", help="Train Ridge trên log của mức lương")
    export_mode = parser.add_mutually_exclusive_group()
    export_mode.add_argument("--raw-only", action="store_true", help="Chỉ xuất CSV từ kết quả query SQLite")
    export_mode.add_argument("--prepare-only", action="store_true", help="Chỉ xuất CSV đã làm sạch")
    args = parser.parse_args()

    try:
        postings = load_job_postings(args.db)
    except (OSError, sqlite3.Error, pd.errors.DatabaseError) as error:
        parser.exit(1, f"Không đọc được dữ liệu SQLite. {error}\n")

    datasets_dir = args.output_dir / "datasets"
    models_dir = args.output_dir / "models"
    datasets_dir.mkdir(parents=True, exist_ok=True)
    if args.raw_only:
        raw_csv_path = datasets_dir / "salary_raw_data.csv"
        postings.to_csv(raw_csv_path, index=False, encoding="utf-8-sig")
        print(f"CSV từ query ({len(postings):,} tin): {raw_csv_path.resolve()}")
        return

    try:
        cleaned = clean_job_postings(postings)
    except (ValueError, ImportError) as error:
        parser.exit(1, f"Không thể làm sạch dữ liệu. {error}\n")
    csv_path = datasets_dir / "salary_training_data.csv"
    cleaned.to_csv(csv_path, index=False, encoding="utf-8-sig")
    print(f"Giữ lại {len(cleaned):,}/{len(postings):,} tin có vị trí và lương hợp lệ.")
    print(f"CSV đã làm sạch: {csv_path.resolve()}")

    if args.prepare_only:
        return

    try:
        artifact, mae, test_count = train_salary_model(
            cleaned, include_feature_importance=True, log_target=args.log_target
        )
    except ValueError as error:
        parser.exit(1, f"Không thể huấn luyện model. {error}\n")

    models_dir.mkdir(parents=True, exist_ok=True)
    model_name = "salary_ridge_log" if args.log_target else "salary_ridge"
    model_path = models_dir / f"{model_name}.joblib"
    joblib.dump(artifact, model_path)
    importance_path = datasets_dir / f"{model_name}_feature_importance.csv"
    importance = pd.DataFrame(artifact["feature_importance"])
    importance.to_csv(importance_path, index=False, encoding="utf-8-sig")
    print(f"MAE trên {test_count:,} tin kiểm tra: {mae:,.0f} VND/tháng")
    print(f"Model và bộ mã hóa: {model_path.resolve()}")
    print(f"Mức tăng MAE khi xáo trộn từng feature (VND/tháng):\n{importance.to_string(index=False)}")
    print(f"CSV xếp hạng feature: {importance_path.resolve()}")


if __name__ == "__main__":
    main()
