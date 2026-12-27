import json
import threading
import time

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

import main
from scrape import Page, PageError


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "load_page", lambda url: Page(url, "Shop", ["Desk\n₹640"]))
    main.pages.clear()
    return TestClient(main.app, base_url="http://localhost")


def test_a_page_becomes_a_table(client, ollama):
    ollama.rows = [[["Desk", "₹640"]]]
    page = client.post("/api/pages", json={"url": "https://example.com"}).json()
    assert page["title"] == "Shop"
    answer = client.post(f"/api/pages/{page['id']}/table", json={"description": "name and price"})
    events = [json.loads(line) for line in answer.text.splitlines()]
    assert [event["type"] for event in events] == ["columns", "reading", "row", "done"]


def test_says_why_a_page_didnt_open(client, monkeypatch):
    def fail(url):
        raise PageError("That isn't a web address.")
    monkeypatch.setattr(main, "load_page", fail)
    answer = client.post("/api/pages", json={"url": "nope"})
    assert (answer.status_code, answer.json()["detail"]) == (422, "That isn't a web address.")


def test_a_closed_page_has_to_be_opened_again(client):
    answer = client.post("/api/pages/gone/table", json={"description": "name"})
    assert answer.status_code == 404


def test_only_recent_pages_are_kept(client):
    for i in range(main.KEEP_PAGES + 5):
        client.post("/api/pages", json={"url": f"https://example.com/{i}"})
    assert len(main.pages) == main.KEEP_PAGES


def test_the_model_stops_when_you_do(ollama, client):
    server = uvicorn.Server(uvicorn.Config(main.app, port=0, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    address = f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    page = httpx.post(f"{address}/api/pages", json={"url": "https://example.com"}).json()

    ollama.rows, ollama.pause = [[[f"Desk {i}", "₹640"] for i in range(200)]], 0.02
    table = {"description": "name and price", "columns": ["Name", "Price"]}
    with httpx.stream("POST", f"{address}/api/pages/{page['id']}/table", json=table) as answer:
        next(line for line in answer.iter_lines() if '"row"' in line)
    assert ollama.cut_off.wait(3)
    server.should_exit = True


def test_other_websites_cant_use_the_app(client):
    headers = {"sec-fetch-site": "cross-site"}
    assert client.post("/api/pages", json={"url": "https://example.com"}, headers=headers).status_code == 403
    assert client.get("/", headers={"host": "evil.example"}).status_code == 400


def test_an_update_shows_right_away(client):
    for path in ("/", "/static/style.css", "/static/app.js"):
        answer = client.get(path)
        assert (answer.status_code, answer.headers["cache-control"]) == (200, "no-cache")


def test_lists_models_or_says_whats_wrong(client, ollama, monkeypatch):
    assert client.get("/api/models").json() == {"models": ["llama3.2"], "problem": None}
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:9")
    assert "isn't running" in client.get("/api/models").json()["problem"]
