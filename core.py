"""Turn a plain-English question into a safe, read-only SQL query and run it on a SQLite database."""
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

# Words that change data or the database itself. A read-only question never needs them.
BLOCKED = ("insert", "update", "delete", "drop", "alter", "create", "replace", "attach",
           "detach", "pragma", "vacuum", "reindex", "truncate", "grant")

PROMPT = """You are an expert SQLite query writer.
Write ONE SQLite SELECT query that answers the question, using only the tables and columns below.
Return only the SQL, with no explanation and no markdown.
For questions about "each" or "per" something, return one row per group (window functions are fine).
Include the columns that make the answer readable, such as names next to numbers.
If the question asks to change, add or delete data, return exactly: NOT_ALLOWED

Database schema (with a few example rows):
{schema}
{previous}
Question: {question}
SQL:"""


@dataclass
class Answer:
    question: str
    sql: str = ""
    rows: pd.DataFrame = field(default_factory=pd.DataFrame)
    error: str = ""
    fixed: bool = False  # True when the first query failed and the model corrected it


def get_schema(db_path: str, sample_rows: int = 3) -> str:
    """Describe every table: its CREATE statement plus a few rows, so the model sees real values."""
    with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as conn:
        tables = conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
        parts = []
        for name, create in tables:
            rows = conn.execute(f'SELECT * FROM "{name}" LIMIT {sample_rows}').fetchall()
            parts.append(create.strip() + ";\n-- e.g. " + "; ".join(map(str, rows)))
    return "\n\n".join(parts)


def clean_sql(text: str) -> str:
    """Remove markdown fences and extra text around the query."""
    text = re.sub(r"```(?:sql)?", "", text, flags=re.I).strip()
    return text.rstrip(";").strip() + ";" if text else ""


def check_safe(sql: str) -> str:
    """Return an empty string if the query is a single read-only SELECT, otherwise the reason it is refused."""
    if not sql or sql.strip().upper().startswith("NOT_ALLOWED"):
        return "This app only reads data; it will not change or delete anything."
    body = re.sub(r"--.*?$|/\*.*?\*/", " ", sql, flags=re.S | re.M)  # drop comments
    body = re.sub(r"'(?:[^']|'')*'", "''", body)                      # ignore words inside text values
    statements = [s for s in body.split(";") if s.strip()]
    if len(statements) != 1:
        return "Only one query at a time is allowed."
    first = statements[0].strip().lower()
    if not (first.startswith("select") or first.startswith("with")):
        return "Only SELECT queries are allowed."
    for word in BLOCKED:
        if re.search(rf"\b{word}\b", first):
            return f"The query contains '{word.upper()}', which is not allowed."
    return ""


def run_query(db_path: str, sql: str, limit: int = 500) -> pd.DataFrame:
    """Run the query on a read-only connection, so even a missed check cannot change the database."""
    with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as conn:
        return pd.read_sql_query(sql, conn).head(limit)


def ask(question: str, db_path: str, generate, schema: str | None = None) -> Answer:
    """Generate SQL with the model, check it, run it, and give the model one chance to fix an error."""
    schema = schema or get_schema(db_path)
    ans = Answer(question=question)
    previous = ""
    for attempt in range(2):
        ans.sql = clean_sql(generate(PROMPT.format(schema=schema, previous=previous, question=question)))
        reason = check_safe(ans.sql)
        if reason:
            ans.error = reason
            return ans
        try:
            ans.rows = run_query(db_path, ans.sql)
            ans.error, ans.fixed = "", attempt == 1
            return ans
        except Exception as e:  # SQL error: show it to the model and try once more
            ans.error = str(e)
            previous = f"\nYour previous query was:\n{ans.sql}\nIt failed with: {e}\nWrite a corrected query.\n"
    return ans


def csv_to_sqlite(csv_file, db_path: str, table: str) -> str:
    """Load a CSV into a new SQLite database so it can be queried like any other table."""
    table = re.sub(r"\W+", "_", Path(table).stem).strip("_").lower() or "data"
    df = pd.read_csv(csv_file)
    df.columns = [re.sub(r"\W+", "_", str(c)).strip("_").lower() for c in df.columns]
    with sqlite3.connect(db_path) as conn:
        df.to_sql(table, conn, if_exists="replace", index=False)
    return table


def gemini_generator(api_key: str, model: str):
    """Return a function that sends a prompt to Gemini and returns the text reply."""
    from google import genai
    import time
    client = genai.Client(api_key=api_key)

    def generate(prompt: str) -> str:
        for wait in (2, 5, 10, 0):  # retry when the model is busy (503) or rate limited (429)
            try:
                return client.models.generate_content(model=model, contents=prompt).text or ""
            except Exception as e:
                if wait == 0 or not any(code in str(e) for code in ("503", "429", "UNAVAILABLE")):
                    raise
                time.sleep(wait)
    return generate
