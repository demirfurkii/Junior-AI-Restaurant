"""Who answered how much. Only numbers are kept here: no question, no answer, no file name."""
from __future__ import annotations

import contextlib
import sqlite3
import time

from . import paths

_TABLE = """CREATE TABLE IF NOT EXISTS request(time REAL, model TEXT, purpose TEXT, tokens_in INTEGER, tokens_out INTEGER,
    cost REAL, seconds REAL, result TEXT)"""


@contextlib.contextmanager
def _open():
    paths.LEDGER.parent.mkdir(parents=True, exist_ok=True)
    database = sqlite3.connect(paths.LEDGER, timeout=10)
    try:
        database.execute(_TABLE)
        with database:
            yield database
    finally:
        database.close()  # Windows locks an open database file.


def record(model: str, purpose: str, answer, seconds: float, result: str = "") -> None:
    """The statistics must never stop the work."""
    with contextlib.suppress(sqlite3.Error, OSError), _open() as database:
        database.execute("INSERT INTO request VALUES(?,?,?,?,?,?,?,?)", (
            time.time(), model, purpose, answer.tokens_in, answer.tokens_out, answer.cost, seconds, result))


def summary(days: int = 30) -> dict[str, dict]:
    """model -> {"requests", "tokens_in", "tokens_out", "cost"} for the last days."""
    with contextlib.suppress(sqlite3.Error, OSError), _open() as database:
        rows = database.execute("SELECT model, COUNT(*), SUM(tokens_in), SUM(tokens_out), SUM(cost) FROM request WHERE time > ? "
                                "GROUP BY model", (time.time() - days * 86400,)).fetchall()
        return {model: {"requests": count, "tokens_in": into or 0, "tokens_out": out or 0, "cost": cost or 0}
                for model, count, into, out, cost in rows}
    return {}
