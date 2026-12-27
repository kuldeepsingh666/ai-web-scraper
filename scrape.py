"""Open a web page in Chrome and return the text a visitor would see."""

import re
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException

PIECE_SIZE = 6000
LOAD_SECONDS = 30
SETTLE_SECONDS = 8


class PageError(Exception):
    """The page couldn't be read. The message is written for the person using the app."""


@dataclass
class Page:
    url: str
    title: str
    pieces: list[str]


def check_address(address):
    """Return a full web address, adding https:// if it's missing."""
    address = address.strip()
    if "://" not in address:
        address = f"https://{address}"
    try:
        parts = urlsplit(address)
        # Reading the port raises ValueError if it isn't a number
        valid = parts.scheme in ("http", "https") and parts.hostname and parts.port != 0 and " " not in address
    except ValueError:
        valid = False
    if not valid:
        raise PageError("That isn't a web address. Try one like https://example.com.")
    return address


def start_chrome():
    options = webdriver.ChromeOptions()
    options.add_argument("--headless=new")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1280,2000")
    driver = webdriver.Chrome(options=options)  # Selenium finds or downloads the matching driver
    driver.set_page_load_timeout(LOAD_SECONDS)
    return driver


def visible_text(driver):
    return driver.execute_script("return document.body ? document.body.innerText : ''") or ""


def wait_for_text(driver):
    """Wait until the text stays the same, because many pages fill themselves in after loading."""
    text = visible_text(driver)
    end = time.monotonic() + SETTLE_SECONDS
    same = 0
    while same < 3 and time.monotonic() < end:
        time.sleep(0.5)
        latest = visible_text(driver)
        same = same + 1 if latest == text and text.strip() else 0
        text = latest
    return text


def load_page(address):
    address = check_address(address)
    host = urlsplit(address).hostname
    unreachable = PageError(f"Chrome couldn't open {host}. Check the address and your connection.")
    try:
        driver = start_chrome()
    except WebDriverException as error:
        raise PageError("Chrome couldn't start. Check that Google Chrome is installed.") from error

    try:
        try:
            driver.get(address)
        except TimeoutException:
            driver.execute_script("window.stop()")  # use what has loaded so far
        if driver.execute_script("return location.protocol") == "chrome-error:":
            raise unreachable
        status = driver.execute_script(
            "return performance.getEntriesByType('navigation')[0]?.responseStatus || 0"
        )
        if status >= 400:
            raise PageError(f"{host} answered with an error ({status}), so there's nothing to read.")
        text = tidy(wait_for_text(driver))
        if not text:
            raise PageError(f"{host} opened, but there's no text on the page.")
        return Page(driver.current_url, driver.title.strip() or host, split_text(text))
    except WebDriverException as error:
        raise unreachable from error
    finally:
        driver.quit()


def tidy(text):
    """Trim each line, and leave at most one empty line in a row."""
    lines = "\n".join(line.strip() for line in text.replace("\xa0", " ").splitlines())
    return re.sub(r"\n{3,}", "\n\n", lines).strip()


def split_text(text, size=PIECE_SIZE):
    """Cut long text into pieces, at a gap or a line end where possible, so no value is cut in half."""
    pieces = []
    while len(text) > size:
        cut = size
        for gap, earliest in (("\n\n", size * 3 // 4), ("\n", size // 2), (" ", size // 2)):
            found = text.rfind(gap, earliest, size)
            if found != -1:
                cut = found + len(gap)
                break
        pieces.append(text[:cut])
        text = text[cut:]
    return [*pieces, text]
