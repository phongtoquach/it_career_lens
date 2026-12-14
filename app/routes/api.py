from flask import Blueprint, jsonify, request

from ..services.analytics import get_job_demand

print("Define blueprint \"api\" và các route của blueprint \"api\" !")

bp = Blueprint("api", __name__)


@bp.get("/stats/demand")
def demand_stats():
    city = request.args.get("city", "").strip()
    return jsonify({"items": get_job_demand(city)})
