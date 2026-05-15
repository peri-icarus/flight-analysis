# Flight Analyzer — Project Status Report
*Generated 2026-05-01 against `main` branch (commit `8620238`)*

---

## 1. Repo Structure

```
flight-analysis/
├── app.py                  # entry point
├── callbacks.py            # all Dash callbacks
├── charts.py               # Plotly figure builders
├── database.py             # SQLite layer
├── data_processing.py      # smoothing, scoring, formatting
├── layout.py               # UI tree (function, re-reads DB on each page load)
├── signal_catalog.py       # signal definitions for Custom tab
├── ulog_parser.py          # pyulog extraction & insight computation
├── flights.db              # SQLite database (+ -shm / -wal WAL files)
├── assets/
│   ├── style.css           # full custom theme
│   ├── upload.js           # client-side JS (likely upload drag-drop helpers)
│   └── logo_transparent.png
├── logs/                   # auto-imported on startup
│   ├── 04_21_SN9_Stratosphere.ulg
│   └── 2026_04_22_SN12mid.ulg
└── uploads/                # six uploaded .ulg files (UUID-named)
```

---

## 2. Stack & Dependencies

**No `requirements.txt` or `pyproject.toml` exists in the repo.** Environment is not reproducible from source. Inferred from imports:

| Package | Role |
|---|---|
| `dash` (4.1.0 observed) | Web framework |
| `plotly` | Chart rendering |
| `pandas` | DataFrame manipulation |
| `numpy` | Numerical processing |
| `pyulog` | PX4 ULog binary parser |
| `sqlite3` | stdlib — database backend |
| `hashlib` | stdlib — flight ID generation |
| `threading` | stdlib — background log import |

Python 3.12 (inferred from `__pycache__/*.cpython-312.pyc`).

---

## 3. Per-File Summary

**app.py** — Entry point. Creates directories, initializes DB, launches a daemon thread that syncs `logs/` into the database on startup (importing new files, removing deleted ones), instantiates the Dash app, and exposes `server = app.server` for gunicorn.

**layout.py** — Defines `create_layout()` as a function (called fresh on every page load so the flight store reflects current DB state). Builds the full sidebar-plus-main-panel structure including flight list, signal picker, phase toggle, and all 12 tab definitions.

**callbacks.py** — Registers all 10 Dash callbacks against the app via `register(app)`. Handles flight selection, deletion, chart rendering, phase filtering, signal picker visibility, and CSV export. Contains `_build_custom_chart()` as a module-level helper that orchestrates per-topic DB queries and assembles trace data for the Custom tab.

**charts.py** — One function per tab, each accepting `list[tuple[flight_dict, DataFrame|None]]` and returning a `go.Figure`. Manages multi-flight subplot layout, a shared grayscale+dash color scheme, RMS error subplots for attitude and roll, and the Custom multi-signal synchronized spike cursor view.

**database.py** — Thin SQLite layer. Stores flight metadata in a `flights` table; each flight's topic data goes into dynamically named tables `f{fid}_{topic}`. Reads downsample to 5,000 points for plotting; a separate `get_topic_full` is used for CSV export.

**ulog_parser.py** — Parses a `.ulg` file via `pyulog`, extracts 13 topic DataFrames, computes per-flight insight scalars, and detects balloon release time using sustained-descent logic. All timestamps normalized to `ulog.start_timestamp` so every topic and `release_t_s` share the same time origin.

**data_processing.py** — Stateless utility module: rolling/EWMA/median smoothing, IQR/z-score outlier removal, a 0–100 health score formula (battery 35 pts, vibration 30, GPS 20, efficiency 15), and display formatters.

**signal_catalog.py** — Static definition of 34 signals across 9 groups available in the Custom tab. Signal IDs follow `"topic|column"` which maps directly to the DB table and column names.

---

## 4. Callback Inventory

