from flask import Blueprint

from ..views.apis import salary_lookup
from ..views.apis.compare import compare
from ..views.apis.overview import dashboard
from ..views.apis.language_comparison import predict_language_comparison

print("Define blueprint \"api\" và các route của blueprint \"api\" !")

bp = Blueprint("api", __name__)

bp.add_url_rule("/dashboard", endpoint="homeDashboard", view_func=dashboard, methods=["GET"])
bp.add_url_rule("/salary/skills", endpoint="salarySkills", view_func=salary_lookup.skills, methods=["GET"])
bp.add_url_rule("/salary/predict", endpoint="salaryPrediction", view_func=salary_lookup.prediction, methods=["POST"])
bp.add_url_rule("/salary/experience-series", endpoint="salaryExperience", view_func=salary_lookup.experience, methods=["POST"])
bp.add_url_rule("/salary/top-provinces", endpoint="salaryProvinces", view_func=salary_lookup.provinces, methods=["POST"])
bp.add_url_rule("/compare", endpoint="compare", view_func=compare, methods=["GET"])
bp.add_url_rule("/language-comparison/predict",endpoint="predictLanguageComparison",view_func=predict_language_comparison,methods=["POST"])
