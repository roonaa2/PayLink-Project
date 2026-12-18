"""A simple demo web page on top of the REST API. The brief: "Marks are for the backend."

The page is one static HTML file. It holds no business logic: every action is a call to an
existing endpoint, and the page shows each call and its answer.
"""
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse

PAGE = Path(__file__).parent / "index.html"

router = APIRouter()


@router.get("/app", include_in_schema=False)
def demo_page() -> FileResponse:
    return FileResponse(PAGE, media_type="text/html")
