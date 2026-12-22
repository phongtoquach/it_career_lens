from functools import lru_cache

import joblib

from flask import jsonify, request

from ml_models.language_comparison.predict_salary import (
    MODEL_DIR,
    load_model,
    predict_salary
)


# =========================================================
# 1. LOAD MODEL
# =========================================================

@lru_cache(maxsize=1)
def get_language_model():
    """
    Load Random Forest va Preprocessor mot lan.
    Khong huan luyen lai model.
    """
    return load_model()

# =========================================================
# 1.1 LOAD SALARY INTERVAL CALIBRATION
# =========================================================

CALIBRATION_PATH = MODEL_DIR / "salary_interval_calibration.pkl"


@lru_cache(maxsize=1)
def get_salary_interval_quantile():
    """
    Doc sai so hieu chinh de tinh khoang luong du doan.
    """

    if not CALIBRATION_PATH.exists():
        raise FileNotFoundError(
            f"Khong tim thay file calibration: {CALIBRATION_PATH}"
        )

    calibration = joblib.load(CALIBRATION_PATH)

    if (
        not isinstance(calibration, dict)
        or "absolute_error_quantile" not in calibration
    ):
        raise ValueError(
            "File calibration khong co absolute_error_quantile."
        )

    q = float(calibration["absolute_error_quantile"])

    if q < 0:
        raise ValueError("Gia tri calibration khong hop le.")

    return q


# =========================================================
# 2. MAP DU LIEU TU GIAO DIEN SANG DU LIEU MODEL
# =========================================================

LANGUAGE_MAP = {
    "sk_python": "Python",
    "sk_java": "Java",
    "sk_js": "JavaScript",
    "sk_ts": "TypeScript",
    "sk_csharp": "C#",
    "sk_php": "PHP",
    "sk_cpp": "C++",
    "sk_lua": "Lua",
    "sk_c": "C language",
    "sk_go": "Golang",
    "sk_rust": "Rust",
    "sk_bash": "Bash",
    "sk_scala": "Scala",
    "sk_powershell": "PowerShell",
    "sk_kotlin": "Kotlin",
    "sk_swift": "Swift",
    "sk_ruby": "Ruby",
    "sk_objectivec": "Objective C",
    "sk_vba": "VBA",
    "sk_abap": "ABAP",
    "sk_r": "R",
    "sk_solidity": "Solidity",
    "sk_groovy": "Groovy"
}


ROLE_MAP = {
    "backend": "BACKEND_DEVELOPER",
    "frontend": "FRONTEND_DEVELOPER",
    "fullstack": "FULLSTACK_DEVELOPER",
    "mobile": "MOBILE_DEVELOPER",
    "data_engineer": "DATA_ENGINEER",
    "data_analyst": "DATA_ANALYST",
    "devops": "DEVOPS_ENGINEER",
    "qa_tester": "QA_TESTER",
    "ai_ml": "AI_ML_ENGINEER",
    "ba": "BUSINESS_ANALYST"
}


PROVINCE_MAP = {
    "hcm": "Hồ Chí Minh",
    "hn": "Hà Nội",
    "dn": "Đà Nẵng",
    "bd": "Bình Dương",
    "ct": "Cần Thơ",
    "hp": "Hải Phòng",
    "dna": "Đồng Nai",
    "bn": "Bắc Ninh",
    "hue": "Huế",
    "kh": "Khánh Hòa",
    "na": "Nghệ An",
    "qn": "Quảng Ninh"
}


JOB_LEVELS = [
    "STAFF",
    "SENIOR",
    "MIDDLE",
    "JUNIOR",
    "LEAD",
    "INTERN",
    "FRESHER",
    "MANAGER"
]


EMPLOYMENT_TYPES = [
    "FULL_TIME",
    "INTERNSHIP",
    "PART_TIME"
]


# =========================================================
# 3. HAM KIEM TRA DU LIEU DAU VAO
# =========================================================

