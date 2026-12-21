from importlib.util import find_spec
from pathlib import Path

from flask import Flask

from .db import close_db
from .routes.api import bp as api_bp
from .routes.pages import bp as pages_bp
from .services.compare_services import load_salary_range_model
from .services.salary_models import load_models, supported_values

print("Đang chạy init của package \"app\" !")


def create_app(*, preload_models=True):
    print("Dang chay hàm create_app() để tạo app Flask !")

    app = Flask(__name__)
    project_dir = Path(__file__).resolve().parent.parent
    app.config.from_mapping(
        DATABASE=project_dir / "data" / "it_career_lens_db.db",
        SALARY_MODEL_DIR=project_dir / "ml_models" / "salary_lookup" / "artifacts" / "models",
        SALARY_MAX_EXPERIENCE_YEARS=10,
    )
    if find_spec("config") is not None:
        app.config.from_object("config")
    app.config.from_prefixed_env(prefix="IT_CAREER_LENS")

    app.teardown_appcontext(close_db)

    app.register_blueprint(pages_bp)
    app.register_blueprint(api_bp, url_prefix="/api")

    if preload_models:
        load_app_models(app)

    return app


def load_app_models(app):
    try:
        models = load_models(app.config["SALARY_MODEL_DIR"])
        app.extensions["salary_lookup"] = {"models": models, "supported": supported_values(models)}
    except (OSError, ImportError, AttributeError, TypeError, ValueError, KeyError):
        app.logger.exception("Unable to load salary lookup models")

    try:
        load_salary_range_model()
    except Exception:
        app.logger.exception("Cannot preload salary range model")
