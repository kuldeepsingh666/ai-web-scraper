import pandas as pd
import streamlit as st
from scrape import Scraper
from parse import parse_with_ollama


st.title("AI Web Scraper v1 🤖🔗")
url = st.text_input("Enter Website URL")

sc = Scraper()

if st.button("Scrape Website"):
    if url:
        st.write("Scraping the website...")

        dom_content = sc.scrape_website(url)
        body_content = sc.extract_body_content(dom_content)
        cleaned_content = sc.clean_body_content(body_content)

        st.session_state.dom_content = cleaned_content
        st.session_state.pop("result", None)  # it belongs to the previous page



if "dom_content" in st.session_state:
    parse_description = st.text_area("Describe what you want to parse")

    if st.button("Parse Content"):
        if parse_description:
            st.write("Parsing the content...")

            dom_chunks = sc.split_dom_content(st.session_state.dom_content)
            st.session_state.pop("result", None)
            try:
                st.session_state.result = parse_with_ollama(dom_chunks, parse_description)
            except Exception as e:
                st.error(f"The model couldn't answer. Check that Ollama is running and has llama3.2. Details: {e}")


# The result is kept in the session, so it stays on the page when something else is clicked.
if "result" in st.session_state:
    columns, rows, failed = st.session_state.result

    if failed:
        st.warning(f"{failed} part(s) of the page couldn't be read, so some information may be missing.")

    if rows:
        df = pd.DataFrame(rows, columns=columns)
        st.dataframe(df, hide_index=True)

        # utf-8-sig lets Excel show symbols such as ₹ and é correctly
        csv = df.to_csv(index=False).encode("utf-8-sig")
        st.download_button("Download as CSV", csv, "parsed_result.csv", "text/csv", on_click="ignore")
    elif not failed:
        st.info("Nothing on the page matched your description.")
