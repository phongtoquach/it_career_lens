import sqlite3

from flask import current_app, jsonify, request

from ...services import salary_lookup_services as lookup
from ...services.salary_models import predict_salary, predict_salary_range


def salary_request(handler, *, json_body=False):
    if json_body:
        if not request.is_json:
            return jsonify(error="Yêu cầu phải dùng Content-Type: application/json."), 415
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify(error="Nội dung yêu cầu phải là một JSON object hợp lệ."), 400

    extension = current_app.extensions.get("salary_lookup")
    if extension is None:
        return jsonify(error="Mô hình lương chưa sẵn sàng. Vui lòng thử lại sau."), 503
    try:
        models = extension["models"]
        supported = extension["supported"]
        # print("Data cua extension[\"supported\"] : ", supported)

        if json_body:
            return jsonify(handler(models, supported, payload))
        
        return jsonify(handler(models, supported))
    except lookup.SalaryFilterError as error:
        return jsonify(error=str(error)), 400
    except (sqlite3.Error, ArithmeticError, ValueError):
        current_app.logger.exception("Salary lookup failed")
        return jsonify(error="Tạm thời không thể tải kết quả tra cứu lương."), 500


def skills():
    def response(_models, supported):
        role = request.args.get("job_role_code", "")
        lookup.get_role_name(role, supported)
        return {"items": lookup.get_role_skills(role, supported)}

    return salary_request(response)


def prediction():
    def response(models, supported, payload):
        row, context = lookup.read_filters(payload, supported)

        print("[prediction] data cua row - data truyen vao de du doan : ", row)

        salary = predict_salary(models["ridge"], [row])[0]
        lower, upper = predict_salary_range(models["quantile"], row)
        return {
            "salary_vnd_month": salary,
            "range_min_vnd_month": lower,
            "range_max_vnd_month": upper,
            **context,
        }

    return salary_request(response, json_body=True)


def experience():
    def response(models, supported, payload):
        row, context = lookup.read_filters(payload, supported)
        cap = context["max_experience_years"]
        years = context["effective_years"]
        milestones = set(range(int(cap) + 1))
        milestones.add(cap)
        if years is not None:
            milestones.add(years)
        milestones = sorted(milestones)
        rows = [dict(row, experience_min_years=milestone) for milestone in milestones]
        print("rows : ", rows)

        salaries = predict_salary(models["ridge"], rows)
        print("Data cua salaries : ", salaries)

        return {
            "points": [
                {"years": milestone, "salary_vnd_month": salary}
                for milestone, salary in zip(milestones, salaries)
            ],
            **context,
        }

    return salary_request(response, json_body=True)


def provinces():
    def response(models, supported, payload):
        row, context = lookup.read_filters(payload, supported)
        items = lookup.top_provinces(row["job_role_code"], context["effective_years"])
        ridge_provinces = set(models["ridge"]["province_encoder"].classes_)
        eligible = [item for item in items if item["id"] in ridge_provinces]
        for item in items:
            item["salary_vnd_month"] = None
        if eligible:
            rows = [dict(row, province_ids=[item["id"]]) for item in eligible]
            for item, salary in zip(eligible, predict_salary(models["ridge"], rows)):
                item["salary_vnd_month"] = salary
        return {"items": items, **context}

    return salary_request(response, json_body=True)
