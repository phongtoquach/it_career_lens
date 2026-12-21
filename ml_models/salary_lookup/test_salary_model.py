import argparse
from pathlib import Path

import joblib
import pandas as pd

from .train_salary_model import predict_salary


ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
# MODEL_FILENAME = "salary_linear_regression.joblib"
# MODEL_FILENAME = "salary_ridge.joblib"
MODEL_FILENAME = "salary_ridge_log.joblib"

# Sửa các giá trị này để thử một tin tuyển dụng khác.
SAMPLE_JOB = {
    "job_role_code": "BACKEND_DEVELOPER",
    "job_level": "JUNIOR",
    "experience_min_years": 3,
    "province_ids": [28],  # Ví dụ: [12] nếu 12 là ID tỉnh trong DB của bạn.
    "education_level_code": "BACHELOR",
    "skill_slugs": ["php"],  # Ví dụ: ["php", "laravel"].
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Chạy thử model dự đoán lương đã huấn luyện.")
    parser.add_argument("--model", type=Path, help="Đường dẫn file .joblib")
    args = parser.parse_args()

    model_path = args.model
    if model_path is None:
        model_path = ARTIFACTS_DIR / "models" / MODEL_FILENAME
        if not model_path.is_file():
            model_path = ARTIFACTS_DIR / MODEL_FILENAME

    if not model_path.is_file():
        parser.error(f"Không tìm thấy model tại {model_path}. Hãy truyền --model với đường dẫn file.")

    artifact = joblib.load(model_path)
    features = pd.DataFrame([SAMPLE_JOB])
    salary = float(predict_salary(artifact, features)[0])

    print(f"Model: {model_path.resolve()}")
    print("Đầu vào:")
    for key, value in SAMPLE_JOB.items():
        print(f"  {key}: {value}")
    print(f"Lương dự đoán: {salary:,.0f} VND/tháng")


if __name__ == "__main__":
    main()
