from app import create_app

app = create_app()

print("Data cua app.config : ", app.config)

if __name__ == "__main__":
    app.run(
        host=app.config["HOST"],
        port=app.config["PORT"],
        debug=app.config["DEBUG"],
    )
