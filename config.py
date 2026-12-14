from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
DATABASE = PROJECT_DIR / "data" / "it_career_lens_db.db"

HOST = "127.0.0.1"
PORT = 5006
DEBUG = True
