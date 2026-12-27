"""The web app: python main.py, then open http://localhost:8000."""

import asyncio
import json
import os
import secrets
from collections import OrderedDict
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from parse import DEFAULT_MODEL, ModelError, installed_models, make_table
from scrape import PageError, load_page

STATIC = Path(__file__).parent / "static"
KEEP_PAGES = 20

HEADERS = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-cache",  # after an update, the browser asks for the new files
}


app = FastAPI(title="AI Web Scraper", docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
app.mount("/static", StaticFiles(directory=STATIC), name="static")
pages = OrderedDict()  # the pages opened most recently, by id


class PageRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2000)


class TableRequest(BaseModel):
    description: str = Field(min_length=1, max_length=1000)
    columns: list[str] = Field(default=[], max_length=50)
    model: str = Field(default=DEFAULT_MODEL, min_length=1, max_length=200)


@app.middleware("http")
async def protect(request: Request, call_next):
    """Only this app's own page may use it, not another website open in the same browser."""
    sender = request.headers.get("sec-fetch-site", "none")
    if request.method == "POST" and sender not in ("none", "same-origin"):
        return JSONResponse({"detail": "Open the app's own page to use it."}, 403)
    response = await call_next(request)
    response.headers.update(HEADERS)
    return response


async def in_own_task(events):
    """Pass the events on from a separate task.

    When someone presses Stop, the web server ends its own task in a way that leaves LangChain's
    connection open, and the model would carry on. Cancelling a separate task closes it.
    """
    queue = asyncio.Queue()

    async def read():
        try:
            async for event in events:
                queue.put_nowait(event)
        finally:
            queue.put_nowait(None)

    task = asyncio.create_task(read())
    try:
        while event := await queue.get():
            yield event
        await task
    finally:
        task.cancel()


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/api/models")
async def list_models():
    """The models that Ollama has on this computer."""
    try:
        names = await installed_models()
    except ModelError as error:
        return {"models": [], "problem": str(error)}
    if not names:
        return {"models": [], "problem": f"Ollama has no model yet. Run: ollama pull {DEFAULT_MODEL}"}
    return {"models": names, "problem": None}


@app.post("/api/pages")
def open_page(request: PageRequest):
    """Open a web page and return its text, cut into pieces that fit the model."""
    try:
        page = load_page(request.url)
    except PageError as error:
        raise HTTPException(422, str(error)) from error
    page_id = secrets.token_urlsafe(12)
    pages[page_id] = page
    while len(pages) > KEEP_PAGES:
        pages.popitem(last=False)
    return {"id": page_id, "url": page.url, "title": page.title, "pieces": page.pieces}


@app.post("/api/pages/{page_id}/table")
async def read_table(page_id: str, request: TableRequest):
    """Read an open page into a table. The answer is one JSON event per line, as they happen."""
    page = pages.get(page_id)
    if not page:
        raise HTTPException(404, "This page is no longer open. Open it again.")

    events = make_table(page.pieces, request.description, request.columns, request.model)

    async def lines():
        async for event in in_own_task(events):
            yield json.dumps(event, ensure_ascii=False) + "\n"

    return StreamingResponse(lines(), media_type="application/x-ndjson")


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", "8000")))
