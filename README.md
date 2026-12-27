# ai-web-scraper

Give it a web page and describe what you want in plain words. A Llama 3.2 model running on your own computer reads the page and pulls it out.

For example, open a product page and ask for "the name, price and delivery time".

## Run it

You need Python, Google Chrome and [Ollama](https://ollama.com).

```bash
git clone https://github.com/kuldeepsingh666/ai-web-scraper
cd ai-web-scraper
pip install -r requirements.txt
ollama pull llama3.2
streamlit run main.py
```

Enter the address of a page and choose **Scrape Website**. Then describe what you want and choose **Parse Content**.

## How it works

1. **Load the page.** Selenium opens it in Chrome without a window, so the page's JavaScript runs first.
2. **Clean it.** Beautiful Soup removes scripts, styles and tags, and keeps the text.
3. **Split it.** Long pages are cut into pieces of 6,000 characters, so each one fits the model.
4. **Ask the model.** LangChain sends each piece to Llama 3.2 with your description, and joins the answers.

| File | What it does |
| :--- | :--- |
| `main.py` | The Streamlit page |
| `scrape.py` | Loads, cleans and splits the web page |
| `parse.py` | The prompt, and the calls to the model |
| `config.py` | Chrome's settings |

## Limits

- The answer is plain text. The CSV download isn't finished, so the page shows a format message under each answer.
- A fact that falls across two pieces can be missed.
- It's a small model, so check important answers against the page. To try another one, change its name in `parse.py`.
- It doesn't log in to websites. Check a site's terms before you scrape it.
