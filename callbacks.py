"""
All Dash callbacks. Call register(app) once from app.py.
"""
import traceback
from pathlib import Path

import pandas as pd
from dash import Input, Output, State, ALL, ctx, no_update, html, dcc
import plotly.graph_objects as go

import database as db
import ulog_parser as parser
import data_processing as dp
import charts
from signal_catalog import SIGNAL_BY_ID, CATALOG


def register(app):

    # ── Sidebar: swap VIEW ↔ SIGNALS based on active tab ─────────────────────

    @app.callback(
        Output("sidebar-view-section",     "style"),
        Output("sidebar-signals-section",  "style"),
        Input("tabs", "value"),
    )
    def toggle_sidebar_section(tab):
        signals_style = {"display": "block"} if tab == "custom" else {"display": "none"}
        return {"display": "block"}, signals_style

    # ── Clear all signal checkboxes ───────────────────────────────────────────

    @app.callback(
        Output({"type": "signal-check", "group": ALL}, "value"),
        Input("btn-signals-clear", "n_clicks"),
        State({"type": "signal-check", "group": ALL}, "value"),
        prevent_initial_call=True,
    )
    def clear_signals(n_clicks, current_values):
        return [[] for _ in current_values]

    # ── Phase toggle ──────────────────────────────────────────────────────────

    @app.callback(
        Output("phase-filter",     "data"),
        Output("btn-phase-toggle", "children"),
        Output("btn-phase-toggle", "className"),
        Input("btn-phase-toggle",  "n_clicks"),
        State("phase-filter",      "data"),
        prevent_initial_call=True,
    )
    def toggle_phase(n_clicks, current):
        if current == "full":
            return "active", "Post-Release", "btn-phase btn-phase--active"
        return "full", "Full Flight", "btn-phase"

    # ── Select all / none ─────────────────────────────────────────────────────

    @app.callback(
        Output("store-selected", "data", allow_duplicate=True),
        Input("btn-select-all",  "n_clicks"),
        Input("btn-select-none", "n_clicks"),
        State("store-flights",   "data"),
        prevent_initial_call=True,
    )
    def select_all_none(all_clicks, none_clicks, flights):
        if not flights:
            return []
        triggered = ctx.triggered_id
        if triggered == "btn-select-all":
            return [f["id"] for f in flights]
        return []

    # ── Toggle individual flight ──────────────────────────────────────────────

    @app.callback(
        Output("store-selected", "data", allow_duplicate=True),
        Input({"type": "flight-toggle", "id": ALL}, "n_clicks"),
        State("store-selected", "data"),
        prevent_initial_call=True,
    )
    def toggle_flight(n_clicks_list, selected):
        if not ctx.triggered_id or not any(n_clicks_list):
            return no_update
        fid = ctx.triggered_id["id"]
        if selected is None:
            selected = []
        if fid in selected:
            return [x for x in selected if x != fid]
        return selected + [fid]

    # ── Delete flight ─────────────────────────────────────────────────────────

    @app.callback(
        Output("store-flights",  "data",  allow_duplicate=True),
        Output("store-selected", "data",  allow_duplicate=True),
        Input({"type": "flight-delete", "id": ALL}, "n_clicks"),
        State("store-flights",  "data"),
        State("store-selected", "data"),
        prevent_initial_call=True,
    )
    def delete_flight(n_clicks_list, flights, selected):
        if not ctx.triggered_id or not any(n_clicks_list):
            return no_update, no_update
        fid = ctx.triggered_id["id"]
        db.delete_flight(fid)
        new_flights  = [f for f in flights  if f["id"] != fid]
        new_selected = [s for s in selected if s != fid]
        return new_flights, new_selected

    # ── Render flight list sidebar ────────────────────────────────────────────

    @app.callback(
        Output("flight-list",    "children"),
        Output("no-flights-hint","style"),
        Input("store-flights",   "data"),
        Input("store-selected",  "data"),
    )
    def render_flight_list(flights, selected):
        if not flights:
            return [], {"display": "block"}

        items = []
        for flight in flights:
            fid       = flight["id"]
            is_sel    = fid in (selected or [])
            color     = flight["color"]
            ins       = flight.get("insights", {})
            dur_s     = ins.get("duration_s", flight.get("duration_s", 0))
            dur_str   = dp.fmt_duration(dur_s) if dur_s else "—"
            score, _  = dp.flight_score(ins)

            items.append(
                html.Div(
                    className=f"flight-item {'flight-item-active' if is_sel else ''}",
                    style={"borderLeftColor": color if is_sel else "transparent"},
                    children=[
                        html.Div(
                            className="flight-item-main",
                            id={"type": "flight-toggle", "id": fid},
                            n_clicks=0,
                            children=[
                                html.Div(
                                    className="flight-color-dot",
                                    style={"background": color},
                                ),
                                html.Div(className="flight-item-info", children=[
                                    html.Div(
                                        flight.get("name", flight["filename"]),
                                        className="flight-name",
                                        title=flight.get("filename", ""),
                                    ),
                                    html.Div(dur_str, className="flight-meta"),
                                ]),
                                html.Div(
                                    f"{score}",
                                    className="flight-score",
                                    style={"color": dp.score_color(score)},
                                    title="Health score",
                                ),
                            ],
                        ),
                        html.Button(
                            "×",
                            id={"type": "flight-delete", "id": fid},
                            className="flight-delete-btn",
                            n_clicks=0,
                            title="Remove flight",
                        ),
                    ],
                )
            )

        return items, {"display": "none"}

    # ── Insight cards ─────────────────────────────────────────────────────────

    @app.callback(
        Output("insight-cards", "children"),
        Input("store-selected", "data"),
        State("store-flights",  "data"),
    )
    def render_insights(selected, flights):
        if not selected or not flights:
            return _empty_insight_cards()

        sel_flights = [f for f in flights if f["id"] in selected]
        if not sel_flights:
            return _empty_insight_cards()

        def _flight_cards(flight):
            ins = flight.get("insights", {})
            score, breakdown = dp.flight_score(ins)

            def _val(key, default="—", fmt=None):
                v = ins.get(key)
                if v is None:
                    return default
                return fmt(v) if fmt else v

            return [
                _card("DURATION",    dp.fmt_duration(ins.get("duration_s", 0))),
                _card("MAX ALT",     _val("max_altitude_m",   fmt=lambda v: f"{v:.0f}m")),
                _card("MAX SPEED",   _val("max_speed_ms",     fmt=lambda v: f"{v:.1f}m/s")),
                _card("MIN VOLTAGE", _val("min_voltage_v",    fmt=lambda v: f"{v:.2f}V")),
                _card("DISTANCE",    _val("total_distance_m", fmt=dp.fmt_distance)),
                _health_card(score, breakdown),
            ]

        if len(sel_flights) == 1:
            f = sel_flights[0]
            return [
                html.Div(f.get("name", ""), className="insight-header"),
                html.Div(_flight_cards(f), className="insight-cards"),
            ]

        # Multi-flight: one labeled row per flight
        rows = []
        for f in sel_flights:
            dot = html.Span(className="insight-dot",
                            style={"background": f.get("color", "#888")})
            rows.append(html.Div([
                html.Div([dot, f.get("name", "")], className="insight-header"),
                html.Div(_flight_cards(f), className="insight-cards"),
            ], className="insight-flight-row"))
        return rows

    # ── Main chart ────────────────────────────────────────────────────────────

    @app.callback(
        Output("main-chart",    "figure"),
        Input("tabs",           "value"),
        Input("store-selected", "data"),
        Input("phase-filter",   "data"),
        Input({"type": "signal-check", "group": ALL}, "value"),
        State("store-flights",  "data"),
    )
    def update_chart(tab, selected, phase, signal_groups, flights):
        # Signal checkbox changes only matter on the custom tab
        if (isinstance(ctx.triggered_id, dict)
                and ctx.triggered_id.get("type") == "signal-check"
                and tab != "custom"):
            return no_update

        if not selected or not flights:
            return charts._empty("No flights selected — import a .ulg file to begin")

        sel_flights = [f for f in flights if f["id"] in selected]
        if not sel_flights:
            return charts._empty()

        # ── Custom multi-signal view ───────────────────────────────────────────
        if tab == "custom":
            selected_signals = [s for grp in (signal_groups or []) for s in (grp or [])]
            if not selected_signals:
                return charts._empty(
                    "Select signals from the sidebar to build your custom view"
                )
            return _build_custom_chart(sel_flights, selected_signals, phase)

        # ── Standard single-topic tabs ─────────────────────────────────────────
        sm_method  = "rolling"
        sm_window  = 20
        out_method = "none"
        out_thresh = 2.0

        topic_map = {
            "pitch":       "attitude",
            "roll":        "roll_rate",
            "altitude":    "altitude_est",
            "position":    "gps",
            "battery":     "battery",
            "motors":      "motor_rpm",
            "servos":      "servos",
            "vibration":   "vibration",
            "airspeed":    "airspeed",
            "temperature": "temperature",
            "radio":       "radio",
        }
        topic = topic_map.get(tab, "attitude")

        process_cols = {
            "attitude":     ["roll_deg", "pitch_deg", "yaw_deg", "pitch_setpoint_deg"],
            "roll_rate":    ["roll_rate_deg_s", "roll_setpoint_deg_s", "roll_integ_x100"],
            "altitude_est": ["fused_alt_m", "baro_alt_m", "gps_alt_m"],
            "battery":      ["voltage_v", "current_a", "remaining_pct"],
            "motor_rpm":    [],
            "servos":       ["rail_current_a", "rail_voltage_v"],
            "vibration":    ["accel_mag"],
            "gps":          [],
            "airspeed":     ["ias_ms", "tas_ms"],
            "temperature":  ["motor_coil_temp_c", "motor_ctrl_temp_c", "fc_temp_c",
                             "power_temp_c", "pitot_temp_c", "radio_temp_c", "payload_temp_c"],
            "radio":        ["snr_db", "rssi_dbm"],
        }

        flights_data = []
        for flight in sel_flights:
            raw_df = db.get_topic(flight["id"], topic)
            if raw_df is not None and not raw_df.empty:
                if phase == "active":
                    release_t = flight.get("insights", {}).get("release_t_s")
                    if release_t and "t_s" in raw_df.columns:
                        raw_df = raw_df[raw_df["t_s"] >= release_t].reset_index(drop=True)
                cols = process_cols.get(topic, [])
                if cols:
                    raw_df = dp.process_columns(
                        raw_df, cols,
                        sm_method, sm_window,
                        out_method, out_thresh,
                    )
            flights_data.append((flight, raw_df))

        draw = {
            "pitch":       charts.attitude,
            "roll":        charts.roll_rate,
            "altitude":    charts.altitude_est,
            "position":    charts.position,
            "battery":     charts.battery,
            "motors":      charts.motor_rpm,
            "servos":      charts.servos,
            "vibration":   charts.vibration,
            "airspeed":    charts.airspeed,
            "temperature": charts.temperature,
            "radio":       charts.radio,
        }
        return draw[tab](flights_data)

    # ── Preset: load ─────────────────────────────────────────────────────────

    @app.callback(
        Output({"type": "signal-check", "group": ALL}, "value",
               allow_duplicate=True),
        Input("preset-dropdown", "value"),
        State({"type": "signal-check", "group": ALL}, "value"),
        prevent_initial_call=True,
    )
    def load_preset_callback(preset_id, current_values):
        """Apply a saved preset by setting each signal-check group's value."""
        if not preset_id:
            return no_update
        preset = db.load_preset(int(preset_id))
        if not preset:
            return no_update
        sig_set = set(preset["signal_ids"])
        return [
            [s["id"] for s in group["signals"] if s["id"] in sig_set]
            for group in CATALOG
        ]

    # ── Preset: save ──────────────────────────────────────────────────────────

    @app.callback(
        Output("preset-dropdown",   "options"),
        Output("preset-name-input", "value"),
        Input("btn-save-preset-confirm", "n_clicks"),
        State("preset-name-input", "value"),
        State({"type": "signal-check", "group": ALL}, "value"),
        prevent_initial_call=True,
    )
    def save_preset_callback(n_clicks, name, signal_groups):
        """Save the current signal selection as a named preset."""
        name = (name or "").strip()
        if not name:
            return no_update, no_update
        signal_ids = [s for grp in (signal_groups or []) for s in (grp or [])]
        if not signal_ids:
            return no_update, no_update
        db.save_preset(name, signal_ids)
        return _preset_options(), ""

    # ── Preset: delete ────────────────────────────────────────────────────────

    @app.callback(
        Output("preset-dropdown", "options", allow_duplicate=True),
        Output("preset-dropdown", "value"),
        Input("btn-delete-preset", "n_clicks"),
        State("preset-dropdown", "value"),
        prevent_initial_call=True,
    )
    def delete_preset_callback(n_clicks, preset_id):
        """Delete the selected preset and clear the dropdown selection."""
        if not preset_id:
            return no_update, no_update
        db.delete_preset(int(preset_id))
        return _preset_options(), None

    # ── CSV download ──────────────────────────────────────────────────────────

    @app.callback(
        Output("download-csv", "data"),
        Input("btn-download-csv", "n_clicks"),
        State("tabs",           "value"),
        State("store-selected", "data"),
        State("store-flights",  "data"),
        State({"type": "signal-check", "group": ALL}, "value"),
        State("phase-filter",   "data"),
        prevent_initial_call=True,
    )
    def download_csv(n_clicks, tab, selected, flights, signal_groups, phase):
        """Export current view as CSV — full resolution, no downsampling."""
        if not selected or not flights:
            return no_update

        sel_flights = [f for f in flights if f["id"] in selected]
        if not sel_flights:
            return no_update

        # ── Custom tab: export all selected signals merged by time ────────────
        if tab == "custom":
            combined = _build_custom_csv(sel_flights, signal_groups, phase)
            if combined is None:
                return no_update
            fname = (
                f"{sel_flights[0].get('name', selected[0])}_custom.csv"
                if len(sel_flights) == 1 else "flights_custom.csv"
            )
            return dcc.send_data_frame(combined.to_csv, fname, index=False)

        # ── Standard tabs: export the single topic for this tab ───────────────
        topic_map = {
            "pitch":       "attitude",
            "roll":        "roll_rate",
            "altitude":    "altitude_est",
            "position":    "gps",
            "battery":     "battery",
            "motors":      "motor_rpm",
            "servos":      "servos",
            "vibration":   "vibration",
            "airspeed":    "airspeed",
            "temperature": "temperature",
            "radio":       "radio",
        }
        topic = topic_map.get(tab)
        if not topic:
            return no_update

        dfs = []
        for flight in sel_flights:
            df = db.get_topic_full(flight["id"], topic)
            if df is not None and not df.empty:
                df.insert(0, "flight", flight.get("name", flight["filename"]))
                dfs.append(df)

        if not dfs:
            return no_update

        combined = pd.concat(dfs, ignore_index=True)
        fname = (
            f"{sel_flights[0].get('name', selected[0])}_{tab}.csv"
            if len(sel_flights) == 1 else f"flights_{tab}.csv"
        )
        return dcc.send_data_frame(combined.to_csv, fname, index=False)




