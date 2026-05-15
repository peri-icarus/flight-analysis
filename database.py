"""
SQLite database layer — stores parsed flight data and metadata.
Each flight gets a set of topic tables: f{id}_altitude, f{id}_attitude, etc.
"""
import sqlite3
import json
import pandas as pd
from pathlib import Path

DB_PATH = Path("flights.db")


def _conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    with _conn() as c:
        c.execute("""
            CREATE TABLE IF NOT EXISTS flights (
                id          TEXT PRIMARY KEY,
                filename    TEXT NOT NULL,
                upload_time TEXT NOT NULL,
                duration_s  REAL,
                insights    TEXT
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS chart_presets (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                name       TEXT NOT NULL UNIQUE,
                owner      TEXT,
                signal_ids TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        c.commit()


def store_flight(fid: str, filename: str, duration_s: float,
                 insights: dict, topic_dfs: dict):
    with _conn() as c:
        c.execute(
            "INSERT OR REPLACE INTO flights "
            "(id, filename, upload_time, duration_s, insights) "
            "VALUES (?, ?, datetime('now'), ?, ?)",
            (fid, filename, duration_s, json.dumps(insights))
        )
        for topic, df in topic_dfs.items():
            table = f"f{fid}_{topic}"
            df.to_sql(table, c, if_exists="replace", index=False)
        c.commit()


def load_flights() -> list[dict]:
    with _conn() as c:
        try:
            df = pd.read_sql(
                "SELECT id, filename, upload_time, duration_s, insights "
                "FROM flights ORDER BY upload_time DESC",
                c
            )
            result = []
            for _, row in df.iterrows():
                rec = row.to_dict()
                rec["insights"] = json.loads(rec["insights"]) if rec["insights"] else {}
                result.append(rec)
            return result
        except Exception:
            return []


MAX_PLOT_POINTS = 5000


def get_topic(fid: str, topic: str) -> pd.DataFrame | None:
    table = f"f{fid}_{topic}"
    with _conn() as c:
        try:
            count = c.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            stride = max(1, count // MAX_PLOT_POINTS)
            query = (
                f'SELECT * FROM "{table}"'
                if stride == 1
                else f'SELECT * FROM "{table}" WHERE rowid % {stride} = 0'
            )
            return pd.read_sql(query, c)
        except Exception:
            return None


def get_topic_full(fid: str, topic: str) -> pd.DataFrame | None:
    """Return all rows for a topic with no downsampling — for CSV export."""
    table = f"f{fid}_{topic}"
    with _conn() as c:
        try:
            return pd.read_sql(f'SELECT * FROM "{table}"', c)
        except Exception:
            return None


def delete_flight(fid: str):
    with _conn() as c:
        tables = c.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE ?",
            (f"f{fid}_%",)
        ).fetchall()
        for (t,) in tables:
            c.execute(f'DROP TABLE IF EXISTS "{t}"')
        c.execute("DELETE FROM flights WHERE id = ?", (fid,))
        c.commit()


def flight_exists(fid: str) -> bool:
    with _conn() as c:
        return c.execute(
            "SELECT 1 FROM flights WHERE id = ?", (fid,)
        ).fetchone() is not None


# ── Chart presets ─────────────────────────────────────────────────────────────

def save_preset(name: str, signal_ids: list[str], owner: str | None = None) -> int:
    """Insert or replace a named preset; returns the row id."""
    with _conn() as c:
        c.execute(
            "INSERT OR REPLACE INTO chart_presets (name, owner, signal_ids) VALUES (?, ?, ?)",
            (name, owner, json.dumps(signal_ids)),
        )
        c.commit()
        return c.execute("SELECT last_insert_rowid()").fetchone()[0]


def load_preset(preset_id: int) -> dict | None:
    """Return a single preset by id, with signal_ids decoded to a list."""
    with _conn() as c:
        row = c.execute(
            "SELECT id, name, owner, signal_ids, created_at FROM chart_presets WHERE id = ?",
            (preset_id,),
        ).fetchone()
        if row is None:
            return None
        return {
            "id":         row[0],
            "name":       row[1],
            "owner":      row[2],
            "signal_ids": json.loads(row[3]),
            "created_at": row[4],
        }


def list_presets() -> list[dict]:
    """Return all presets ordered by name (signal_ids excluded for list views)."""
    with _conn() as c:
        try:
            rows = c.execute(
                "SELECT id, name, owner, created_at FROM chart_presets ORDER BY name"
            ).fetchall()
            return [
                {"id": r[0], "name": r[1], "owner": r[2], "created_at": r[3]}
                for r in rows
            ]
        except Exception:
            return []


def delete_preset(preset_id: int) -> None:
    """Delete a preset by id."""
    with _conn() as c:
        c.execute("DELETE FROM chart_presets WHERE id = ?", (preset_id,))
        c.commit()
