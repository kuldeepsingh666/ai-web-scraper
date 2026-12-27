# ai-web-scraper

Turn a web page into a table. **[Try the demo](https://kuldeepsingh666.github.io/ai-web-scraper/)** in your browser, with nothing to install.

Open a page, describe what you want in plain words, and a model on your own computer picks it out. You can download the table as a CSV file.

Each value is looked up on the page, so you can see where it came from. It looks like a spreadsheet, and each column has a color. Its values are marked in that color in the page's text, and choosing a row takes you to them. A red corner marks a value that isn't there word for word, because the model may have got it wrong.

## Run it

You need Python 3.10 or later, Google Chrome and [Ollama](https://ollama.com) 0.5 or later.

```bash
git clone https://github.com/kuldeepsingh666/ai-web-scraper
cd ai-web-scraper
pip install -r requirements.txt
ollama pull llama3.2
python main.py
```

Then open http://localhost:8000. If you have other Ollama models, you can choose one next to **Make table**.

## How it works

1. **Load the page.** Selenium opens it in Chrome without a window, waits until the text stops changing, and takes the text that a visitor would see.
2. **Split it.** Long pages are cut into parts of up to 6,000 characters, at a gap or a line end, so no value is cut in half.
3. **Choose the columns.** The model turns your description into column names. You can also type your own.
4. **Fill the table.** LangChain sends each part to the model, which must answer in those columns. Rows appear while the model is still writing.
5. **Check each value.** Every value is searched for in the part it came from, ignoring spaces and capitals. If the model gets stuck repeating a row, the repeats are dropped.

| File | What it does |
| :--- | :--- |
| `main.py` | The FastAPI app |
| `scrape.py` | Loads and splits the web page |
| `parse.py` | The prompts, the calls to the model, and the check of each value |
| `static/` | The page you see, in plain HTML, CSS and JavaScript |
| `tests/` | Tests with a stand-in for the model, so they need neither Ollama nor the internet |
| `demo/` | The demo website: two made-up pages with prepared answers, since GitHub Pages can't run Chrome or a model |

To run the tests:

```bash
pip install -r requirements-dev.txt
pytest
```

Every change on `main` is tested on GitHub, and the demo website is then built with `python demo/build.py` and published.

## Limits

- A marked value is on the page, but the model can still put it in the wrong row or column. Check important answers.
- An item that falls across two parts of a long page can be missed.
- It reads text only, so not links, images or sections that are closed when the page opens.
- It doesn't log in to websites, and some sites block automated browsers. Check a site's terms before you scrape it.
- It's made to run on your own computer, not as a public website.
