"""Create the sample database school.db: 30 students, their marks in 4 subjects, and their attendance."""
import random
import sqlite3
from pathlib import Path

DB = Path(__file__).with_name("school.db")

FIRST = ["Aarav", "Priya", "Amit", "Sneha", "Ravi", "Ananya", "Kabir", "Isha", "Rohan", "Meera",
         "Arjun", "Diya", "Vivaan", "Saanvi", "Karan", "Pooja", "Aditya", "Neha", "Yash", "Riya",
         "Dev", "Tanvi", "Nikhil", "Kavya", "Siddharth", "Aditi", "Rahul", "Simran", "Manav", "Zoya"]
LAST = ["Sharma", "Patel", "Verma", "Mehta", "Iyer", "Gupta", "Khan", "Reddy", "Singh", "Das"]
SUBJECTS = ["Maths", "Science", "English", "Hindi"]


def build(path: Path = DB) -> None:
    rng = random.Random(7)  # fixed seed: the same data every time
    path = Path(path)
    path.unlink(missing_ok=True)
    with sqlite3.connect(path) as conn:
        conn.executescript("""
        CREATE TABLE students (id INTEGER PRIMARY KEY, name TEXT, class INTEGER, section TEXT, city TEXT);
        CREATE TABLE marks (student_id INTEGER REFERENCES students(id), subject TEXT, marks INTEGER);
        CREATE TABLE attendance (student_id INTEGER REFERENCES students(id), month TEXT, days_present INTEGER, school_days INTEGER);
        """)
        for i, first in enumerate(FIRST, start=1):
            conn.execute("INSERT INTO students VALUES (?,?,?,?,?)",
                         (i, f"{first} {rng.choice(LAST)}", rng.choice([8, 9, 10]), rng.choice("ABC"),
                          rng.choice(["Ahmedabad", "Pune", "Jaipur", "Bhubaneswar"])))
            for s in SUBJECTS:
                conn.execute("INSERT INTO marks VALUES (?,?,?)", (i, s, rng.randint(45, 99)))
            for month, days in [("Oct", 22), ("Nov", 20), ("Dec", 18)]:
                conn.execute("INSERT INTO attendance VALUES (?,?,?,?)", (i, month, rng.randint(days - 6, days), days))
    print(f"Created {path.name}: 30 students, {30 * len(SUBJECTS)} marks rows, 90 attendance rows")


if __name__ == "__main__":
    build()
