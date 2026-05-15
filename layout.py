"""
Dash application layout.
The layout function is called on each page request so the flight store
is always seeded with the current database contents.
"""
from dash import dcc, html
from database import load_flights, list_presets
from signal_catalog import CATALOG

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


def _seed_flights(db_flights: list[dict]) -> list[dict]:
    """Attach colors and display names to DB records (neither is stored in DB)."""
    result = []
    for i, f in enumerate(db_flights):
        f = dict(f)
        f["color"] = FLIGHT_COLORS[i % len(FLIGHT_COLORS)]
        f.setdefault("name", f["filename"].replace(".ulg", "").replace("_", " "))
        result.append(f)
    return result


def _signal_picker() -> html.Div:
    """Sidebar signal picker — shown only when the Custom tab is active."""
    groups = []
    for group in CATALOG:
        group_id = group["group"].lower().replace(" ", "-")
        options = [
            {"label": s["label"], "value": s["id"]}
            for s in group["signals"]
        ]
        groups.append(
            html.Div(className="signal-group", children=[
                html.Div(group["group"], className="signal-group-label"),
                dcc.Checklist(
                    id={"type": "signal-check", "group": group_id},
                    options=options,
                    value=[],
                    className="signal-checklist",
                ),
            ])
        )

    preset_options = [
        {"label": p["name"], "value": p["id"]} for p in list_presets()
    ]

    return html.Div(
        id="sidebar-signals-section",
        className="sidebar-section signals-section",
        style={"display": "none"},
        children=[
            # ── Preset load / save ────────────────────────────────────────
            html.Div(className="preset-section", children=[
                html.Div(
                    className="section-header",
                    children=[html.Span("PRESETS", className="section-label")],
                ),
                # Preset list (inline — no popup, no overflow issue)
                dcc.RadioItems(
                    id="preset-dropdown",
                    options=preset_options,
                    value=None,
                    className="radio-select preset-list",
                ),
                html.Button(
                    "Delete selected",
                    id="btn-delete-preset",
                    className="btn-tiny preset-delete-btn",
                    n_clicks=0,
                ),
                # Name input + save on one row
                html.Div(className="preset-save-row", children=[
                    dcc.Input(
                        id="preset-name-input",
                        type="text",
                        placeholder="Preset name...",
                        className="preset-name-input",
                        debounce=False,
                        value="",
                    ),
                    html.Button(
                        "Save",
                        id="btn-save-preset-confirm",
                        className="btn-tiny",
                        n_clicks=0,
                    ),
                ]),
            ]),

            html.Hr(className="sidebar-divider"),

            # ── Signal checklist ──────────────────────────────────────────
            html.Div(
                className="section-header",
                children=[
                    html.Span("SIGNALS", className="section-label"),
                    html.Div(className="section-actions", children=[
                        html.Button(
                            "Clear",
                            id="btn-signals-clear",
                            className="btn-tiny",
                            n_clicks=0,
                        ),
                    ]),
                ],
            ),
            html.Div(className="signal-catalog-scroll", children=groups),
        ],
    )


def create_layout():
    db_flights = load_flights()
    flights = _seed_flights(db_flights)
    selected = []

    return html.Div(
        id="root",
        children=[
            # ── Shared state stores ──
            dcc.Store(id="store-flights",  data=flights,  storage_type="memory"),
            dcc.Store(id="store-selected", data=selected, storage_type="memory"),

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

                            # ── Signal picker (shown only on Custom tab) ──
                            _signal_picker(),

                            # ── View controls (always visible) ──
                            html.Div(
                                id="sidebar-view-section",
                                className="sidebar-section",
                                children=[
                                    html.Div("VIEW", className="section-label"),
                                    html.Div(className="control-group", children=[
                                        html.Div("Flight Phase", className="control-label"),
                                        html.Button(
                                            "Full Flight",
                                            id="btn-phase-toggle",
                                            className="btn-phase",
                                            n_clicks=0,
                                        ),
                                        dcc.Store(id="phase-filter", data="full"),
                                    ]),
                                ],
                            ),
                        ],
                    ),

                    # ══════════════ MAIN PANEL ══════════════
                    html.Div(
                        className="main-panel",
                        children=[

                            # Insight cards row
                            html.Div(id="insight-cards", className="insight-row"),

                            # Tab bar
                            dcc.Tabs(
                                id="tabs",
                                value="pitch",
                                className="dark-tabs",
                                children=[
                                    dcc.Tab(label="Pitch",       value="pitch",
                                            className="dark-tab",
                                            selected_className="dark-tab-selected"),
                                    dcc.Tab(label="Roll",        value="roll",
                                            className="dark-tab",
                                            selected_className="dark-tab-selected"),
                                    dcc.Tab(label="Altitude",    value="altitude",
                                            className="dark-tab",
                                            selected_className="dark-tab-selected"),
                                    dcc.Tab(label="Position",    value="position",
                                            className="dark-tab",
                                            selected_className="dark-tab-selected"),
                                    dcc.Tab(label="Battery",     value="battery",
                                            className="dark-tab",
                                            selected_className="dark-tab-selected"),
                                    dcc.Tab(label="Motor",       value="motors",
                                            className="dark-tab",
                                            selected_className="dark-tab-selected"),
                                    dcc.Tab(label="Servos",      value="servos",
                                            className="dark-tab",
                                            selected_className="dark-tab-selected"),
                                    dcc.Tab(label="Vibration",   value="vibration",
                                            className="dark-tab",
                                            selected_className="dark-tab-selected"),
                                    dcc.Tab(label="Airspeed",    value="airspeed",
                                            className="dark-tab",
                                            selected_className="dark-tab-selected"),
                                    dcc.Tab(label="Temperature", value="temperature",
                                            className="dark-tab",
                                            selected_className="dark-tab-selected"),
                                    dcc.Tab(label="Radio",       value="radio",
                                            className="dark-tab",
                                            selected_className="dark-tab-selected"),
                                    dcc.Tab(label="Custom",      value="custom",
                                            className="dark-tab dark-tab-custom",
                                            selected_className="dark-tab-selected"),
                                ],
                            ),
                            dcc.Download(id="download-csv"),

                            # Toolbar
                            html.Div(className="chart-toolbar", children=[
                                html.Button(
                                    "Export CSV",
                                    id="btn-download-csv",
                                    className="btn-tiny",
                                    n_clicks=0,
                                ),
                            ]),

                            # Chart area
                            html.Div(className="chart-container", children=[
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
