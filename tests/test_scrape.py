import re
import shutil

import pytest

from scrape import PageError, check_address, load_page, split_text, tidy

needs_chrome = pytest.mark.skipif(
    not any(map(shutil.which, ("google-chrome", "chrome", "chromium"))), reason="Chrome isn't installed"
)


@pytest.mark.parametrize("address, result", [
    ("example.com/shop", "https://example.com/shop"),
    (" http://localhost:8000 ", "http://localhost:8000"),
    ("localhost:8000/a", "https://localhost:8000/a"),
])
def test_addresses_are_completed(address, result):
    assert check_address(address) == result


@pytest.mark.parametrize("address", [
    "file:///etc/passwd", "chrome://settings", "view-source:https://example.com",
    "javascript:alert(1)", "https://", "two words", "",
])
def test_only_web_addresses_are_opened(address):
    with pytest.raises(PageError):
        check_address(address)


def test_tidy_keeps_the_gaps_between_items():
    assert tidy("  Desk \n\n\n\n\xa0\n Price:\xa0$5  \n") == "Desk\n\nPrice: $5"


def test_pieces_end_at_line_ends_and_lose_nothing():
    text = "\n".join(f"Shelf {i} costs ₹{i * 1000:,}" for i in range(2000))
    pieces = split_text(text)
    assert "".join(pieces) == text
    assert all(len(piece) <= 6000 for piece in pieces)
    assert all(piece.endswith("\n") for piece in pieces[:-1])


def test_text_without_gaps_is_still_split():
    assert [len(piece) for piece in split_text("a" * 13000)] == [6000, 6000, 1000]


@needs_chrome
def test_reads_what_a_visitor_sees(website):
    page = load_page(website("""<title>Shop</title><style>p{color:red}</style>
        <p>Desk</p><p style="display:none">Hidden</p><p id="late"></p>
        <script>setTimeout(() => late.textContent = "Price: ₹640", 700)</script>"""))
    assert page.title == "Shop"
    assert page.pieces == ["Desk\n\nPrice: ₹640"]


@needs_chrome
@pytest.mark.parametrize("html, status, message", [
    ("<p>Not here</p>", 404, "error (404)"),
    ("<img alt=''>", 200, "no text"),
])
def test_says_why_a_page_cant_be_read(website, html, status, message):
    with pytest.raises(PageError, match=re.escape(message)):
        load_page(website(html, status))


@needs_chrome
def test_says_when_a_site_cant_be_reached():
    with pytest.raises(PageError, match="couldn't open 127.0.0.1"):
        load_page("http://127.0.0.1:9")
