"""Streamlit app: ask a question in plain English, see the SQL, the result table and a chart."""
import os
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from core import ask, csv_to_sqlite, gemini_generator, get_schema

load_dotenv()
HERE = Path(__file__).parent
SAMPLE_DB = HERE / "school.db"
EXAMPLES = ["Who is the top scorer in each class?",
            "Average marks per subject, highest first",
            "Which students had attendance below 80% in December?",
            "Delete all students from class 10"]

st.set_page_config(page_title="Text to SQL", page_icon="🗄️", layout="wide")
st.title("Ask your database in plain English")
st.caption("Gemini writes the SQL, the app checks it is read-only, runs it on SQLite and shows the result.")

if not SAMPLE_DB.exists():
    from sql import build
    build(SAMPLE_DB)

# --- choose a database -------------------------------------------------------
with st.sidebar:
    st.header("Database")
    source = st.radio("Use", ["Sample school database", "Upload a .db file", "Upload a .csv file"])
    db_path = str(SAMPLE_DB)
    if source != "Sample school database":
        kind = "db" if "db" in source else "csv"
        up = st.file_uploader(f"Choose a .{kind} file", type=[kind])
        if up:
            tmp = Path(tempfile.gettempdir()) / f"t2s_{up.name}.db"
            if kind == "db":
                tmp.write_bytes(up.getvalue())
            else:
                st.success(f"Loaded as table `{csv_to_sqlite(up, str(tmp), up.name)}`")
            db_path = str(tmp)
    schema = get_schema(db_path)
    with st.expander("Tables and columns", expanded=False):
        st.code(schema, language="sql")

api_key = os.getenv("GOOGLE_API_KEY")
if not api_key:
    st.error("Add GOOGLE_API_KEY to a .env file (see .env.example) to ask questions.")
    st.stop()
generate = gemini_generator(api_key, os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"))

# --- ask -----------------------------------------------------------------------
cols = st.columns(len(EXAMPLES))
for col, ex in zip(cols, EXAMPLES):
    if col.button(ex, use_container_width=True):
        st.session_state.q = ex
question = st.text_input("Your question", key="q", placeholder="e.g. Which city has the most students?")

if question:
    with st.spinner("Writing SQL..."):
        try:
            ans = ask(question, db_path, generate, schema)
        except Exception as e:
            st.error(f"Gemini could not answer right now, please try again in a minute. ({type(e).__name__})")
            st.stop()
    st.session_state.setdefault("history", []).insert(0, ans)

    st.subheader("Generated SQL")
    st.code(ans.sql or "(none)", language="sql")
    if ans.error:
        st.error(ans.error)
    else:
        if ans.fixed:
            st.info("The first query failed, so the model corrected it once.")
        st.subheader(f"Result ({len(ans.rows)} rows)")
        st.dataframe(ans.rows, use_container_width=True, hide_index=True)
        # A chart when the result is "label + number", e.g. subject and average marks
        df = ans.rows
        if len(df) > 1 and df.shape[1] == 2 and pd.api.types.is_numeric_dtype(df.iloc[:, 1]):
            st.bar_chart(df.set_index(df.columns[0]))
        st.download_button("Download CSV", df.to_csv(index=False), "result.csv", "text/csv")

if st.session_state.get("history"):
    with st.expander("Earlier questions"):
        for a in st.session_state.history[1:10]:
            st.markdown(f"**{a.question}**")
            st.code(a.sql, language="sql")
