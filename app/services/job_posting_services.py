from datetime import date, timedelta
from unicodedata import normalize

from ..db import get_db


PAGE_SIZE = 15
MILLION = 1_000_000
SALARY_BANDS = {
    "all": "Tất cả",
    "under_5": "Dưới 5 triệu",
    "under_10": "Dưới 10 triệu",
    **{f"{low}_{low + 5}": f"{low} – {low + 5} triệu" for low in range(10, 50, 5)},
    "over_50": "Trên 50 triệu",
    "negotiable": "Thỏa thuận",
}
EXP_MODES = {
    "all": "Tất cả",
    "no_experience": "Không yêu cầu kinh nghiệm",
    "years": "Phù hợp với số năm kinh nghiệm",
}
SORT_OPTIONS = {
    "salary_desc": "Mức lương từ cao đến thấp",
    "salary_asc": "Mức lương từ thấp đến cao",
}
# Match the salary eligibility rule used by the Home summary.
ELIGIBLE_SALARY = """
    j.salary_currency = 'VND' AND j.salary_period = 'MONTH'
    AND j.salary_min > 0 AND j.salary_max >= j.salary_min
"""
SALARY_VALUE = f"CASE WHEN {ELIGIBLE_SALARY} THEN (j.salary_min / 2.0 + j.salary_max / 2.0) END"
POSTING_JOINS = """
    JOIN job_sources AS src ON src.id = j.source_id
    LEFT JOIN job_roles AS role ON role.code = j.job_role_code
    LEFT JOIN education_levels AS education ON education.code = j.education_level_code
"""


def get_posting_skills(role=None):
    where = "WHERE j.job_role_code = ?" if role else ""
    params = (role,) if role else ()
    return dict(get_db().execute(f"""
        SELECT DISTINCT s.id, s.name
        FROM job_postings AS j
        JOIN job_posting_skills AS x ON x.job_posting_id = j.id
        JOIN skills AS s ON s.id = x.skill_id
        {where}
        ORDER BY s.name COLLATE NOCASE, s.id
    """, params))


def get_job_filter_options(role=None):
    db = get_db()
    return {
        "source": dict(db.execute("SELECT id, name FROM job_sources ORDER BY name, id")),
        "province": dict(db.execute("SELECT id, short_name FROM provinces ORDER BY short_name, id")),
        "role": dict(db.execute("SELECT code, name FROM job_roles ORDER BY name, code")),
        "skill": get_posting_skills(role),
        "education": dict(db.execute("SELECT code, name FROM education_levels ORDER BY sort_order, code")),
    }


def is_negotiable(salary_raw):
    if not salary_raw:
        return False
    text = "".join(char for char in normalize("NFD", salary_raw.casefold()) if not "\u0300" <= char <= "\u036f")
    text = " ".join(text.split())
    return any(phrase in text for phrase in ("thoa thuan", "thuong luong", "negotiable"))


