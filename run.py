from werkzeug.serving import is_running_from_reloader

from app import create_app, load_app_models

app = create_app(preload_models=False)
watcher = __name__ == "__main__" and app.debug and not is_running_from_reloader()
if not watcher:
    load_app_models(app)

if __name__ == "__main__":
    app.run(
        host=app.config["HOST"],
        port=app.config["PORT"],
        debug=app.config["DEBUG"],
    )
