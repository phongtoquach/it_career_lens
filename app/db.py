import sqlite3

from flask import current_app, g


def get_db():
    print("[get_db] Dang chay hàm get_db() !")
    if "db" not in g:
        print("[get_db] chưa có attribute \"db\" trong object global !")
        connection = sqlite3.connect(current_app.config["DATABASE"])
        connection.row_factory = sqlite3.Row
        g.db = connection

    return g.db


def close_db(_error=None):
    connection = g.pop("db", None)

    if connection is not None:
        connection.close()
