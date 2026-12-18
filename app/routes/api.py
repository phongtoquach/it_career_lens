from flask import Blueprint, jsonify, request

from ..services.dashboard import get_dashboard
from ..services.analytics import get_job_demand

print("Define blueprint \"api\" và các route của blueprint \"api\" !")

bp = Blueprint("api", __name__)


@bp.get("/dashboard")
def dashboard():
    days = request.args.get("period", "90")
    limit = request.args.get("limit", "5")
    source = request.args.get("source", "all")
    province = request.args.get("province", "all")
    role = request.args.get("role", "all")
    if days not in ("30", "90") or limit not in ("5", "10"):
        return jsonify(error="Khoảng thời gian hoặc giới hạn không hợp lệ"), 400
    for value in (source, province):
        if value != "all" and not (value.isascii() and value.isdecimal() and len(value) <= 18 and int(value) > 0):
            return jsonify(error="Mã nguồn hoặc tỉnh/thành không hợp lệ"), 400
    try:
        return jsonify(get_dashboard(int(days), source, province, role, int(limit)))
    except ValueError as error:
        return jsonify(error=str(error)), 400
