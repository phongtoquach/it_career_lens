from pathlib import Path

import joblib
import pandas as pd

# Duong dan thu muc hien tai
MODULE_DIR = Path(__file__).resolve().parent

# Duong dan thu muc chua Model
MODEL_DIR = (
    MODULE_DIR
    / "artifacts"
    / "models"
)

# Duong dan Random Forest
MODEL_PATH = (
    MODEL_DIR
    / "random_forest_salary.pkl"
)

# Duong dan Preprocessor
PREPROCESSOR_PATH = (
    MODEL_DIR
    / "salary_preprocessor.pkl"
)

def load_model():
    """
    Doc Model va Preprocessor
    """

    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Khong tim thay Model: {MODEL_PATH}"
        )

    if not PREPROCESSOR_PATH.exists():
        raise FileNotFoundError(
            f"Khong tim thay Preprocessor: {PREPROCESSOR_PATH}"
        )

    model = joblib.load(MODEL_PATH)

    preprocessor = joblib.load(
        PREPROCESSOR_PATH
    )

    return model, preprocessor

def predict_salary(
    model,
    preprocessor,
    programming_language,
    job_role_code,
    job_level,
    experience_min_years,
    province_names,
    employment_type
):
    """
    Du doan muc luong bang Random Forest
    """

    # Tao du lieu dau vao
    input_data = pd.DataFrame([
        {
            "programming_language": programming_language,
            "job_role_code": job_role_code,
            "job_level": job_level,
            "experience_min_years": experience_min_years,
            "province_names": province_names,
            "employment_type": employment_type
        }
    ])

    # Tien xu ly du lieu
    input_processed = preprocessor.transform(
        input_data
    )

    # Du doan luong
    predicted_salary = model.predict(
        input_processed
    )

    return predicted_salary[0]

if __name__ == "__main__":

    model, preprocessor = load_model()

    print("LOAD MODEL THANH CONG!")

    print("\nModel:")
    print(type(model))

    print("\nPreprocessor:")
    print(type(preprocessor))

    # Danh sach cac truong hop thu nghiem
    test_cases = [
        {
            "name": "FRESHER",
            "job_level": "FRESHER",
            "experience": 0
        },
        {
            "name": "SENIOR",
            "job_level": "SENIOR",
            "experience": 5
        },
        {
            "name": "MANAGER",
            "job_level": "MANAGER",
            "experience": 8
        }
    ]

    print("\nKET QUA DU DOAN THEO KINH NGHIEM:")

    for case in test_cases:

        salary = predict_salary(
            model,
            preprocessor,
            programming_language="Python",
            job_role_code="FULLSTACK_DEVELOPER",
            job_level=case["job_level"],
            experience_min_years=case["experience"],
            province_names="Hồ Chí Minh",
            employment_type="FULL_TIME"
        )

        print(
            f"{case['name']} - "
            f"{case['experience']} nam: "
            f"{salary:,.0f} VND/thang"
        )