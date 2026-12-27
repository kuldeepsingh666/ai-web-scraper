import asyncio

import pytest

from parse import Checker, clean_columns, find_value, installed_models, make_table

PAGE = "Oak desk\nPrice: ₹ 18,499\nDelivery: 5 days\n\n🪑 Café chair\nPrice: ₹6,250\nDelivery: 5 days"


def run(pieces, **options):
    async def collect():
        return [event async for event in make_table(pieces, "the name and price", **options)]
    return asyncio.run(collect())


def values(events):
    return [[cell["value"] for cell in event["cells"]] for event in events if event["type"] == "row"]


def test_rows_come_with_their_place_on_the_page(ollama):
    ollama.rows = [[["Oak desk", "₹18,499"], ["Café chair", "₹6,250"]]]
    events = run([PAGE])
    assert [event["type"] for event in events] == ["columns", "reading", "row", "row", "done"]
    assert values(events) == [["Oak desk", "₹18,499"], ["Café chair", "₹6,250"]]
    as_browser = PAGE.encode("utf-16-le")
    places = [cell["at"] for event in events if event["type"] == "row" for cell in event["cells"]]
    found = [as_browser[start * 2 : end * 2].decode("utf-16-le") for start, end in places]
    assert found == ["Oak desk", "₹ 18,499", "Café chair", "₹6,250"]


def test_a_value_that_isnt_on_the_page_has_no_place(ollama):
    ollama.rows = [[["Oak desk", "₹17,000"], ["Café chair", ""]]]
    cells = [event["cells"] for event in run([PAGE]) if event["type"] == "row"]
    assert cells[0][1] == {"value": "₹17,000", "at": None}
    assert cells[1][1] == {"value": "", "at": None}


def test_every_piece_fills_the_same_columns(ollama):
    ollama.columns = ["Name", "Price", "price "]
    ollama.rows = [[["Oak desk", "₹18,499"]], [["Lamp", "₹990"]]]
    events = run([PAGE, "Lamp\n₹990"])
    assert events[0]["columns"] == ["Name", "Price"]
    assert values(events) == [["Oak desk", "₹18,499"], ["Lamp", "₹990"]]


def test_your_own_columns_skip_the_first_question(ollama):
    ollama.rows = [[["Oak desk"]]]
    events = run([PAGE], columns=["Product"])
    assert events[0]["columns"] == ["Product"]
    assert len(ollama.requests) == 1


def test_a_piece_that_fails_doesnt_stop_the_rest(ollama):
    ollama.rows = [RuntimeError("model runner stopped"), [["Lamp", "₹990"]]]
    events = run([PAGE, "Lamp\n₹990"])
    assert [event["type"] for event in events] == ["columns", "reading", "skipped", "reading", "row", "done"]


def test_a_model_stuck_on_one_row_is_stopped(ollama):
    ollama.rows, ollama.pause = [[["Oak desk", "₹18,499"]] * 500], 0.002
    assert values(run([PAGE])) == [["Oak desk", "₹18,499"]]
    assert ollama.cut_off.wait(3)


def test_empty_rows_are_left_out(ollama):
    ollama.rows = [[["", " "]]]
    assert values(run([PAGE])) == []


def test_says_when_the_model_is_missing(ollama):
    assert run([PAGE], model="mistral") == [
        {"type": "error", "message": "Ollama doesn't have mistral yet. Run: ollama pull mistral"}
    ]


@pytest.mark.parametrize("columns", [[], ["Name"]])
def test_says_when_ollama_isnt_running(monkeypatch, columns):
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:9")
    assert run([PAGE], columns=columns)[-1]["message"].startswith("Ollama isn't running")


def test_lists_only_models_that_write_text(ollama):
    ollama.models += [("gemma3:4b", ["gemma3"])]
    assert asyncio.run(installed_models()) == ["llama3.2", "gemma3:4b"]


def test_a_number_isnt_found_inside_a_longer_one():
    assert find_value("5", "15 days, 5 days") == [(9, 10)]


def test_repeated_values_are_matched_to_their_own_item():
    checker = Checker(PAGE)
    first, second = checker.check(["Oak desk", "5 days"]), checker.check(["Café chair", "5 days"])
    assert first[1]["at"][0] < second[0]["at"][0] < second[1]["at"][0]


def test_column_names_are_tidied():
    assert clean_columns([" Name ", "name", "", "In  stock"]) == ["Name", "In stock"]
