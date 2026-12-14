from flask import Flask

from .db import close_db
from .routes.api import bp as api_bp
from .routes.pages import bp as pages_bp

print("Đang chạy init của package \"app\" !")


def create_app():
    print("Dang chay hàm create_app() để tạo app Flask !")

    app = Flask(__name__)
    app.config.from_object("config")

    app.teardown_appcontext(close_db)

    app.register_blueprint(pages_bp)
    app.register_blueprint(api_bp, url_prefix="/api")

    return app
