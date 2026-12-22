import sqlite3

from flask import current_app, render_template

from ...db import get_db
from ...services.compare_services import comparison_options
from ...services.salary_lookup_services import get_form_options

print("[views.pages.general] Define các hàm cho các route !")


def homePage():
    db = get_db()

    roleCodes = db.execute("""WITH job_role_codes_list AS (
        SELECT
            jp.job_role_code
        FROM job_postings AS jp
        WHERE NULLIF(TRIM(jp.job_role_code), '') IS NOT NULL
        GROUP BY jp.job_role_code
    )
    SELECT code, name
    FROM job_roles jr
    WHERE jr.code IN (SELECT job_role_code FROM job_role_codes_list)
    ORDER BY jr.name, jr.code""").fetchall()

    print("so luong cua roleCodes : ", len(roleCodes))

    return render_template(
        "index.html",
        sources=db.execute("SELECT id, name FROM job_sources ORDER BY name").fetchall(),
        roles=roleCodes,
        provinces=db.execute("SELECT id, short_name FROM provinces ORDER BY short_name").fetchall(),
    )


def salaryLookupPage():
    extension = current_app.extensions.get("salary_lookup")
    if extension is None:
        return render_template("salary_lookup.html", salary_unavailable=True), 503
    try:
        options = get_form_options(extension["supported"])
    except sqlite3.Error:
        current_app.logger.exception("Unable to read salary lookup options")
        return render_template("salary_lookup.html", salary_database_unavailable=True), 503
    return render_template(
        "salary_lookup.html",
        max_years=current_app.config["SALARY_MAX_EXPERIENCE_YEARS"],
        **options,
    )


def comparePage():
    try:
        options = comparison_options()
    except Exception:
        current_app.logger.exception("Failed to load salary comparison options")
        options = None
    return render_template("compare.html", options=options)


# def jobsListPage():
#     return render_template("jobs_list.html")


# def jobDetailPage():
#     return render_template("job_detail.html")