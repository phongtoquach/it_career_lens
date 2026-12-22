from flask import Blueprint

from ..views.pages.general import homePage, salaryLookupPage, comparePage
from ..views.pages.job_postings import jobsListPage, jobDetailPage

print("Define blueprint \"pages\" và các route của blueprint \"pages\" !")

bp = Blueprint("pages", __name__)

# trang Home
bp.add_url_rule("/", endpoint="home", view_func=homePage, methods=["GET"])

# trang Tra cứu mức lương
bp.add_url_rule("/salary-lookup", endpoint="salaryLookupPage", view_func=salaryLookupPage, methods=["GET"])

# trang So sánh mức lương
bp.add_url_rule("/compare", endpoint="comparePage", view_func=comparePage, methods=["GET"])

# trang Danh sách các tin tuyển dụng từ các website tuyển dụng
bp.add_url_rule("/jobs", endpoint="jobsListPage", view_func=jobsListPage, methods=["GET"])

# trang chi tiết của 1 tin tuyển dụng
bp.add_url_rule("/job-detail", endpoint="jobDetailPage", view_func=jobDetailPage, methods=["GET"])