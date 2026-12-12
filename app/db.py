import sqlite3
from contextlib import closing, contextmanager

from app.config import database_path

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS groups (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS members (
        group_id INTEGER NOT NULL,
        name TEXT NOT NULL,
        position INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS expenses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        group_id INTEGER NOT NULL,
        payer TEXT NOT NULL,
        amount TEXT NOT NULL,
        description TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS expense_shares (
        expense_id INTEGER NOT NULL,
        name TEXT NOT NULL,
        position INTEGER NOT NULL
    )""",
)


@contextmanager
def connection():
    """Open the database, commit on success, roll back on error, always close."""
    with closing(sqlite3.connect(database_path())) as conn:
        conn.row_factory = sqlite3.Row
        for statement in SCHEMA:
            conn.execute(statement)
        with conn:
            yield conn


def _insert_names(conn, table, key_column, key, names):
    rows = [(key, name, position) for position, name in enumerate(names)]
    conn.executemany(f"INSERT INTO {table} ({key_column}, name, position) VALUES (?, ?, ?)", rows)


def insert_group(name, participants):
    with connection() as conn:
        group_id = conn.execute("INSERT INTO groups (name) VALUES (?)", (name,)).lastrowid
        _insert_names(conn, "members", "group_id", group_id, participants)
    return group_id


def _names(conn, table, key_column, key):
    rows = conn.execute(
        f"SELECT name FROM {table} WHERE {key_column} = ? ORDER BY position", (key,)
    ).fetchall()
    return [row["name"] for row in rows]


def get_group(group_id):
    with connection() as conn:
        row = conn.execute("SELECT id, name FROM groups WHERE id = ?", (group_id,)).fetchone()
        if row is None:
            return None
        participants = _names(conn, "members", "group_id", group_id)
    return {"id": row["id"], "name": row["name"], "participants": participants}


def insert_expense(group_id, payer, amount, description, participants):
    with connection() as conn:
        expense_id = conn.execute(
            "INSERT INTO expenses (group_id, payer, amount, description) VALUES (?, ?, ?, ?)",
            (group_id, payer, amount, description),
        ).lastrowid
        _insert_names(conn, "expense_shares", "expense_id", expense_id, participants)
    return expense_id


def list_expenses(group_id):
    with connection() as conn:
        rows = conn.execute(
            "SELECT id, payer, amount, description FROM expenses WHERE group_id = ? ORDER BY id",
            (group_id,),
        ).fetchall()
        return [
            {
                "id": row["id"],
                "payer": row["payer"],
                "amount": row["amount"],
                "description": row["description"],
                "participants": _names(conn, "expense_shares", "expense_id", row["id"]),
            }
            for row in rows
        ]
