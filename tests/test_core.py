"""Tests for the safety check, the read-only runner and the retry logic. No API key needed."""
import sqlite3

import pytest

from core import ask, check_safe, clean_sql, csv_to_sqlite, get_schema, run_query
from sql import build


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "school.db"
    build(path)
    return str(path)


@pytest.mark.parametrize("sql", [
    "SELECT name FROM students;",
    "select avg(marks) from marks where subject = 'Maths';",
    "WITH t AS (SELECT * FROM marks) SELECT count(*) FROM t;",
    "SELECT name FROM students WHERE name = 'drop table';",  # a blocked word inside text is fine
])
def test_safe_queries_pass(sql):
    assert check_safe(sql) == ""


@pytest.mark.parametrize("sql", [
    "DELETE FROM students;",
    "DROP TABLE students;",
    "SELECT * FROM students; DROP TABLE marks;",
    "UPDATE marks SET marks = 100;",
    "PRAGMA table_info(students);",
    "NOT_ALLOWED",
    "",
])
def test_unsafe_queries_refused(sql):
    assert check_safe(sql) != ""


def test_clean_sql_strips_markdown():
    assert clean_sql("```sql\nSELECT 1\n```") == "SELECT 1;"


def test_connection_is_read_only(db):
    with pytest.raises(Exception):
        run_query(db, "DELETE FROM students")
    assert len(run_query(db, "SELECT * FROM students")) == 30


def test_schema_lists_all_tables(db):
    schema = get_schema(db)
    for table in ("students", "marks", "attendance"):
        assert f"CREATE TABLE {table}" in schema


def test_model_gets_one_chance_to_fix(db):
    replies = iter(["SELECT nam FROM students;", "SELECT name FROM students LIMIT 2;"])
    ans = ask("two names", db, lambda prompt: next(replies))
    assert ans.fixed and ans.error == "" and len(ans.rows) == 2


def test_write_request_is_refused_without_running(db):
    ans = ask("delete everyone", db, lambda prompt: "DELETE FROM students;")
    assert ans.error and ans.rows.empty
    assert len(run_query(db, "SELECT * FROM students")) == 30


def test_csv_becomes_a_table(tmp_path):
    csv = tmp_path / "Sales Data.csv"
    csv.write_text("Region,Total Sales\nNorth,10\nSouth,20\n")
    table = csv_to_sqlite(str(csv), str(tmp_path / "s.db"), csv.name)
    assert table == "sales_data"
    with sqlite3.connect(tmp_path / "s.db") as conn:
        assert conn.execute("SELECT sum(total_sales) FROM sales_data").fetchone()[0] == 30