def validate_input(data):

    if not isinstance(data, dict):
        return "Dữ liệu gửi lên không hợp lệ."

    required_fields = [
        "lang_a",
        "lang_b",
        "role",
        "province",
        "experience_years",
        "job_level",
        "employment_type"
    ]

    for field in required_fields:
        if field not in data:
            return f"Thiếu dữ liệu: {field}"

    if data["lang_a"] not in LANGUAGE_MAP:
        return "Ngôn ngữ A không hợp lệ."

    if data["lang_b"] not in LANGUAGE_MAP:
        return "Ngôn ngữ B không hợp lệ."

    if data["lang_a"] == data["lang_b"]:
        return "Vui lòng chọn hai ngôn ngữ khác nhau."

    if data["role"] not in ROLE_MAP:
        return "Vị trí công việc không hợp lệ."

    if data["province"] != "all" and data["province"] not in PROVINCE_MAP:
        return "Tỉnh/thành không hợp lệ."

    # Kiem tra so nam kinh nghiem
    if data["experience_years"] is None or data["experience_years"] == "":
        experience = None
    else:
        try:
            experience = float(data["experience_years"])
        except (TypeError, ValueError):
            return "Số năm kinh nghiệm phải là số."

        if experience < 0 or experience > 40:
            return "Số năm kinh nghiệm phải từ 0 đến 40."


    # Kiem tra cap bac
    job_level = data["job_level"]

    if job_level == "":
        job_level = None

    if job_level is not None and job_level not in JOB_LEVELS:
        return "Cấp bậc không hợp lệ."


    # Kiem tra hinh thuc lam viec
    if data["employment_type"] not in EMPLOYMENT_TYPES:
        return "Hình thức làm việc không hợp lệ."

    return None


# =========================================================
# 4. API DU DOAN LUONG HAI NGON NGU
# =========================================================

def predict_language_comparison():

    try:

        # Nhan JSON tu JavaScript
        data = request.get_json(silent=True)

        # Kiem tra du lieu dau vao
        error_message = validate_input(data)

        if error_message:
            return jsonify({
                "success": False,
                "message": error_message
            }), 400

        # Lay thong tin dau vao
        language_a = LANGUAGE_MAP[data["lang_a"]]
        language_b = LANGUAGE_MAP[data["lang_b"]]

        job_role = ROLE_MAP[data["role"]]

        province = (
            "Unknown"
            if data["province"] == "all"
            else PROVINCE_MAP[data["province"]]
        )

        experience = (
            None
            if data["experience_years"] is None
            or data["experience_years"] == ""
            else float(data["experience_years"])
        )

        job_level = data["job_level"] or None

        employment_type = data["employment_type"]

        # Load model va preprocessor
        model, preprocessor = get_language_model()

        # Load sai so calibration
        q = get_salary_interval_quantile()

        # Du doan luong ngon ngu A
        salary_a = predict_salary(
            model,
            preprocessor,
            programming_language=language_a,
            job_role_code=job_role,
            job_level=job_level,
            experience_min_years=experience,
            province_names=province,
            employment_type=employment_type
        )

        # Du doan luong ngon ngu B
        salary_b = predict_salary(
            model,
            preprocessor,
            programming_language=language_b,
            job_role_code=job_role,
            job_level=job_level,
            experience_min_years=experience,
            province_names=province,
            employment_type=employment_type
        )

        # Tinh khoang luong du doan
        salary_low_a = max(0, float(salary_a) - q)
        salary_high_a = float(salary_a) + q

        salary_low_b = max(0, float(salary_b) - q)
        salary_high_b = float(salary_b) + q

        # Tinh chenh lech
        difference = salary_a - salary_b

        # Tinh phan tram chenh lech so voi A
        percentage_difference = (
            abs(difference) / salary_a * 100
            if salary_a > 0
            else 0
        )

        if difference > 0:
            higher_language = language_a
        elif difference < 0:
            higher_language = language_b
        else:
            higher_language = None

        # Tra ket qua
        return jsonify({
            "success": True,

            "language_a": language_a,
            "language_b": language_b,

            "predicted_salary_a": round(float(salary_a), 2),
            "predicted_salary_b": round(float(salary_b), 2),

            "salary_low_a": round(salary_low_a, 2),
            "salary_high_a": round(salary_high_a, 2),

            "salary_low_b": round(salary_low_b, 2),
            "salary_high_b": round(salary_high_b, 2),

            "difference": round(abs(float(difference)), 2),
            "percentage_difference": round(
                float(percentage_difference), 2
            ),

            "higher_language": higher_language,

            "input_context": {
                "job_role": job_role,
                "job_level": job_level,
                "experience_years": experience,
                "province": province,
                "employment_type": employment_type
            },

            "province_note": (
                "Chưa chọn tỉnh/thành. Mô hình sử dụng giá trị Unknown."
                if data["province"] == "all"
                else None
            )
        }), 200

    except FileNotFoundError as error:

        return jsonify({
            "success": False,
            "message": str(error)
        }), 500

    except Exception as error:

        print(
            "[Language Comparison API Error]",
            str(error)
        )

        return jsonify({
            "success": False,
            "message": "Không thể thực hiện dự đoán. "
                       "Vui lòng kiểm tra model và dữ liệu đầu vào."
        }), 500