def posting_scope(filters):
    db = get_db()
    conditions = []
    params = {}
    for field, column in (("source", "source_id"), ("role", "job_role_code"), ("education", "education_level_code")):
        if field in filters:
            conditions.append(f"j.{column} = :{field}")
            params[field] = filters[field]

    if "province" in filters:
        conditions.append("""
            EXISTS (SELECT 1 FROM job_posting_provinces AS p
                    WHERE p.job_posting_id = j.id AND p.province_id = :province)
        """)
        params["province"] = filters["province"]

    skills = filters.get("skill", [])
    if skills:
        skill_params = {f"skill_{index}": value for index, value in enumerate(skills)}
        params.update(skill_params)
        placeholders = ", ".join(f":{name}" for name in skill_params)
        conditions.append(f"""
            j.id IN (
                SELECT x.job_posting_id
                FROM job_posting_skills AS x
                WHERE x.skill_id IN ({placeholders})
            )
        """)

    if filters.get("exp_mode") == "no_experience":
        conditions.append("j.experience_min_years = 0 AND COALESCE(j.experience_max_years, 0) = 0")
    elif filters.get("exp_mode") == "years":
        conditions.append("""
            (j.experience_min_years IS NOT NULL OR j.experience_max_years IS NOT NULL)
            AND (j.experience_min_years IS NULL OR j.experience_min_years <= :years)
            AND (j.experience_max_years IS NULL OR j.experience_max_years >= :years)
        """)
        params["years"] = filters["exp_years"]

    if "period" in filters:
        today = date.today()
        params["date_start"] = (today - timedelta(days=filters["period"] - 1)).isoformat()
        params["date_end"] = today.isoformat()
        conditions.append("j.published_at BETWEEN :date_start AND :date_end")

    band = filters.get("salary_band", "all")
    if filters.get("salary_eligible"):
        conditions.append(ELIGIBLE_SALARY)
    if band == "negotiable":
        db.create_function("jobs_is_negotiable", 1, is_negotiable, deterministic=True)
        conditions.append("""
            COALESCE(j.salary_min, 0) = 0 AND COALESCE(j.salary_max, 0) = 0
            AND jobs_is_negotiable(j.salary_raw) = 1
        """)
    elif band.startswith("under_"):
        conditions.append(f"({SALARY_VALUE}) < :salary_upper")
        params["salary_upper"] = int(band.split("_")[1]) * MILLION
    elif band == "over_50":
        conditions.append(f"({SALARY_VALUE}) > 50000000")
    elif band != "all":
        low, high = map(int, band.split("_"))
        upper_operator = "<=" if high == 50 else "<"
        conditions.append(f"({SALARY_VALUE}) >= :salary_lower AND ({SALARY_VALUE}) {upper_operator} :salary_upper")
        params.update(salary_lower=low * MILLION, salary_upper=high * MILLION)

    where = "WHERE " + " AND ".join(f"({condition})" for condition in conditions) if conditions else ""
    return where, params


def attach_posting_relations(postings):
    if not postings:
        return
    ids = {posting["id"]: posting for posting in postings}
    placeholders = ", ".join("?" for _ in ids)
    db = get_db()
    for posting in postings:
        posting["provinces"] = []
        posting["skills"] = []
    for row in db.execute(f"""
        SELECT x.job_posting_id, p.short_name
        FROM job_posting_provinces AS x JOIN provinces AS p ON p.id = x.province_id
        WHERE x.job_posting_id IN ({placeholders})
        ORDER BY p.short_name, p.id
    """, tuple(ids)):
        ids[row["job_posting_id"]]["provinces"].append(row["short_name"])
    for row in db.execute(f"""
        SELECT x.job_posting_id, s.id, s.name
        FROM job_posting_skills AS x JOIN skills AS s ON s.id = x.skill_id
        WHERE x.job_posting_id IN ({placeholders})
        ORDER BY s.name COLLATE NOCASE, s.id
    """, tuple(ids)):
        ids[row["job_posting_id"]]["skills"].append({"id": row["id"], "name": row["name"]})


def list_job_postings(filters, page):
    db = get_db()
    where, params = posting_scope(filters)
    total = db.execute(f"""
        SELECT COUNT(*) FROM job_postings AS j JOIN job_sources AS src ON src.id = j.source_id
        {where}
    """, params).fetchone()[0]
    total_pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(page, total_pages)
    direction = "ASC" if filters.get("sort") == "salary_asc" else "DESC"
    offset = (page - 1) * PAGE_SIZE
    postings = [dict(row) for row in db.execute(f"""
        SELECT j.id, j.title, j.company_name_raw, j.location_raw, j.published_at,
               j.source_url, j.salary_raw, j.salary_min, j.salary_max, j.salary_currency, j.salary_period,
               j.experience_min_years, j.experience_max_years, src.name AS source_name,
               role.name AS role_name, ({SALARY_VALUE}) AS salary_value
        FROM job_postings AS j
        {POSTING_JOINS}
        {where}
        ORDER BY salary_value IS NULL, salary_value {direction}, j.published_at DESC, j.id DESC
        LIMIT :page_size OFFSET :offset
    """, dict(params, page_size=PAGE_SIZE, offset=offset))]
    attach_posting_relations(postings)
    return postings, total, page, total_pages


def get_job_posting(job_id):
    row = get_db().execute(f"""
        SELECT j.*, src.name AS source_name, role.name AS role_name,
               education.name AS education_name, ({SALARY_VALUE}) AS salary_value
        FROM job_postings AS j
        {POSTING_JOINS}
        WHERE j.id = ?
    """, (job_id,)).fetchone()
    if row is None:
        return None
    posting = dict(row)
    attach_posting_relations([posting])
    return posting
