# ai-web-scraper

Give it a web page and describe what you want in plain words. A Llama 3.2 model running on your own computer reads the page and puts it in a table, which you can download as a CSV file.

For example, open a product page and ask for "the name, price and delivery time".

## Run it

You need Python, Google Chrome and [Ollama](https://ollama.com) 0.5 or later.

```bash
git clone https://github.com/kuldeepsingh666/ai-web-scraper
cd ai-web-scraper
pip install -r requirements.txt
ollama pull llama3.2
streamlit run main.py
```

Enter the address of a page and choose **Scrape Website**. Then describe what you want and choose **Parse Content**. **Download as CSV** saves the table.

## How it works

1. **Load the page.** Selenium opens it in Chrome without a window, so the page's JavaScript runs first.
2. **Clean it.** Beautiful Soup removes scripts, styles and tags, and keeps the text.
3. **Split it.** Long pages are cut into pieces of 6,000 characters, so each one fits the model.
4. **Choose the columns.** Llama 3.2 turns your description into column names.
5. **Fill the table.** LangChain sends each piece to the model, which must answer in those columns. The rows from every piece go into one table.

| File | What it does |
| :--- | :--- |
| `main.py` | The Streamlit page |
| `scrape.py` | Loads, cleans and splits the web page |
| `parse.py` | The prompts, and the calls to the model |
| `config.py` | Chrome's settings |

## Limits

- A fact that falls across two pieces can be missed.
- It's a small model, so check important answers against the page. To try another one, change its name in `parse.py`.
- It doesn't log in to websites. Check a site's terms before you scrape it.
