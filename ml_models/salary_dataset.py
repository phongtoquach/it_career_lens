import sqlite3
from contextlib import closing
from pathlib import Path

import pandas as pd


SALARY_DATASET_QUERY = """
WITH skill_list AS (
    SELECT
        jps.job_posting_id,
        GROUP_CONCAT(s.slug, ', ') AS skill_slugs
    FROM job_posting_skills AS jps
    JOIN skills AS s ON s.id = jps.skill_id
    GROUP BY jps.job_posting_id
), provinces_list AS (
    SELECT
        jpp.job_posting_id,
        GROUP_CONCAT(p.id, ', ') AS province_ids,
        GROUP_CONCAT(COALESCE(NULLIF(TRIM(p.short_name), ''), p.id), ', ')
            AS province_names
    FROM job_posting_provinces AS jpp
    JOIN provinces AS p ON p.id = jpp.province_id
    GROUP BY jpp.job_posting_id
)
SELECT
    jp.id,
    jp.source_id,
    js.code AS job_source_code,
    jp.job_role_code,
    jp.title AS job_title,
    jp.job_level,
    jp.experience_min_years,
    jp.experience_max_years,
    jp.employment_type,
    jp.salary_raw,
    jp.salary_min,
    jp.salary_max,
    jp.salary_currency,
    jp.education_level_code,
    jp.education_raw,
    COALESCE(skill_list.skill_slugs, '') AS skill_slugs,
    COALESCE(provinces_list.province_ids, '') AS province_ids,
    COALESCE(provinces_list.province_names, '') AS province_names
FROM job_postings AS jp
LEFT JOIN skill_list ON skill_list.job_posting_id = jp.id
LEFT JOIN provinces_list ON provinces_list.job_posting_id = jp.id
LEFT JOIN job_sources AS js ON js.id = jp.source_id
WHERE NULLIF(TRIM(jp.job_role_code), '') IS NOT NULL
AND (jp.salary_min > 0 OR jp.salary_max > 0)
ORDER BY jp.id ASC
"""


def load_job_postings(db_path: Path) -> pd.DataFrame:
    """Đọc dữ liệu huấn luyện, mỗi tin tuyển dụng là một dòng."""
    db_path = Path(db_path).resolve()
    if not db_path.is_file():
        raise FileNotFoundError(f"Không tìm thấy database SQLite: {db_path}")

    database_uri = f"{db_path.as_uri()}?mode=ro"
    with closing(sqlite3.connect(database_uri, uri=True)) as connection:
        return pd.read_sql_query(SALARY_DATASET_QUERY, connection)
