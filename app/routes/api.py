from flask import Blueprint

from ..views.apis import salary_lookup
from ..views.apis.compare import compare
from ..views.apis.job_postings import jobSkills
from ..views.apis import overview
from ..views.apis.language_comparison import predict_language_comparison

print("Define blueprint \"api\" và các route của blueprint \"api\" !")

bp = Blueprint("api", __name__)

bp.add_url_rule("/home/summary", endpoint="homeSummary", view_func=overview.summary, methods=["GET"])
bp.add_url_rule("/home/weekly-trend", endpoint="homeWeeklyTrend", view_func=overview.weekly_trend, methods=["GET"])
bp.add_url_rule("/home/provinces", endpoint="homeProvinces", view_func=overview.province_ranking, methods=["GET"])
bp.add_url_rule("/home/skills", endpoint="homeSkills", view_func=overview.skill_ranking, methods=["GET"])
bp.add_url_rule("/home/roles", endpoint="homeRoles", view_func=overview.role_ranking, methods=["GET"])
bp.add_url_rule("/salary/skills", endpoint="salarySkills", view_func=salary_lookup.skills, methods=["GET"])
bp.add_url_rule("/salary/predict", endpoint="salaryPrediction", view_func=salary_lookup.prediction, methods=["POST"])
bp.add_url_rule("/salary/experience-series", endpoint="salaryExperience", view_func=salary_lookup.experience, methods=["POST"])
bp.add_url_rule("/salary/top-provinces", endpoint="salaryProvinces", view_func=salary_lookup.provinces, methods=["POST"])
bp.add_url_rule("/compare", endpoint="compare", view_func=compare, methods=["GET"])
bp.add_url_rule("/language-comparison/predict",endpoint="predictLanguageComparison",view_func=predict_language_comparison,methods=["POST"])
bp.add_url_rule("/jobs/skills", endpoint="jobSkills", view_func=jobSkills, methods=["GET"])
