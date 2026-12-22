from datetime import date, timedelta

from ..db import get_db


def posting_scope(*, source=None, province=None, role=None):
    conditions = []
    params = {}
    if source is not None:
        conditions.append("j.source_id = :source")
        params["source"] = source
    if province is not None:
        conditions.append("""
            EXISTS (
                SELECT 1 FROM job_posting_provinces AS location
                WHERE location.job_posting_id = j.id AND location.province_id = :province
            )
        """)
        params["province"] = province
    if role is not None:
        conditions.append("j.job_role_code = :role")
        params["role"] = role
    where = "WHERE " + " AND ".join(conditions) if conditions else ""
    return where, params


def get_summary(source, province):
    where, params = posting_scope(source=source, province=province)
    total, roles, salaries = get_db().execute(f"""
        SELECT COUNT(*), COUNT(DISTINCT j.job_role_code),
               COUNT(CASE WHEN j.salary_currency = 'VND' AND j.salary_period = 'MONTH'
                          AND j.salary_min > 0 AND j.salary_max >= j.salary_min THEN 1 END)
        FROM job_postings AS j
        {where}
    """, params).fetchone()
    return {
        "totalPostings": total,
        "distinctRolesCount": roles,
        "numericSalaryCount": salaries,
        "numericSalaryRate": salaries / total if total else 0,
    }


def get_weekly_trend(source, province):
    where, params = posting_scope(source=source, province=province)
    rows = get_db().execute(f"""
        SELECT date(j.published_at, 'weekday 0', '-6 days') AS monday, COUNT(*) AS count
        FROM job_postings AS j
        {where}
        GROUP BY monday
        HAVING monday IS NOT NULL
        ORDER BY monday
    """, params).fetchall()
    if not rows:
        return {"items": []}

    counts = {date.fromisoformat(row["monday"]): row["count"] for row in rows}
    first_week = min(counts)
    last_week = max(counts)
    items = []
    for offset in range(0, (last_week - first_week).days + 1, 7):
        monday = first_week + timedelta(days=offset)
        sunday = monday + timedelta(days=6)
        items.append({
            "label": f"{monday:%d/%m}",
            "rangeLabel": f"{monday:%d/%m/%Y} – {sunday:%d/%m/%Y}",
            "count": counts.get(monday, 0),
        })
    return {"items": items}


def get_province_ranking(source, limit):
    where, params = posting_scope(source=source)
    rows = get_db().execute(f"""
        SELECT CAST(p.id AS TEXT) AS id, p.short_name AS name, COUNT(*) AS count
        FROM job_postings AS j
        JOIN job_posting_provinces AS x ON x.job_posting_id = j.id
        JOIN provinces AS p ON p.id = x.province_id
        {where}
        GROUP BY p.id
        ORDER BY count DESC, name, p.id
        LIMIT :limit
    """, dict(params, limit=limit))
    return {"items": [dict(row) for row in rows]}


def get_skill_ranking(source, province, role):
    db = get_db()
    role_name = "Tất cả vị trí"
    if role != "all":
        row = db.execute("SELECT name FROM job_roles WHERE code = ?", (role,)).fetchone()
        if row is None:
            raise ValueError("Vị trí không hợp lệ")
        role_name = row["name"]

    where, params = posting_scope(source=source, province=province, role=None if role == "all" else role)
    rows = db.execute(f"""
        WITH filtered AS (
            SELECT j.id FROM job_postings AS j
            {where}
        ), ranking AS (
            SELECT s.id, s.name, COUNT(*) AS count
            FROM filtered AS j
            JOIN job_posting_skills AS x ON x.job_posting_id = j.id
            JOIN skills AS s ON s.id = x.skill_id
            GROUP BY s.id
            ORDER BY count DESC, s.name, s.id
            LIMIT 10
        )
        SELECT ranking.*, totals.total
        FROM (SELECT COUNT(*) AS total FROM filtered) AS totals
        LEFT JOIN ranking ON 1 = 1
        ORDER BY ranking.count DESC, ranking.name, ranking.id
    """, params).fetchall()
    total = rows[0]["total"]
    return {
        "roleName": role_name,
        "groupTotalPostings": total,
        "items": [
            dict(id=row["id"], name=row["name"], count=row["count"], share=row["count"] / total)
            for row in rows if row["id"] is not None
        ],
    }


def get_role_ranking(source, province):
    where, params = posting_scope(source=source, province=province)
    rows = get_db().execute(f"""
        WITH filtered AS (
            SELECT j.job_role_code FROM job_postings AS j
            {where}
        )
        SELECT r.code, r.name, COUNT(*) AS count, (SELECT COUNT(*) FROM filtered) AS total
        FROM filtered AS j
        JOIN job_roles AS r ON r.code = j.job_role_code
        GROUP BY r.code
        ORDER BY count DESC, r.name, r.code
    """, params)
    return {"items": [
        dict(code=row["code"], name=row["name"], count=row["count"], share=row["count"] / row["total"])
        for row in rows
    ]}
