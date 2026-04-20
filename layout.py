"""
Dash application layout.
The layout function is called on each page request so the flight store
is always seeded with the current database contents.
"""
from dash import dcc, html
from database import load_flights

FLIGHT_COLORS = [
    "#c4c4c4",   # primary
    "#686868",   # secondary
    "#9e9e9e",   # tertiary
    "#484848",   # quaternary
    "#848484",   # quinary
    "#363636",   # senary
    "#b0b0b0",   # septenary
    "#585858",   # octonary
]


def _pick_color(existing: list[dict]) -> str:
    used = {f["color"] for f in existing}
    for c in FLIGHT_COLORS:
        if c not in used:
            return c
    return FLIGHT_COLORS[len(existing) % len(FLIGHT_COLORS)]


def _seed_flights(db_flights: list[dict]) -> list[dict]:
    """Attach colors and display names to DB records (neither is stored in DB)."""
    result = []
    for i, f in enumerate(db_flights):
        f = dict(f)
        f["color"] = FLIGHT_COLORS[i % len(FLIGHT_COLORS)]
        f.setdefault("name", f["filename"].replace(".ulg", "").replace("_", " "))
        result.append(f)
    return result


def create_layout():
    db_flights = load_flights()
    flights = _seed_flights(db_flights)
    selected = [f["id"] for f in flights]

    return html.Div(
        id="root",
        children=[
            # ── Shared state stores ──
            dcc.Store(id="store-flights", data=flights, storage_type="memory"),
            dcc.Store(id="store-selected", data=selected, storage_type="memory"),
            dcc.Store(id="store-upload-trigger", data=0),

            # ── Main container ──
            html.Div(
                className="app-container",
                children=[

                    # ══════════════ SIDEBAR ══════════════
                    html.Div(
                        className="sidebar",
                        children=[
                            # Branding
                            html.Div(className="sidebar-brand", children=[
                                html.Img(
                                    src="/assets/logo_transparent.png",
                                    className="brand-logo",
                                ),
                                html.Div([
                                    html.Span("FLIGHT", className="brand-title"),
                                    html.Span("ANALYZER", className="brand-subtitle"),
                                ], className="brand-text"),
                            ]),

                            html.Hr(className="sidebar-divider"),

                            # Import section
                            html.Div(className="sidebar-section", children=[
                                html.Div("IMPORT", className="section-label"),

                                # Upload zone — handled by assets/upload.js via /api/upload
                                html.Div(
                                    id="upload-zone",
                                    className="upload-zone",
                                    children=html.Div(
                                        className="upload-inner",
                                        children=[
                                            html.Div("⬆", className="upload-icon"),
                                            html.Div("Drop .ulg files here",
                                                     className="upload-text"),
                                            html.Div("or click to browse",
                                                     className="upload-subtext"),
                                        ],
                                    ),
                                ),

                                # Local path loader — reads directly from server disk
                                # (bypasses browser memory limits for large files)
                                html.Div(className="local-load-row", children=[
                                    dcc.Input(
                                        id="local-path-input",
                                        type="text",
                                        placeholder="Or paste local file path…",
                                        className="local-path-input",
                                        debounce=False,
                                    ),
                                    html.Button(
                                        "Load",
                                        id="btn-load-local",
                                        className="btn-load-local",
                                        n_clicks=0,
                                    ),
                                ]),

                                html.Div(id="upload-status", className="upload-status"),
                            ]),

                            html.Hr(className="sidebar-divider"),

                            # Flight list
                            html.Div(className="sidebar-section flights-section", children=[
                                html.Div(
                                    className="section-header",
                                    children=[
                                        html.Span("FLIGHTS", className="section-label"),
                                        html.Div([
                                            html.Button("All", id="btn-select-all",
                                                        className="btn-tiny", n_clicks=0),
                                            html.Button("None", id="btn-select-none",
                                                        className="btn-tiny", n_clicks=0),
                                        ], className="section-actions"),
                                    ]
                                ),
                                html.Div(id="flight-list", className="flight-list"),
                                html.Div(id="no-flights-hint",
                                         className="no-flights-hint",
                                         children="Import a .ulg file to begin"),
                            ]),

                            html.Hr(className="sidebar-divider"),

                            # Processing controls — native HTML elements for full CSS control
                            html.Div(className="sidebar-section", children=[
                                html.Div("SIGNAL PROCESSING", className="section-label"),

                                html.Div(className="control-group", children=[
                                    html.Div("Smoothing", className="control-label"),
                                    dcc.RadioItems(
                                        id="smooth-method",
                                        options=[
                                            {"label": "None",         "value": "none"},
                                            {"label": "Rolling Mean", "value": "rolling"},
                                            {"label": "EWMA",         "value": "ewma"},
                                            {"label": "Median",       "value": "median"},
                                        ],
                                        value="rolling",
                                        className="radio-select",
                                        inputStyle={"display": "none"},
                                    ),
                                    html.Div(className="slider-row", children=[
                                        html.Div(className="slider-header", children=[
                                            html.Span("Window", className="slider-label"),
                                            html.Span("20", id="smooth-window-val",
                                                      className="slider-val"),
                                        ]),
                                        dcc.Input(
                                            id="smooth-window",
                                            type="range",
                                            min=2, max=100, step=1,
                                            value=20,
                                            className="native-slider",
                                        ),
                                    ]),
                                ]),

                                html.Div(className="control-group", children=[
                                    html.Div("Outlier Removal", className="control-label"),
                                    dcc.RadioItems(
                                        id="outlier-method",
                                        options=[
                                            {"label": "None",    "value": "none"},
                                            {"label": "IQR",     "value": "iqr"},
                                            {"label": "Z-Score", "value": "zscore"},
                                        ],
                                        value="none",
                                        className="radio-select",
                                        inputStyle={"display": "none"},
                                    ),
                                    html.Div(className="slider-row", children=[
                                        html.Div(className="slider-header", children=[
                                            html.Span("Threshold", className="slider-label"),
                                            html.Span("2.0", id="outlier-threshold-val",
                                                      className="slider-val"),
                                        ]),
                                        dcc.Input(
                                            id="outlier-threshold",
                                            type="range",
                                            min=1.0, max=5.0, step=0.25,
                                            value=2.0,
                                            className="native-slider",
                                        ),
                                    ]),
                                ]),
                            ]),
                        ],
                    ),

                    # ══════════════ MAIN PANEL ══════════════
                    html.Div(
                        className="main-panel",
                        children=[

                            # Insight cards row
                            html.Div(id="insight-cards", className="insight-row"),

                            # Tabs + chart
                            html.Div(className="chart-container", children=[
                                dcc.Tabs(
                                    id="tabs",
                                    value="pitch",
                                    className="dark-tabs",
                                    children=[
                                        dcc.Tab(label="Pitch",     value="pitch",
                                                className="dark-tab",
                                                selected_className="dark-tab-selected"),
                                        dcc.Tab(label="Roll",      value="roll",
                                                className="dark-tab",
                                                selected_className="dark-tab-selected"),
                                        dcc.Tab(label="Altitude",  value="altitude",
                                                className="dark-tab",
                                                selected_className="dark-tab-selected"),
                                        dcc.Tab(label="Position",  value="position",
                                                className="dark-tab",
                                                selected_className="dark-tab-selected"),
                                        dcc.Tab(label="Battery",   value="battery",
                                                className="dark-tab",
                                                selected_className="dark-tab-selected"),
                                        dcc.Tab(label="Motors",    value="motors",
                                                className="dark-tab",
                                                selected_className="dark-tab-selected"),
                                        dcc.Tab(label="Vibration", value="vibration",
                                                className="dark-tab",
                                                selected_className="dark-tab-selected"),
                                    ],
                                ),
                                dcc.Loading(
                                    id="chart-loading",
                                    type="dot",
                                    color="#ffffff",
                                    children=dcc.Graph(
                                        id="main-chart",
                                        config={
                                            "displayModeBar": True,
                                            "scrollZoom": True,
                                            "modeBarButtonsToRemove": ["lasso2d", "select2d"],
                                            "toImageButtonOptions": {
                                                "format": "png",
                                                "width": 1600,
                                                "height": 900,
                                            },
                                        },
                                        className="main-graph",
                                    ),
                                ),
                            ]),
                        ],
                    ),
                ],
            ),
        ],
    )
