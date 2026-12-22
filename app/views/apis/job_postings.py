from flask import jsonify, request

from ...services.job_posting_services import get_posting_skills


def jobSkills():
    role = request.args.get("role", "").strip()
    skills = get_posting_skills(None if role in ("", "all") else role)
    return jsonify(items=[{"id": str(skill_id), "name": name} for skill_id, name in skills.items()])
