import os

# Tests never touch the real database or create local callback db files.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["CALLBACK_DB_PATH"] = ":memory:"
