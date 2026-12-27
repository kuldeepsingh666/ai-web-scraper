"""Ask a local model for a table, and check each value against the page."""

import re
from collections import Counter
from contextlib import aclosing

import httpx
from langchain_core.prompts import ChatPromptTemplate
from langchain_ollama import ChatOllama
from ollama import AsyncClient, ResponseError

DEFAULT_MODEL = "llama3.2"
MAX_COLUMNS = 20

columns_prompt = ChatPromptTemplate.from_template(
    "Someone wants a table of information from a web page. They described it like this: {description}\n\n"
    "List the table's column names, in the order they were described. "
    "Use one short name for each piece of information, such as Name or Price. "
    "Do not add columns that were not asked for."
)

rows_prompt = ChatPromptTemplate.from_template(
    "You are tasked with extracting specific information from the following text content:\n\n{text}\n\n"
    "The information to extract is: {description}\n\n"
    "Please follow these instructions carefully:\n"
    "1. **One Row Per Item:** Return one row for each item in the text that matches, with these columns: {columns}.\n"
    "2. **Direct Data Only:** Copy each value from the text. Do not guess, explain or add anything.\n"
    "3. **Missing Values:** If the text does not give a value, use an empty string.\n"
    "4. **Empty Response:** If nothing in the text matches, return no rows."
)


class ModelError(Exception):
    """The model can't be used. The message is written for the person using the app."""


def explain(error, model):
    """Turn an error from Ollama into a ModelError, or None if only this piece failed."""
    if isinstance(error, (ConnectionError, httpx.ConnectError)):
        return ModelError("Ollama isn't running. Start it, then try again.")
    if isinstance(error, ResponseError) and error.status_code == 404:
        return ModelError(f"Ollama doesn't have {model} yet. Run: ollama pull {model}")
    return None


async def installed_models():
    """The names of the models that Ollama has, without the ones that can't write text."""
    try:
        answer = await AsyncClient(timeout=5).list()
    except (ConnectionError, httpx.HTTPError, ResponseError) as error:
        raise ModelError("Ollama isn't running. Start it, then try again.") from error
    names = []
    for item in answer.models:
        families = " ".join((item.details and item.details.families) or [])
        if "embed" not in item.model and "bert" not in families:
            names.append(item.model.removesuffix(":latest"))
    return sorted(names, key=lambda name: (name != DEFAULT_MODEL, name))


def clean_columns(names):
    """Tidy the column names and drop repeats, such as "Price" and "price "."""
    columns = {}
    for name in names:
        name = " ".join(str(name).split())[:60]
        if name:
            columns.setdefault(name.casefold(), name)
    return list(columns.values())[:MAX_COLUMNS]


def connect(model, schema):
    """A model that must answer as JSON fitting the schema."""
    chat = ChatOllama(model=model, temperature=0, num_ctx=8192)
    return chat.with_structured_output(schema, method="json_schema")


async def choose_columns(description, model):
    schema = {
        "type": "object",
        "properties": {"columns": {"type": "array", "items": {"type": "string"}, "minItems": 1}},
        "required": ["columns"],
    }
    answer = await (columns_prompt | connect(model, schema)).ainvoke({"description": description})
    return clean_columns((answer or {}).get("columns") or []) or ["Value"]


async def read_rows(text, description, columns, model):
    """Yield each row as soon as the model has finished writing it."""
    row = {
        "type": "object",
        "properties": {name: {"type": "string"} for name in columns},
        "required": columns,
    }
    schema = {
        "type": "object",
        "properties": {"rows": {"type": "array", "items": row}},
        "required": ["rows"],
    }
    question = {"text": text, "description": description, "columns": ", ".join(columns)}
    rows, sent = [], 0
    async with aclosing((rows_prompt | connect(model, schema)).astream(question)) as answer:
        async for partial in answer:
            rows = (partial or {}).get("rows") or []
            for item in rows[sent:-1]:  # the last one may still be growing
                yield [str(item.get(name) or "").strip() for name in columns]
            sent = max(sent, len(rows) - 1)
    for item in rows[sent:]:
        yield [str(item.get(name) or "").strip() for name in columns]


def find_value(value, text):
    """Every place where the value stands in the text, ignoring spaces and capitals."""
    letters = "".join(value.split())
    if not letters:
        return []
    start = r"(?<!\w)" if re.match(r"\w", letters[0]) else ""
    end = r"(?!\w)" if re.match(r"\w", letters[-1]) else ""
    pattern = start + r"\s*".join(map(re.escape, letters)) + end
    return [match.span() for match in re.finditer(pattern, text, re.IGNORECASE)]


class Checker:
    """Finds where each row stands in one piece of the page."""

    def __init__(self, text):
        self.text = text
        self.end = 0  # where the row before this one ended
        self.seen = Counter()

    def check(self, values):
        """Return the row's cells with their places, or None if the model is repeating itself."""
        places = [find_value(value, self.text) for value in values]
        found = [(len(spots), -len(value), spots) for value, spots in zip(values, places) if spots]

        # A row can't be on the page more often than its rarest value.
        self.seen[tuple(values)] += 1
        if self.seen[tuple(values)] > (min(found)[0] if found else 1):
            return None

        # Look after the previous row first. Start from the rarest value, and take the others near it.
        anchor = self.after_last_row(min(found)[2])[0][0] if found else 0
        spots = [
            min(self.after_last_row(spots), key=lambda spot: abs(spot[0] - anchor), default=None)
            for spots in places
        ]
        self.end = max((spot[1] for spot in spots if spot), default=self.end)
        return [
            {"value": value, "at": spot and [self.browser_index(i) for i in spot]}
            for value, spot in zip(values, spots)
        ]

    def after_last_row(self, spots):
        return [spot for spot in spots if spot[0] >= self.end] or spots

    def browser_index(self, index):
        """Browsers count some characters, such as emoji, as two."""
        return len(self.text[:index].encode("utf-16-le")) // 2


async def make_table(pieces, description, columns=(), model=DEFAULT_MODEL):
    """Yield what happens as the model reads: columns, reading, row, skipped, and done or error."""
    try:
        columns = clean_columns(columns) or await choose_columns(description, model)
    except Exception as error:
        problem = explain(error, model) or f"The model couldn't choose the columns. {error}"
        yield {"type": "error", "message": str(problem)}
        return
    yield {"type": "columns", "columns": columns}

    for number, text in enumerate(pieces):
        yield {"type": "reading", "piece": number}
        checker, repeats = Checker(text), 0
        try:
            async with aclosing(read_rows(text, description, columns, model)) as rows:
                async for values in rows:
                    if not any(values):
                        continue
                    cells = checker.check(values)
                    if cells:
                        yield {"type": "row", "piece": number, "cells": cells}
                        continue
                    repeats += 1
                    if repeats == 5:  # small models can get stuck writing the same row
                        break
        except Exception as error:
            problem = explain(error, model)
            if problem:
                yield {"type": "error", "message": str(problem)}
                return
            yield {"type": "skipped", "piece": number, "reason": str(error)}
    yield {"type": "done"}