# ── Custom tab helpers ────────────────────────────────────────────────────────

def _build_custom_csv(
    sel_flights: list[dict],
    signal_groups: list[list[str]],
    phase: str,
) -> pd.DataFrame | None:
    """Build a merged full-resolution DataFrame for CSV export of the Custom tab.

    Signals from the same topic share timestamps naturally; signals from
    different topics are outer-joined on t_s so every sample is preserved
    with NaN where a topic has no reading at that exact time.
    Columns are renamed to human-readable "Label (unit)" form.
    """
    selected_signals = [s for grp in (signal_groups or []) for s in (grp or [])]
    if not selected_signals:
        return None

    # Match chart ordering: altitude pinned first, then deduplicate
    PINNED = "altitude_est|fused_alt_m"
    ordered = [PINNED] + [s for s in selected_signals if s != PINNED]
    seen: set[str] = set()
    signals = [s for s in ordered if not (s in seen or seen.add(s))]

    # Group by topic to minimise DB queries
    topic_to_cols: dict[str, list[str]] = {}
    for sig_id in signals:
        topic, col = sig_id.split("|", 1)
        topic_to_cols.setdefault(topic, []).append(col)

    all_dfs: list[pd.DataFrame] = []

    for flight in sel_flights:
        fid       = flight["id"]
        fname     = flight.get("name", flight.get("filename", fid))
        release_t = flight.get("insights", {}).get("release_t_s")

        topic_dfs: list[pd.DataFrame] = []
        for topic, cols in topic_to_cols.items():
            df = db.get_topic_full(fid, topic)
            if df is None or df.empty:
                continue
            if phase == "active" and release_t and "t_s" in df.columns:
                df = df[df["t_s"] >= release_t].reset_index(drop=True)

            available = [c for c in cols if c in df.columns]
            if not available:
                continue

            df = df[["t_s"] + available].copy()

            # Rename to "Label (unit)"
            rename: dict[str, str] = {}
            for col in available:
                sig = SIGNAL_BY_ID.get(f"{topic}|{col}", {})
                label = sig.get("label", col)
                unit  = sig.get("unit", "")
                rename[col] = f"{label} ({unit})" if unit else label
            df = df.rename(columns=rename)
            topic_dfs.append(df)

        if not topic_dfs:
            continue

        # Outer-join across topics: every sample from every topic is kept
        merged = topic_dfs[0]
        for tdf in topic_dfs[1:]:
            merged = (
                pd.merge(merged, tdf, on="t_s", how="outer")
                .sort_values("t_s")
                .reset_index(drop=True)
            )

        merged.insert(0, "flight", fname)
        all_dfs.append(merged)

    if not all_dfs:
        return None

    return pd.concat(all_dfs, ignore_index=True)


