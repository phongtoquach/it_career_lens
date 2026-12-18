from flask import Blueprint

from ..views.pages.general import homePage, salaryLookupPage

print("Define blueprint \"pages\" và các route của blueprint \"pages\" !")

bp = Blueprint("pages", __name__)

# trang Home
bp.add_url_rule("/", endpoint="home", view_func=homePage, methods=["GET"])

# trang Tra cứu mức lương
bp.add_url_rule("/salary-lookup", endpoint="salaryLookupPage", view_func=salaryLookupPage, methods=["GET"])
