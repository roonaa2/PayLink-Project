from fastapi.testclient import TestClient

from app.main import app


def test_demo_page_is_served_and_kept_out_of_the_api_docs():
    client = TestClient(app)  # not started as a context manager, so no database is needed

    page = client.get("/app")

    assert page.status_code == 200
    assert page.headers["content-type"].startswith("text/html")
    assert "PayLink" in page.text
    assert "/app" not in client.get("/openapi.json").json()["paths"]