def _build_custom_chart(sel_flights: list[dict],
                        selected_signals: list[str],
                        phase: str) -> object:
    """Load data for each selected signal and build the multi-subplot figure."""

    # Altitude is always pinned as the first row for reference
    PINNED = "altitude_est|fused_alt_m"
    ordered = [PINNED] + [s for s in selected_signals if s != PINNED]

    # Deduplicate while preserving order
    seen: set[str] = set()
    signals: list[str] = [s for s in ordered if not (s in seen or seen.add(s))]

    # Group signals by topic to minimise DB queries
    topic_to_cols: dict[str, list[str]] = {}
    for sig_id in signals:
        topic, col = sig_id.split("|", 1)
        topic_to_cols.setdefault(topic, []).append(col)

    # Load and phase-filter each topic for each flight
    cache: dict[tuple[str, str], object] = {}   # (fid, topic) -> df | None
    for flight in sel_flights:
        fid       = flight["id"]
        release_t = flight.get("insights", {}).get("release_t_s")
        for topic in topic_to_cols:
            df = db.get_topic(fid, topic)
            if df is not None and not df.empty:
                if phase == "active" and release_t and "t_s" in df.columns:
                    df = df[df["t_s"] >= release_t].reset_index(drop=True)
                cache[(fid, topic)] = df
            else:
                cache[(fid, topic)] = None

    # Build per-signal trace lists for the chart
    signals_data: list[dict] = []
    for sig_id in signals:
        topic, col = sig_id.split("|", 1)
        sig_info   = SIGNAL_BY_ID.get(sig_id, {"id": sig_id, "label": col, "unit": ""})
        traces: list[tuple] = []
        for flight in sel_flights:
            df = cache.get((flight["id"], topic))
            if df is not None and col in df.columns:
                traces.append((flight, df["t_s"].values, df[col].values))
            else:
                traces.append((flight, None, None))
        signals_data.append({"sig": sig_info, "traces": traces})

    return charts.custom(signals_data)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _preset_options() -> list[dict]:
    """Build preset-dropdown options from the current DB state."""
    return [{"label": p["name"], "value": p["id"]} for p in db.list_presets()]

def _card(label: str, value: str) -> html.Div:
    return html.Div(className="insight-card", children=[
        html.Div(value, className="card-value"),
        html.Div(label, className="card-label"),
    ])


def _empty_insight_cards():
    return html.Div("Import and select flights to see insights", className="insight-empty")


def _health_card(score: int, breakdown: dict) -> html.Div:
    color = dp.score_color(score)
    maxes = {"Battery": 35, "Vibration": 30, "GPS": 20, "Efficiency": 15}
    flagged = [k for k, v in breakdown.items() if maxes.get(k, 1) > 0 and (v / maxes[k]) < 0.70]
    sub = " · ".join(flagged) if flagged else "All systems nominal"
    return html.Div(className="insight-card", children=[
        html.Div(f"{score}", className="card-value", style={"color": color}),
        html.Div("HEALTH", className="card-label"),
        html.Div(sub, className="card-health-sub"),
    ])
