from flask import jsonify, request

from ...services import overview_services as overview


def optional_id(name):
    value = request.args.get(name, "all")
    if value == "all":
        return None
    if not (value.isascii() and value.isdecimal() and len(value) <= 18 and int(value) > 0):
        raise ValueError("Mã nguồn hoặc tỉnh/thành không hợp lệ")
    return int(value)


def respond(service, *, use_province=False, **filters):
    try:
        filters["source"] = optional_id("source")
        if use_province:
            filters["province"] = optional_id("province")
        return jsonify(service(**filters))
    except ValueError as error:
        return jsonify(error=str(error)), 400


def summary():
    return respond(overview.get_summary, use_province=True)


def weekly_trend():
    return respond(overview.get_weekly_trend, use_province=True)


def province_ranking():
    limit = request.args.get("limit", "5")
    if limit not in ("5", "10"):
        return jsonify(error="Giới hạn phải là 5 hoặc 10"), 400
    return respond(overview.get_province_ranking, limit=int(limit))


def skill_ranking():
    role = request.args.get("role", "all")
    return respond(overview.get_skill_ranking, use_province=True, role=role)


def role_ranking():
    return respond(overview.get_role_ranking, use_province=True)
