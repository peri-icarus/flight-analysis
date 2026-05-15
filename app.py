"""
Flight Analyzer — entry point.

Usage:
    python app.py
Then open http://localhost:8050 in your browser.
"""
import os
import threading
from pathlib import Path

import dash

from database import init_db
from layout import create_layout
import callbacks
import ulog_parser as parser
import database as db

os.makedirs("uploads", exist_ok=True)
os.makedirs("logs", exist_ok=True)
init_db()


def _auto_import_logs():
    """Sync the DB to exactly match what is in logs/ — import new, remove missing."""
    logs_dir = Path("logs")

    log_files = sorted(logs_dir.glob("*.ulg"))
    log_filenames = {p.name for p in log_files}

    for path in log_files:
        try:
            print(f"[import] checking {path.name} ...", flush=True)
            fid = parser.make_flight_id_from_path(str(path))
            if db.flight_exists(fid):
                print(f"[import] {path.name}: already in DB, skipping", flush=True)
                continue
            print(f"[import] {path.name}: parsing ...", flush=True)
            fid_parsed, duration_s, insights, topic_dfs = parser.parse_ulog(str(path))
            db.store_flight(fid_parsed, path.name, duration_s, insights, topic_dfs)
            print(f"[import] {path.name}: done ({duration_s:.0f}s flight)", flush=True)
        except Exception as e:
            print(f"[import] {path.name}: ERROR — {e}", flush=True)

    for flight in db.load_flights():
        if flight["filename"] not in log_filenames:
            print(f"[import] removing {flight['filename']} (no longer in logs/)", flush=True)
            db.delete_flight(flight["id"])


threading.Thread(target=_auto_import_logs, daemon=True).start()

app = dash.Dash(
    __name__,
    title="Flight Analyzer",
    suppress_callback_exceptions=True,
    update_title=None,
)
server = app.server          # expose Flask server for production deployment


# layout is a function so it re-reads the DB on every page load
app.layout = create_layout

callbacks.register(app)

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=8050)
