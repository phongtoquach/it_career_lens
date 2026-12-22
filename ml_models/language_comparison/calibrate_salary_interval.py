from pathlib import Path
import math
import joblib
import numpy as np
import pandas as pd

from sklearn.model_selection import GroupShuffleSplit


# Duong dan thu muc hien tai
MODULE_DIR = Path(__file__).resolve().parent

# Duong dan model
MODEL_DIR = MODULE_DIR / "artifacts" / "models"

MODEL_PATH = MODEL_DIR / "random_forest_salary.pkl"

PREPROCESSOR_PATH = MODEL_DIR / "salary_preprocessor.pkl"

# Duong dan dataset
DATASET_PATH = (
    MODULE_DIR
    / "artifacts"
    / "datasets"
    / "language_salary_training.csv"
)

# File luu thong so khoang du doan
CALIBRATION_PATH = (
    MODEL_DIR
    / "salary_interval_calibration.pkl"
)

# Cac cot dau vao
FEATURE_COLUMNS = [
    "programming_language",
    "job_role_code",
    "job_level",
    "experience_min_years",
    "province_names",
    "employment_type"
]

TARGET_COLUMN = "salary_midpoint"
GROUP_COLUMN = "job_posting_id"

# Muc bao phu muc tieu 90%
ALPHA = 0.10


def main():

    # Kiem tra file
    for path in [
        MODEL_PATH,
        PREPROCESSOR_PATH,
        DATASET_PATH
    ]:
        if not path.exists():
            raise FileNotFoundError(
                f"Khong tim thay file: {path}"
            )

    # Doc dataset
    df = pd.read_csv(DATASET_PATH)

    X = df[FEATURE_COLUMNS].copy()
    y = df[TARGET_COLUMN].copy()
    groups = df[GROUP_COLUMN].copy()

    # Chia lai Train/Test giong script huan luyen
    splitter = GroupShuffleSplit(
        n_splits=1,
        test_size=0.2,
        random_state=42
    )

    train_idx, test_idx = next(
        splitter.split(X, y, groups=groups)
    )

    X_test = X.iloc[test_idx]
    y_test = y.iloc[test_idx]

    # Nap model va preprocessor da co
    model = joblib.load(MODEL_PATH)
    preprocessor = joblib.load(PREPROCESSOR_PATH)

    # Xu ly tap Test
    X_test_processed = preprocessor.transform(X_test)

    # Du doan bang model hien tai
    y_pred = model.predict(X_test_processed)

    # Tinh sai so tuyet doi
    errors = np.abs(
        y_test.to_numpy() - y_pred
    )

    # Tinh conformal quantile
    n = len(errors)

    if n == 0:
        raise ValueError("Tap calibration khong co du lieu.")

    sorted_errors = np.sort(errors)

    rank = math.ceil((n + 1) * (1 - ALPHA))
    rank = min(rank, n)

    q = float(sorted_errors[rank - 1])

    # Luu thong so hieu chinh
    calibration = {
        "absolute_error_quantile": q,
        "alpha": ALPHA,
        "target_coverage": 1 - ALPHA,
        "calibration_samples": n,
        "method": "split_conformal_absolute_error"
    }

    MODEL_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    joblib.dump(
        calibration,
        CALIBRATION_PATH
    )

    print("\nCALIBRATION THANH CONG")
    print("So mau calibration:", n)
    print("Muc bao phu muc tieu:", "90%")
    print(f"Bien sai so q: {q:,.0f} VND")
    print("Da luu:", CALIBRATION_PATH)


if __name__ == "__main__":
    main()