| # | Function | Inputs | Outputs | Does |
|---|---|---|---|---|
| 1 | `toggle_sidebar_section` | `tabs.value` | `sidebar-view-section.style`, `sidebar-signals-section.style` | Always shows VIEW; shows SIGNALS only when Custom tab is active |
| 2 | `clear_signals` | `btn-signals-clear.n_clicks` | `{type:signal-check, group:ALL}.value` | Resets all signal checkboxes to `[]` |
| 3 | `toggle_phase` | `btn-phase-toggle.n_clicks` | `phase-filter.data`, `btn-phase-toggle.children`, `btn-phase-toggle.className` | Toggles `phase-filter` store between `"full"` and `"active"`, updates button label and active CSS class |
| 4 | `select_all_none` | `btn-select-all.n_clicks`, `btn-select-none.n_clicks` | `store-selected.data` | Fills selected list with all flight IDs or clears it |
| 5 | `toggle_flight` | `{type:flight-toggle, id:ALL}.n_clicks` | `store-selected.data` | Adds or removes a single flight ID from the selection |
| 6 | `delete_flight` | `{type:flight-delete, id:ALL}.n_clicks` | `store-flights.data`, `store-selected.data` | Deletes flight from SQLite and removes it from both stores |
| 7 | `render_flight_list` | `store-flights.data`, `store-selected.data` | `flight-list.children`, `no-flights-hint.style` | Rebuilds the sidebar flight list; shows hint when empty |
| 8 | `render_insights` | `store-selected.data` | `insight-cards.children` | Renders duration, max-alt, speed, voltage, distance, and health cards for selected flights |
| 9 | `update_chart` | `tabs.value`, `store-selected.data`, `phase-filter.data`, `{type:signal-check, group:ALL}.value` | `main-chart.figure` | Master chart callback — dispatches to the appropriate `charts.*` function; builds custom multi-signal view via `_build_custom_chart` |
| 10 | `download_csv` | `btn-download-csv.n_clicks` | `download-csv.data` | Fetches full (non-downsampled) topic data and sends it as a CSV download — **BROKEN: `btn-download-csv` does not exist in `layout.py`** |

---

## 5. ULog Parsing

**Extracted topics (13 streams):**

| Topic key | Source ULog message(s) | Key columns produced |
|---|---|---|
| `altitude` | `vehicle_air_data`, `vehicle_local_position` (fallback: `vehicle_global_position`) | `altitude_m`, `speed_ms` |
| `attitude` | `vehicle_attitude`, `vehicle_attitude_setpoint` | `roll_deg`, `pitch_deg`, `yaw_deg`, `pitch_setpoint_deg` |
| `battery` | `battery_status` | `voltage_v`, `current_a`, `remaining_pct` |
| `motors` | `actuator_outputs` | `motor_0` … `motor_7` (µs commands, filtered to >900 µs) |
| `vibration` | `sensor_combined` | `accel_x/y/z`, `accel_mag` |
| `gps` | `vehicle_global_position` → `vehicle_gps_position` / `sensor_gps` | `lat`, `lon`, `alt` |
| `roll_rate` | `vehicle_angular_velocity`, `vehicle_rates_setpoint`, `rate_ctrl_status` | `roll_rate_deg_s`, `roll_setpoint_deg_s`, `roll_integ_x100` |
| `motor_rpm` | `esc_status` | `rpm_0` … `rpm_7` |
| `altitude_est` | `vehicle_local_position`, `vehicle_air_data`, `sensor_gps` / `vehicle_gps_position` | `fused_alt_m`, `baro_alt_m`, `gps_alt_m` (all AGL-zeroed at log start) |
| `servos` | `actuator_servos`, `/zeus/power` (custom) | `servo_0…3`, `rail_voltage_v`, `rail_current_a`, `rail_power_w` |
| `airspeed` | `airspeed_validated` | `ias_ms`, `tas_ms`, `sensor_valid` |
| `temperature` | `/zeus/temperature` (custom) | `motor_coil_temp_c`, `motor_ctrl_temp_c`, `fc_temp_c`, `power_temp_c`, `pitot_temp_c`, `radio_temp_c`, `payload_temp_c` |
| `radio` | `/zeus/silvus_0` (custom) | `snr_db`, `rssi_dbm`, `noise_dbm`, `connected`, `ant0…3_rssi_dbm` |

**Storage:** SQLite WAL, one table per topic per flight: `f{8-char-md5}_{topic}`. Downsampled to 5,000 rows via `rowid % stride` for plot queries; full table for CSV export. No compression.

**Multi-instance topics:** Not supported. `_get_df` calls `ulog.get_dataset(topic)` which returns instance 0 only. Logs with multiple IMUs or multiple battery monitors will silently use the first instance.

---

## 6. Feature Inventory

