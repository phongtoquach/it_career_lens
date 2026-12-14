from flask import render_template

from ...db import get_db

print("[views.pages.general] Define các hàm cho các route !")


def homePage():
    return render_template("index.html", jobRoleName="Backend developer")


def provincesListPage():
    return render_template("provinces_list.html")