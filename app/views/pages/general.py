from flask import render_template

from ...db import get_db

print("[views.pages.general] Define các hàm cho các route !")


def homePage():
    db = get_db()
    return render_template(
        "index.html",
        sources=db.execute("SELECT id, name FROM job_sources ORDER BY name").fetchall(),
        provinces=db.execute("SELECT id, short_name FROM provinces ORDER BY short_name").fetchall(),
    )


def salaryLookupPage():
    return render_template("salary_lookup.html")


def comparePage():
    return render_template("compare.html")


def jobsListPage():
    return render_template("jobs_list.html")


def jobDetailPage():
    return render_template("job_detail.html")