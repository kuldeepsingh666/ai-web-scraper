"""Builds the demo website and uses it in Chrome, at the kind of address GitHub Pages gives it."""

import sys
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from test_scrape import needs_chrome

from scrape import start_chrome

sys.path.insert(0, str(Path(__file__).parent.parent / "demo"))


@pytest.fixture
def address(tmp_path, monkeypatch):
    import build

    monkeypatch.setattr(build, "SITE", tmp_path / "ai-web-scraper")
    build.build()
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=tmp_path))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/ai-web-scraper/"
    server.shutdown()


def wait_for(driver, script):
    end = time.monotonic() + 15
    while time.monotonic() < end:
        if result := driver.execute_script(f"return {script}"):
            return result
        time.sleep(0.1)
    raise AssertionError(f"This never happened: {script}")


def test_every_version_has_its_own_files(tmp_path):
    from build import name_by_content

    names = []
    for color in ("yellow", "green", "yellow"):
        folder = tmp_path / str(len(names)) / "static"
        folder.mkdir(parents=True)
        (folder / "style.css").write_text(f"body {{ color: {color} }}")
        names.append(name_by_content(folder))
    assert names[0] == names[2] != names[1]


@needs_chrome
def test_both_samples_become_tables(address):
    driver = start_chrome()
    try:
        for index, rows in ((0, 12), (1, 8)):
            driver.get(address)
            wait_for(driver, "document.querySelectorAll('#url option').length === 2")
            driver.execute_script("document.getElementById('url').selectedIndex = arguments[0]", index)
            driver.execute_script("document.querySelector('#open button').click()")
            wait_for(driver, "!document.getElementById('ask').hidden")
            driver.execute_script("document.getElementById('go').click()")
            wait_for(driver, "document.getElementById('status').textContent.includes('Choose a row')")
            assert driver.execute_script("return document.querySelectorAll('#table tbody tr').length") == rows
            assert driver.execute_script("return document.querySelectorAll('#table .unsure').length") == 1
    finally:
        driver.quit()
