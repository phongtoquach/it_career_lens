from math import isfinite

from flask import current_app

from ..db import get_db


JOB_LEVELS = {
    "INTERN": "Intern",
    "FRESHER": "Fresher",
    "JUNIOR": "Junior",
    "MIDDLE": "Middle",
    "SENIOR": "Senior",
    "LEAD": "Lead",
    "MANAGER": "Manager",
    "STAFF": "Staff",
}


class SalaryFilterError(ValueError):
    pass


def get_form_options(supported):
    db = get_db()
    return {
        "roles": [
            row for row in db.execute("SELECT code, name FROM job_roles ORDER BY name")
            if row["code"] in supported["job_role_code"]
        ],
        "provinces": [
            row for row in db.execute("SELECT id, short_name AS name FROM provinces ORDER BY short_name")
            if row["id"] in supported["province_ids"]
        ],
        "job_levels": [(code, name) for code, name in JOB_LEVELS.items() if code in supported["job_level"]],
        "education_levels": [
            (row["code"], row["name"])
            for row in db.execute("SELECT code, name FROM education_levels ORDER BY sort_order, code")
            if row["code"] != "UNKNOWN" and row["code"] in supported["education_level_code"]
        ],
    }


def get_role_name(role, supported):
    if not isinstance(role, str) or role not in supported["job_role_code"]:
        raise SalaryFilterError("Vui lòng chọn vị trí công việc được mô hình hỗ trợ.")
    row = get_db().execute("SELECT name FROM job_roles WHERE code = ?", (role,)).fetchone()
    if row is None:
        raise SalaryFilterError("Vị trí công việc không còn trong danh mục.")
    return row["name"]


def get_role_skills(role, supported):
    rows = get_db().execute(
        """
        SELECT s.slug, s.name, COUNT(*) AS posting_count
        FROM job_postings AS jp
        JOIN job_posting_skills AS jps ON jps.job_posting_id = jp.id
        JOIN skills AS s ON s.id = jps.skill_id
        WHERE jp.job_role_code = ?
          AND s.skill_type IS NOT NULL AND TRIM(s.skill_type) <> ''
          AND (
                (jp.salary_min > 0 AND jp.salary_max >= jp.salary_min)
                OR (jp.salary_min > 0 AND jp.salary_max IS NULL)
                OR (jp.salary_max > 0 AND jp.salary_min IS NULL)
            )
        GROUP BY s.id
        ORDER BY posting_count DESC, s.name COLLATE NOCASE, s.id
        """,
        (role,),
    )
    return [dict(row) for row in rows if row["slug"] in supported["skill_slugs"]]


def read_filters(payload, supported):
    role = payload.get("job_role_code")
    role_name = get_role_name(role, supported)

    province_id = payload.get("province_id")
    province_name = "Không chọn tỉnh/thành"
    province_ids = []
    if province_id is not None:
        if type(province_id) is not int or province_id <= 0:
            raise SalaryFilterError("Mã tỉnh/thành phải là số nguyên dương.")
        if province_id not in supported["province_ids"]:
            raise SalaryFilterError("Tỉnh/thành này chưa được mô hình hỗ trợ.")
        row = get_db().execute("SELECT short_name FROM provinces WHERE id = ?", (province_id,)).fetchone()
        if row is None:
            raise SalaryFilterError("Tỉnh/thành không còn trong danh mục.")
        province_ids = [province_id]
        province_name = row["short_name"]

    level = payload.get("job_level")
    if level is not None and (
        not isinstance(level, str) or level not in JOB_LEVELS or level not in supported["job_level"]
    ):
        raise SalaryFilterError("Cấp bậc không hợp lệ.")

    education = payload.get("education_level_code")
    if education is not None:
        if (
            not isinstance(education, str)
            or education == "UNKNOWN"
            or education not in supported["education_level_code"]
        ):
            raise SalaryFilterError("Trình độ học vấn này chưa được mô hình hỗ trợ.")
        exists = get_db().execute("SELECT 1 FROM education_levels WHERE code = ?", (education,)).fetchone()
        if exists is None:
            raise SalaryFilterError("Trình độ học vấn không còn trong danh mục.")

    years = payload.get("experience_years")
    if years is not None:
        error = "Số năm kinh nghiệm phải là số từ 0 trở lên."
        if type(years) not in (int, float):
            raise SalaryFilterError(error)
        try:
            years = float(years)
        except OverflowError:
            raise SalaryFilterError(error) from None
        if not isfinite(years) or years < 0:
            raise SalaryFilterError(error)
    cap = current_app.config["SALARY_MAX_EXPERIENCE_YEARS"]
    effective_years = min(years, cap) if years is not None else None

    skills = payload.get("skill_slugs", [])
    if not isinstance(skills, list) or any(not isinstance(slug, str) for slug in skills):
        raise SalaryFilterError("Danh sách kỹ năng phải là một mảng slug.")
    skills = list(dict.fromkeys(skills))
    if skills:
        allowed_skills = {item["slug"] for item in get_role_skills(role, supported)}
        if not allowed_skills.issuperset(skills):
            raise SalaryFilterError("Có kỹ năng không hợp lệ cho vị trí đã chọn.")

    return {
        "job_role_code": role,
        "province_ids": province_ids,
        "experience_min_years": effective_years,
        "job_level": level,
        "education_level_code": education,
        "skill_slugs": skills,
    }, {
        "role_name": role_name,
        "province_name": province_name,
        "submitted_years": years,
        "effective_years": effective_years,
        "max_experience_years": cap,
    }


def top_provinces(role, years):
    return [
        dict(row)
        for row in get_db().execute(
            """
            SELECT p.id, p.short_name AS name, COUNT(*) AS posting_count
            FROM job_postings AS jp
            JOIN job_posting_provinces AS jpp ON jpp.job_posting_id = jp.id
            JOIN provinces AS p ON p.id = jpp.province_id
            WHERE jp.job_role_code = :role
              AND (
                  :years IS NULL OR (
                      (jp.experience_min_years IS NOT NULL OR jp.experience_max_years IS NOT NULL)
                      AND (jp.experience_min_years IS NULL OR jp.experience_min_years <= :years)
                      AND (jp.experience_max_years IS NULL OR jp.experience_max_years >= :years)
                  )
              )
            GROUP BY p.id
            ORDER BY posting_count DESC, p.short_name COLLATE NOCASE, p.id
            LIMIT 5
            """,
            {"role": role, "years": years},
        )
    ]
