from flask import Blueprint

from ..views.pages.general import homePage, provincesListPage

print("Define blueprint \"pages\" và các route của blueprint \"pages\" !")

bp = Blueprint("pages", __name__)

# trang Home
bp.add_url_rule("/", endpoint="home", view_func=homePage, methods=["GET"])

# show danh sách provinces
bp.add_url_rule("/provinces-list", endpoint="provincesListPage", view_func=provincesListPage, methods=["GET"])
