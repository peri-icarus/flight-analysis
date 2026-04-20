"""
Flight Analyzer — entry point.

Usage:
    python app.py
Then open http://localhost:8050 in your browser.
"""
import os
import traceback
from pathlib import Path

import dash
from flask import request, jsonify

from database import init_db
from layout import create_layout
import callbacks
import ulog_parser as parser
import database as db

os.makedirs("uploads", exist_ok=True)
init_db()

app = dash.Dash(
    __name__,
    title="Flight Analyzer",
    suppress_callback_exceptions=True,
    update_title=None,
)
server = app.server          # expose Flask server for production deployment


@server.route("/api/upload", methods=["POST"])
def api_upload():
    files = request.files.getlist("files")
    if not files:
        return jsonify({"error": "No files received"}), 400

    results = []
    for f in files:
        filename = f.filename or "unknown.ulg"
        if not filename.lower().endswith(".ulg"):
            results.append({"status": "error", "filename": filename, "msg": "Not a .ulg file"})
            continue
        try:
            raw = f.read()
            fid = parser.make_flight_id(raw)

            if db.flight_exists(fid):
                results.append({"status": "skipped", "filename": filename})
                continue

            upload_path = Path("uploads") / f"{fid}.ulg"
            upload_path.write_bytes(raw)

            fid_parsed, duration_s, insights, topic_dfs = parser.parse_ulog(str(upload_path))
            db.store_flight(fid_parsed, filename, duration_s, insights, topic_dfs)

            results.append({"status": "added", "filename": filename})
        except Exception:
            results.append({
                "status": "error",
                "filename": filename,
                "msg": traceback.format_exc().splitlines()[-1],
            })

    return jsonify({"results": results})


# layout is a function so it re-reads the DB on every page load
app.layout = create_layout

callbacks.register(app)

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=8050)
