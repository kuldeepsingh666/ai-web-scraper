"""Build the demo website into site/, for GitHub Pages: python demo/build.py

GitHub Pages can't run Chrome or a model. So this opens the sample pages with the app's own code,
checks the prepared answers in examples.json the way it checks a model's, and saves what the app
would send. The website then replays that in the app's own page.
"""

import asyncio
import hashlib
import json
import shutil
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import parse
from scrape import load_page

DEMO, SITE = ROOT / "demo", ROOT / "site"
REPOSITORY = "https://github.com/kuldeepsingh666/ai-web-scraper"

CHANGES = {
    "<title>AI Web Scraper</title>": "<title>AI Web Scraper demo</title>",
    'src="static/app.js"': 'src="static/demo.js"',
    '<input id="url" type="text" inputmode="url" autocomplete="url" autocapitalize="none" spellcheck="false" '
    'maxlength="2000" placeholder="https://" required>': '<select id="url"></select>',
    'Put its address in the bar at the top. <button id="example" type="button" class="link">Try a practice shop'
    "</button>": "Choose a sample in the bar at the top, then press Open. The app itself opens real websites.",
    '<p class="gap"></p>': f'<p>Get the app</p>\n      <p><a href="{REPOSITORY}">See it on GitHub</a>. Made by '
    '<a href="https://kuldeepsingh666.github.io/portfolio/">Kuldeep Singh</a>.</p>\n      <p class="gap"></p>',
    '<textarea id="description" rows="1" maxlength="1000" placeholder="the name, price and delivery time" '
    "required></textarea>": '<textarea id="description" rows="1" readonly></textarea>',
    '<label for="columns">': '<label for="columns" hidden>',
    '<input id="columns"': '<input id="columns" hidden',
    '<p id="problem"': '<p>The request and the answers were prepared for this demo, with one mistake on purpose. '
    f'<a href="{REPOSITORY}">Get the app</a> to use it on real websites, with your own requests.</p>\n  <p id="problem"',
}


def open_sample(name):
    """Read a sample page in Chrome, exactly as the app does."""
    handler = partial(SimpleHTTPRequestHandler, directory=DEMO)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        return load_page(f"http://127.0.0.1:{server.server_port}/{name}")
    finally:
        server.shutdown()


async def replay(pieces, example):
    """What the app would send if a model gave the prepared answers."""

    async def prepared(*_):
        for row in example["rows"]:
            yield row

    with patch("parse.read_rows", prepared):
        return [event async for event in parse.make_table(pieces, example["description"], example["columns"])]


def name_by_content(folder):
    """Rename a folder after what's in it, and return its new name.

    Browsers keep files for a while. A new name for every version stops them from
    showing a new page with the styles and scripts of an old one.
    """
    digest = hashlib.sha256()
    for file in sorted(folder.rglob("*")):
        if file.is_file():
            digest.update(file.relative_to(folder).as_posix().encode() + b"\0" + file.read_bytes())
    return folder.rename(folder.with_name(f"{folder.name}-{digest.hexdigest()[:10]}")).name


def build():
    shutil.rmtree(SITE, ignore_errors=True)
    shutil.copytree(ROOT / "static", SITE / "static", ignore=shutil.ignore_patterns("index.html"))
    shutil.copy(DEMO / "demo.js", SITE / "static")

    samples = []
    for example in json.loads((DEMO / "examples.json").read_text()):
        shutil.copy(DEMO / example["page"], SITE)
        page = open_sample(example["page"])
        if len(page.pieces) != 1:
            raise SystemExit(f"{example['page']} is too long for the demo.")
        events = asyncio.run(replay(page.pieces, example))
        cells = [cell for event in events if event["type"] == "row" for cell in event["cells"]]
        missing = [cell["value"] for cell in cells if cell["value"] and not cell["at"]]
        if len(missing) != 1:
            raise SystemExit(f"{example['page']} should have one mistake, but these aren't on the page: {missing}")
        samples.append({
            "url": example["page"],
            "title": page.title,
            "pieces": page.pieces,
            "description": example["description"],
            "events": events,
        })
    (SITE / "static" / "samples.json").write_text(json.dumps(samples, ensure_ascii=False))

    html = (ROOT / "static" / "index.html").read_text()
    for before, after in CHANGES.items():
        if html.count(before) != 1:
            raise SystemExit(f"static/index.html has changed, so the demo needs an update. Not found: {before}")
        html = html.replace(before, after)
    (SITE / "index.html").write_text(html.replace('"static/', f'"{name_by_content(SITE / "static")}/'))
    print(f"Built {SITE} with {len(samples)} sample pages")


if __name__ == "__main__":
    build()
