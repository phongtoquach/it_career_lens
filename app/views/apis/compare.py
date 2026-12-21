from flask import current_app, jsonify, request

from ...services.compare_services import comparison_options, matching_postings, predict_ranges


def compare():
    args = request.args
    mode = args.get("mode")
    try:
        options = comparison_options()
        if mode not in ("roles", "provinces", "languages"):
            return jsonify(error="Chế độ so sánh không hợp lệ."), 400
        level = args.get("jobLevel", "")
        if level and level not in options["levels"]:
            return jsonify(error="Cấp bậc không hợp lệ."), 400
        years = float(args["experienceYears"]) if args.get("experienceYears") else None
        if years is not None and not 0 <= years <= 40:
            return jsonify(error="Kinh nghiệm phải từ 0 đến 40 năm."), 400
        filters = []
        sides = []
        for suffix in ("A", "B"):
            role = args["role" + (suffix if mode == "roles" else "Shared")]
            province = args["province" + (suffix if mode == "provinces" else "Shared")]
            language = args["lang" + suffix] if mode == "languages" else ""
            role_name = options["roles"][role]
            if mode == "languages" and province == "all":
                province = ""
                location = "Không chỉ định tỉnh/thành"
            else:
                location = options["provinces"][province]
            lang_name = options["languages"][language] if mode == "languages" else None
            label = dict(roles=role_name, provinces=location, languages=lang_name)[mode]
            filters.append((role, province, language))
            sides.append(dict(label=label, excludedSkillName=lang_name))
        if filters[0] == filters[1]:
            return jsonify(error="Vui lòng chọn hai đối tượng khác nhau."), 400
    except (KeyError, ValueError):
        return jsonify(error="Vui lòng kiểm tra lại thông tin so sánh."), 400

    groups = []
    for side, (role, province, language) in zip(sides, filters):
        postings, stats = matching_postings(role, province, language, years, level)
        if not postings:
            return jsonify(error=f"Không có tin tuyển dụng phù hợp cho {side['label']}. Hãy thử đổi bộ lọc."), 422
        groups.append(postings)
        side.update(stats)

    try:
        ranges = predict_ranges(groups, years)
    except Exception:
        current_app.logger.exception("Random Forest prediction failed")
        return jsonify(error="Không thể dự đoán lương. Vui lòng thử lại."), 503

    for side, salary_range in zip(sides, ranges):
        side.update(salary_range)

    scope = dict(roles=location, provinces=role_name, languages=f"{role_name} · {location}")
    return jsonify(sideA=sides[0], sideB=sides[1], mode=mode, experienceYears=years, jobLevel=level,
                   sharedPostingCount=len(groups[0].keys() & groups[1].keys()), contextSummary=scope[mode])
