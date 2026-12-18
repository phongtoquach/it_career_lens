from flask import Blueprint, jsonify, request

from ..views.apis.overview import dashboard

print("Define blueprint \"api\" và các route của blueprint \"api\" !")

bp = Blueprint("api", __name__)

bp.add_url_rule("/dashboard", endpoint="homeDashboard", view_func=dashboard, methods=["GET"])