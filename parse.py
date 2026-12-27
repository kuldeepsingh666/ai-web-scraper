from langchain_ollama import ChatOllama
from langchain_core.prompts import ChatPromptTemplate

columns_template = (
    "Someone wants a table of information from a web page. They described it like this: {parse_description}\n\n"
    "List the table's column names, in the order they were described. "
    "Use one short name for each piece of information, such as Name or Price. "
    "Do not add columns that were not asked for."
)

rows_template = (
    "You are tasked with extracting specific information from the following text content:\n\n{dom_content}\n\n"
    "The information to extract is: {parse_description}\n\n"
    "Please follow these instructions carefully:\n"
    "1. **One Row Per Item:** Return one row for each item in the text that matches, with these columns: {columns}.\n"
    "2. **Direct Data Only:** Copy each value from the text. Do not guess, explain or add anything.\n"
    "3. **Missing Values:** If the text does not give a value, use an empty string.\n"
    "4. **Empty Response:** If nothing in the text matches, return no rows."
)

model = ChatOllama(model="llama3.2", temperature=0)


def ask(template, schema, **values):
    """Ask the model, and make it answer as JSON that fits the schema."""
    chain = ChatPromptTemplate.from_template(template) | model.with_structured_output(schema, method="json_schema")
    return chain.invoke(values)


def choose_columns(parse_description):
    """Turn the description into column names, so every chunk fills the same table."""
    schema = {
        "type": "object",
        "properties": {"columns": {"type": "array", "items": {"type": "string"}, "minItems": 1}},
        "required": ["columns"],
    }
    answer = ask(columns_template, schema, parse_description=parse_description)

    columns = {}
    for name in answer["columns"]:
        name = " ".join(name.split())
        if name:
            columns.setdefault(name.lower(), name)
    return list(columns.values()) or ["Value"]


def parse_with_ollama(dom_chunks, parse_description):
    """Return the column names, one dict per item found, and how many chunks failed."""
    columns = choose_columns(parse_description)
    schema = {
        "type": "object",
        "properties": {
            "rows": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {name: {"type": "string"} for name in columns},
                    "required": columns,
                },
            }
        },
        "required": ["rows"],
    }

    rows = []
    failed = 0

    for i, chunk in enumerate(dom_chunks, start=1):
        try:
            answer = ask(
                rows_template,
                schema,
                dom_content=chunk,
                parse_description=parse_description,
                columns=", ".join(columns),
            )
            for item in answer["rows"]:
                row = {name: str(item.get(name) or "").strip() for name in columns}
                if any(row.values()):
                    rows.append(row)
            print(f"Parsed batch: {i} of {len(dom_chunks)}")
        except Exception as e:
            print(f"Error processing chunk {i}: {e}")
            failed += 1

    return columns, rows, failed
