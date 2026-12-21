"""Chạy thử dự đoán khoảng lương bằng model Quantile đã huấn luyện."""

import argparse
from math import isfinite
from pathlib import Path

import joblib
import pandas as pd

from .train_quantile_salary_model import DEFAULT_OUTPUT_DIR, predict_salary_range


DEFAULT_MODEL_PATH = DEFAULT_OUTPUT_DIR / "models" / "salary_quantile.joblib"

SAMPLE_JOB = {
    "job_role_code": "BACKEND_DEVELOPER",
    "job_level": "JUNIOR",
    "experience_min_years": 3,
    "province_ids": [28],
    "education_level_code": "BACHELOR",
    "skill_slugs": ["php"],
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Chạy thử model dự đoán khoảng lương Quantile.")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL_PATH, help="Đường dẫn file joblib")
    args = parser.parse_args()

    model_path = args.model.resolve()
    if not model_path.is_file():
        parser.error(f"Không tìm thấy model tại {model_path}")

    # print("model_path : ", model_path)

    artifact = joblib.load(model_path)

    print("Data cua artifact : ", artifact)

    features = pd.DataFrame([SAMPLE_JOB])
    lower_bounds, upper_bounds = predict_salary_range(artifact, features)
    lower = float(lower_bounds[0])
    upper = float(upper_bounds[0])
    if not (isfinite(lower) and isfinite(upper) and 0 <= lower <= upper):
        parser.exit(1, "Model trả về khoảng lương không hợp lệ.\n")

    print(f"Model tại {model_path}")
    print("Đầu vào")
    for name, value in SAMPLE_JOB.items():
        print(f"  {name}: {value}")
    print(f"Khoảng lương dự đoán: {lower:,.0f} – {upper:,.0f} VND/tháng")


if __name__ == "__main__":
    main()
