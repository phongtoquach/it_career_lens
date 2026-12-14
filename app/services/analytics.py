from ..db import get_db


def get_job_demand(city=None):
    sql = """
        SELECT
            COALESCE(r.name, 'Chưa phân loại') AS role_name,
            COUNT(*) AS job_count
        FROM job_postings AS j
        LEFT JOIN job_roles AS r ON r.id = j.job_role_id
    """
    params = ()

    if city:
        sql += " WHERE j.city = ?"
        params = (city,)

    sql += """
        GROUP BY r.id, r.name
        ORDER BY job_count DESC, role_name ASC
    """

    rows = get_db().execute(sql, params).fetchall()
    return [dict(row) for row in rows]


def get_cities():
    rows = get_db().execute("""
        SELECT DISTINCT city
        FROM job_postings
        WHERE city IS NOT NULL AND city <> ''
        ORDER BY city
    """).fetchall()

    return [row["city"] for row in rows]
