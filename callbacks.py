"""
All Dash callbacks. Call register(app) once from app.py.
"""
import traceback
from pathlib import Path

from dash import Input, Output, State, ALL, ctx, no_update, html
import plotly.graph_objects as go

import database as db
import ulog_parser as parser
import data_processing as dp
import charts

FLIGHT_COLORS = [
    "#c4c4c4",  # primary
    "#686868",  # secondary
    "#9e9e9e",  # tertiary
    "#484848",  # quaternary
    "#848484",  # quinary
    "#363636",  # senary
    "#b0b0b0",  # septenary
    "#585858",  # octonary
]


def _pick_color(existing: list[dict]) -> str:
    used = {f["color"] for f in existing}
    for c in FLIGHT_COLORS:
        if c not in used:
            return c
    return FLIGHT_COLORS[len(existing) % len(FLIGHT_COLORS)]


def register(app):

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
            score, _ = dp.flight_score(ins)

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
                _card("HEALTH",      f"{score}"),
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
        Output("main-chart",        "figure"),
        Input("tabs",               "value"),
        Input("store-selected",     "data"),
        Input("smooth-method",      "value"),
        Input("smooth-window",      "value"),
        Input("outlier-method",     "value"),
        Input("outlier-threshold",  "value"),
        State("store-flights",      "data"),
    )
    def update_chart(tab, selected, sm_method, sm_window, out_method, out_thresh, flights):
        if not selected or not flights:
            return charts._empty("No flights selected — import a .ulg file to begin")

        sel_flights = [f for f in flights if f["id"] in selected]
        if not sel_flights:
            return charts._empty()

        # Native HTML inputs return strings — coerce to the expected numeric types
        try:
            sm_window  = int(float(sm_window))   if sm_window  is not None else 20
        except (ValueError, TypeError):
            sm_window  = 20
        try:
            out_thresh = float(out_thresh)        if out_thresh is not None else 2.0
        except (ValueError, TypeError):
            out_thresh = 2.0

        topic_map = {
            "pitch":     "attitude",
            "roll":      "roll_rate",
            "altitude":  "altitude_est",
            "position":  "gps",
            "battery":   "battery",
            "motors":    "motor_rpm",
            "vibration": "vibration",
        }
        topic = topic_map.get(tab, "attitude")

        process_cols = {
            "attitude":    ["roll_deg", "pitch_deg", "yaw_deg", "pitch_setpoint_deg"],
            "roll_rate":   ["roll_rate_deg_s", "roll_setpoint_deg_s", "roll_integ_x100"],
            "altitude_est":["fused_alt_m", "baro_alt_m", "gps_alt_m", "alt_setpoint_m"],
            "battery":     ["voltage_v", "current_a", "remaining_pct"],
            "motor_rpm":   [],
            "vibration":   ["accel_mag"],
            "gps":         [],
        }

        flights_data = []
        for flight in sel_flights:
            raw_df = db.get_topic(flight["id"], topic)
            if raw_df is not None and not raw_df.empty:
                cols = process_cols.get(topic, [])
                if cols:
                    raw_df = dp.process_columns(
                        raw_df, cols,
                        sm_method, sm_window,
                        out_method, out_thresh,
                    )
            flights_data.append((flight, raw_df))

        draw = {
            "pitch":     charts.attitude,
            "roll":      charts.roll_rate,
            "altitude":  charts.altitude_est,
            "position":  charts.position,
            "battery":   charts.battery,
            "motors":    charts.motor_rpm,
            "vibration": charts.vibration,
        }
        return draw[tab](flights_data)

    # ── Slider value displays ──────────────────────────────────────────────────

    @app.callback(
        Output("smooth-window-val", "children"),
        Input("smooth-window", "value"),
    )
    def show_smooth_window(val):
        return str(val) if val is not None else "20"

    @app.callback(
        Output("outlier-threshold-val", "children"),
        Input("outlier-threshold", "value"),
    )
    def show_outlier_threshold(val):
        try:
            return f"{float(val):.2g}" if val is not None else "2.0"
        except (ValueError, TypeError):
            return "2.0"



# ── Helpers ───────────────────────────────────────────────────────────────────

def _card(label: str, value: str) -> html.Div:
    return html.Div(className="insight-card", children=[
        html.Div(value, className="card-value"),
        html.Div(label, className="card-label"),
    ])


def _empty_insight_cards():
    return html.Div("Import and select flights to see insights", className="insight-empty")
