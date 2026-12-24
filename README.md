# Text to SQL

**Ask a database a question in plain English. Gemini writes the SQL, the app checks it is read-only, runs it on SQLite, and shows the table and a chart.**

![Demo](docs/images/demo.gif)

| Result with an automatic chart | A write request is refused |
| --- | --- |
| ![Chart](docs/images/chart.png) | ![Refused](docs/images/refused.png) |

## What it does

- **Works on any SQLite database.** It reads the tables and columns (plus a few example rows) and gives them to the model, so nothing is hard-coded. Use the sample school database, upload your own `.db` file, or upload a `.csv` and it becomes a table.
- **Read-only by design.** There are two safety layers. First, `check_safe()` allows only one `SELECT` (or `WITH`) query and blocks words like `DELETE`, `DROP` and `UPDATE`. Second, the database is opened in read-only mode, so even a query that slipped past the check could not change anything.
- **Fixes its own mistakes once.** If the SQL fails (for example a wrong column name), the error goes back to the model with the question, and it gets one more try.
- **Shows its work.** You always see the generated SQL, then the result table, a bar chart when the answer is "label + number", and a CSV download.
- **Handles a busy API.** If Gemini returns "busy" (503) or "rate limited" (429), it waits and retries instead of crashing.

## Example questions (sample database)

The sample `school.db` has 30 students, their marks in 4 subjects and 3 months of attendance.

| Question | What comes back |
| --- | --- |
| Who is the top scorer in each class? | One row per class: Zoya Das (8), Aditi Singh (9), Neha Das (10) |
| Average marks per subject, highest first | Science 78.1, English 72.7, Maths 71.8, Hindi 68.7, plus a chart |
| Which students had attendance below 80% in December? | A list of names |
| Delete all students from class 10 | Refused: "This app only reads data" |

## Run it

```bash
python -m venv venv
venv\Scripts\activate            # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
copy .env.example .env           # then put your Gemini API key in .env
python sql.py                    # creates school.db (the app also does this on first run)
streamlit run app.py
```

Get a free Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey).

## Tests

```bash
pytest
```

17 tests cover the safety check (safe queries pass, writes and multi-statement tricks are refused), the read-only connection, the retry logic and CSV import. They use a fake model, so no API key is needed.

## Files

| File | What it does |
| --- | --- |
| `app.py` | The Streamlit page: pick a database, ask, see SQL, table and chart |
| `core.py` | Schema reading, prompt, safety check, read-only runner, retry, CSV import |
| `sql.py` | Builds the sample `school.db` |
| `tests/test_core.py` | Tests for `core.py` |

## Limitations

- The model can still write a query that runs but answers a slightly different question, which is why the SQL is always shown.
- Very large databases make the schema long; it is not trimmed to the relevant tables yet.
- Only SQLite is supported.

## Future work

Ideas for where this project could go next, kept simple on purpose:

- **Show a short plain-English explanation of each query.** After the query runs, ask the model for a one-line explanation (e.g. "Groups students by class and picks the highest total").
- **Support PostgreSQL and MySQL.** Accept a database URL and use SQLAlchemy to read the schema and run read-only queries (use a read-only database user).
- **Build a small accuracy test set.** Write 30 questions with the expected answer for `school.db`, run them, and report the share that match.
- **Only send the relevant tables for big databases.** Pick the tables whose names or columns match words in the question before building the prompt.
