import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY, run_date TEXT UNIQUE NOT NULL,
  created_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS decisions (
  id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs(id),
  ticker TEXT NOT NULL, action TEXT NOT NULL, rationale TEXT,
  created_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS agent_messages (
  id INTEGER PRIMARY KEY, decision_id INTEGER NOT NULL REFERENCES decisions(id),
  seq INTEGER NOT NULL, speaker TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS orders (
  id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs(id),
  ticker TEXT NOT NULL, side TEXT NOT NULL, qty INTEGER NOT NULL,
  price REAL NOT NULL, mode TEXT NOT NULL, kis_odno TEXT, status TEXT NOT NULL,
  created_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS lessons (
  id INTEGER PRIMARY KEY, ticker TEXT NOT NULL, situation TEXT NOT NULL,
  lesson TEXT NOT NULL, pnl_pct REAL NOT NULL, embedding BLOB,
  created_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


class Store:
    def __init__(self, db_path: Path):
        self.db_path = db_path

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def init_db(self) -> None:
        with self._conn() as c:
            c.executescript(SCHEMA)

    def start_run(self, run_date: str) -> int:
        with self._conn() as c:
            c.execute("INSERT OR IGNORE INTO runs (run_date) VALUES (?)", (run_date,))
            row = c.execute("SELECT id FROM runs WHERE run_date = ?", (run_date,)).fetchone()
            return row["id"]

    def record_decision(self, run_id: int, ticker: str, action: str, rationale: str) -> int:
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO decisions (run_id, ticker, action, rationale) VALUES (?,?,?,?)",
                (run_id, ticker, action, rationale))
            return cur.lastrowid

    def record_agent_message(self, decision_id: int, seq: int, speaker: str, role: str, content: str) -> None:
        with self._conn() as c:
            c.execute(
                "INSERT INTO agent_messages (decision_id, seq, speaker, role, content) VALUES (?,?,?,?,?)",
                (decision_id, seq, speaker, role, content))

    def record_order(self, run_id, ticker, side, qty, price, mode, kis_odno, status) -> int:
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO orders (run_id, ticker, side, qty, price, mode, kis_odno, status) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (run_id, ticker, side, qty, price, mode, kis_odno, status))
            return cur.lastrowid

    def orders_on(self, run_date: str) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT o.* FROM orders o JOIN runs r ON o.run_id = r.id WHERE r.run_date = ?",
                (run_date,)).fetchall()
            return [dict(r) for r in rows]

    def get_kill_switch(self) -> bool:
        with self._conn() as c:
            row = c.execute("SELECT value FROM settings WHERE key = 'kill_switch'").fetchone()
            return row is not None and row["value"] == "1"

    def set_kill_switch(self, on: bool) -> None:
        with self._conn() as c:
            c.execute(
                "INSERT INTO settings (key, value) VALUES ('kill_switch', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                ("1" if on else "0",))

    def add_lesson(self, ticker, situation, lesson, pnl_pct, embedding) -> None:
        with self._conn() as c:
            c.execute(
                "INSERT INTO lessons (ticker, situation, lesson, pnl_pct, embedding) VALUES (?,?,?,?,?)",
                (ticker, situation, lesson, pnl_pct, embedding))

    def lessons_for(self, ticker: str, limit: int = 5) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT * FROM lessons WHERE ticker = ? ORDER BY id DESC LIMIT ?",
                (ticker, limit)).fetchall()
            return [dict(r) for r in rows]

    def decisions_recent(self, limit: int = 50) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT d.*, r.run_date FROM decisions d JOIN runs r ON d.run_id = r.id "
                "ORDER BY d.id DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]

    def messages_for(self, decision_id: int) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT * FROM agent_messages WHERE decision_id = ? ORDER BY seq", (decision_id,)).fetchall()
            return [dict(r) for r in rows]
