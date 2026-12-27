"""A stand-in for Ollama and a small website, so the tests need no model and no internet."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


class FakeOllama:
    """Answers like Ollama's API, with whatever the test put in `columns` and `rows`."""

    def __init__(self):
        self.columns = ["Name", "Price"]
        self.rows = []  # one list of rows, or an Exception, for each piece
        self.models = [("llama3.2:latest", ["llama"]), ("nomic-embed-text:latest", ["nomic-bert"])]
        self.requests = []
        self.pause = 0  # seconds between the parts of an answer
        self.cut_off = threading.Event()  # the app hung up before the answer was finished

    def reply(self, body):
        self.requests.append(body)
        wanted = body["format"]["properties"]
        if "columns" in wanted:
            return {"columns": self.columns}
        rows = self.rows.pop(0) if self.rows else []
        if isinstance(rows, Exception):
            raise rows
        names = list(wanted["rows"]["items"]["properties"])
        return {"rows": [dict(zip(names, row)) for row in rows]}


def serve(handler):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"


@pytest.fixture
def ollama(monkeypatch):
    fake = FakeOllama()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, status, *lines):
            self.send_response(status)
            self.send_header("Content-Type", "application/x-ndjson")
            self.end_headers()
            try:
                for line in lines:
                    self.wfile.write(json.dumps(line).encode() + b"\n")
                    time.sleep(fake.pause)
            except OSError:
                fake.cut_off.set()

        def do_GET(self):
            models = [{"model": name, "details": {"families": kinds}} for name, kinds in fake.models]
            self.send(200, {"models": models})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if body["model"] not in [name.removesuffix(":latest") for name, _ in fake.models]:
                return self.send(404, {"error": "model not found"})
            try:
                text = json.dumps(fake.reply(body), ensure_ascii=False)
            except Exception as error:
                return self.send(500, {"error": str(error)})
            parts = [text[i : i + 7] for i in range(0, len(text), 7)]
            lines = [{"message": {"role": "assistant", "content": part}, "done": False} for part in [*parts, ""]]
            lines[-1] |= {"done": True, "done_reason": "stop"}
            self.send(200, *lines)

    server, address = serve(Handler)
    monkeypatch.setenv("OLLAMA_HOST", address)
    yield fake
    server.shutdown()


@pytest.fixture
def website():
    """A function that serves the HTML it's given and returns its address."""
    servers = []

    def start(html, status=200):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(html.encode())

        server, address = serve(Handler)
        servers.append(server)
        return address

    yield start
    for server in servers:
        server.shutdown()