| Feature | Status | Notes |
|---|---|---|
| File upload (drag-drop UI) | NOT STARTED / REMOVED | CSS styles exist (`.upload-zone`, `.btn-load-local`) but no `dcc.Upload` in `layout.py`; only auto-import from `logs/` |
| Time-series plots | WORKING | 11 standard tabs: Pitch, Roll, Altitude, Battery, Motors, Servos, Vibration, Airspeed, Temperature, Radio, Position |
| Shared time cursor (Custom tab) | WORKING | `shared_xaxes=True` + `spikemode="across"` in `charts.custom()` |
| Map view | WORKING | Position tab uses `go.Scattermapbox` with `carto-darkmatter`; auto-fits zoom; start/release/landing markers |
| Flight mode timeline | NOT STARTED | No extraction of `vehicle_status` / `commander_state`; no flight-mode annotation on charts |
| Parameter viewer | NOT STARTED | ULog parameters not read from `ulog.initial_parameters` |
| Message log | NOT STARTED | ULog logged messages (`ulog.logged_messages`) not extracted |
| Multi-flight comparison | WORKING | All tabs support N flights overlaid; color/dash differentiation |
| Anomaly detection | PARTIAL | Vibration LOW/HIGH threshold lines rendered; health score flags Battery, Vibration, GPS, Efficiency — no active alert system or outlier annotation on charts |
| Export / reporting | BROKEN | `dcc.Download` component present and callback implemented, but trigger button `btn-download-csv` is absent from `layout.py` |
| Authentication | NOT STARTED | No auth layer of any kind |

---

## 7. Open TODO / FIXME Comments

**None found.** The codebase contains zero `TODO`, `FIXME`, `HACK`, or `XXX` markers across all Python files.

---

## 8. Known Performance & Reliability Issues

1. **Connection-per-query:** `_conn()` opens a new `sqlite3.connect()` call on every `get_topic`, `load_flights`, `delete_flight`, etc. There is no connection pooling or context caching. Under concurrent chart renders this creates unnecessary overhead and relies on `check_same_thread=False` to disable SQLite's thread-safety guard entirely.

2. **Downsampling is rowid-based, not time-based:** `WHERE rowid % stride = 0` assumes uniform sampling. Topics with variable-rate logging (GPS at ~5 Hz, vibration at ~250 Hz) will produce visually different density after downsampling. Time-based downsampling (e.g. pandas `resample`) would be more correct.

3. **GPS decimation in `charts.position` is a no-op:** `step = max(1, len(df) // 10000)` — but `get_topic` already caps at 5,000 rows, so `step` is always 1. The `df.iloc[::step]` slice never reduces the data.

4. **`charts.motors()` is unreachable dead code:** The callback's `draw` dict maps `"motors" → charts.motor_rpm`. The `motors()` function (which renders per-motor PWM subplots) is defined but never called.

5. **`charts.overview()` is unreachable dead code:** No tab routes to it. May predate the current tab structure.

6. **`_apply_theme()` iterates `dir(fig.layout)`** on every chart render to bulk-apply axis styles. Degrades on high subplot-count custom views.

7. **DB path is CWD-relative:** `DB_PATH = Path("flights.db")` breaks silently if the app is started from any directory other than the repo root.

8. **Smoothing is applied post-downsample:** `dp.process_columns` smooths the already-downsampled 5,000-point series. For high-frequency topics the smoothing window operates on data already reduced to 1/50th of the original, making the window semantics misleading.

---

## 9. Deployment State

- **Running environment:** Local development confirmed; git log "uploaded to server" suggests deployment to a remote host (likely EC2) but no deployment artifacts are committed.
- **No deployment config present:** Zero `gunicorn.conf.py`, systemd unit files, nginx/caddy config, Dockerfile, `docker-compose.yml`, `.env`, or `Procfile`.
- **Production-ready hook exists:** `server = app.server` in `app.py` exposes the underlying Flask app for gunicorn.
- **Presumed invocation:** `python app.py` (debug mode, `0.0.0.0:8050`); or gunicorn if deployed manually. No process supervisor.
- **No authentication:** The app is fully open. Anyone with network access to port 8050 can read and delete flight data.
- **Database durability:** WAL mode enabled; `flights.db-shm` and `flights.db-wal` present, meaning a prior session was not cleanly checkpointed.

---

## 10. Top 3 Weakest Parts

**1. No dependency manifest.**
There is no `requirements.txt` or `pyproject.toml`. The deployment is entirely non-reproducible — a fresh `pip install` requires guessing every package and version. This is the highest single risk if the server is ever replaced or a dependency is auto-upgraded.

**2. The database layer is fragile and unsafe under load.**
Every read and write opens a raw `sqlite3` connection with `check_same_thread=False`. There is no pooling, no retry logic, and no protection against the background import thread writing at the same moment as a user-triggered chart render. SQLite WAL mitigates this for reads, but concurrent writes (import + delete) can still serialize incorrectly. The rowid-based downsampling also silently degrades data quality for non-uniform-rate topics.

**3. Multiple broken or dead code paths with no markers.**
The CSV export button (`btn-download-csv`) is absent from the layout, making export silently non-functional. `charts.motors()` and `charts.overview()` are fully implemented but unreachable. The upload UI is fully styled but has no corresponding component. None of these have comments or markers explaining their status, making it unclear whether they are intentionally deferred or accidentally broken.
