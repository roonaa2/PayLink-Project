import os

# Tests never touch the real database. This runs before the app is imported.
os.environ["DATABASE_URL"] = "sqlite://"