from datetime import datetime, timedelta, timezone

from ..db import get_db


def get_dashboard(days, source, province, role, limit):
    db = get_db()
    end = datetime.now(timezone(timedelta(hours=7))).date()
    start = end - timedelta(days=days - 1)
    params = dict(start=start.isoformat(), end=end.isoformat(), source=source,
                  province=province, role=role, limit=limit)
    roles = [dict(row) for row in db.execute("SELECT code, name FROM job_roles ORDER BY name")]
    names = {item["code"]: item["name"] for item in roles}
    names["all"] = "Tất cả vị trí"
    if role not in names:
        raise ValueError("Vị trí không hợp lệ")

    # Keep one row per posting even when it covers multiple provinces.
    scope = """
        WITH regional AS (
            SELECT id, published_at, job_role_code,
                   (salary_currency = 'VND' AND salary_period = 'MONTH'
                    AND salary_min > 0 AND salary_max >= salary_min) AS eligible
            FROM job_postings
            WHERE published_at BETWEEN :start AND :end
              AND (:source = 'all' OR source_id = :source)
        ), filtered AS (
            SELECT * FROM regional
            WHERE :province = 'all' OR id IN (
                SELECT job_posting_id FROM job_posting_provinces WHERE province_id = :province
            )
        ), skill_group AS (
            SELECT * FROM filtered WHERE :role = 'all' OR job_role_code = :role
        )
    """

    def query(sql):
        return db.execute(scope + sql, params)

    total, distinct, salaries, group_size = query("""
        SELECT COUNT(*), COUNT(DISTINCT job_role_code), COALESCE(SUM(eligible), 0),
               (SELECT COUNT(*) FROM skill_group) FROM filtered
    """).fetchone()

    counts = dict(query("""
        SELECT date(published_at, 'weekday 0', '-6 days') AS monday, COUNT(*)
        FROM filtered GROUP BY monday
    """))
    weeks = []
    monday = start - timedelta(days=start.weekday())
    while monday <= end:
        first = max(start, monday)
        last = min(end, monday + timedelta(days=6))
        weeks.append(dict(label=f"{first:%d/%m}", rangeLabel=f"{first:%d/%m} – {last:%d/%m}",
                          count=counts.get(monday.isoformat(), 0)))
        monday += timedelta(days=7)

    provinces = query("""
        SELECT CAST(p.id AS TEXT) AS id, p.short_name AS name, COUNT(*) AS count
        FROM regional j JOIN job_posting_provinces x ON x.job_posting_id = j.id
        JOIN provinces p ON p.id = x.province_id
        GROUP BY p.id ORDER BY count DESC, name LIMIT :limit
    """)
    skills = query("""
        SELECT s.id, s.name, COUNT(*) AS count
        FROM skill_group j JOIN job_posting_skills x ON x.job_posting_id = j.id
        JOIN skills s ON s.id = x.skill_id
        GROUP BY s.id ORDER BY count DESC, s.name LIMIT 10
    """)
    ranking = query("""
        SELECT r.code, r.name, COUNT(*) AS count
        FROM filtered j JOIN job_roles r ON r.code = j.job_role_code
        GROUP BY r.code ORDER BY count DESC, r.name
    """)

    return {
        "jobRoles": roles,
        "dateRange": dict(label=f"{start:%d/%m/%Y} – {end:%d/%m/%Y}", periodDays=days),
        "summary": dict(totalPostings=total, distinctRolesCount=distinct,
                        numericSalaryCount=salaries, numericSalaryRate=salaries / total if total else 0),
        "weeklyTrend": weeks,
        "provinceRanking": dict(items=[dict(row) for row in provinces]),
        "skillRanking": dict(roleName=names[role], groupTotalPostings=group_size,
                             items=[dict(row, share=row["count"] / group_size) for row in skills]),
        "roleRanking": dict(items=[dict(row, share=row["count"] / total) for row in ranking]),
    }
