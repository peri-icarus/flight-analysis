"""
Chart builders — each returns a Plotly Figure for the given tab.

Design principles
─────────────────
• Seamless: paper_bgcolor == plot_bgcolor == page background (#000).
  No visible "chart box" — the data floats on the canvas.
• Soft: primary trace is #c4c4c4 (~12:1 contrast), not #ffffff (~21:1).
  High-contrast data viz triggers eye fatigue on prolonged use.
• Minimal chrome: gridlines at #0e0e0e, axis labels at #323232.
  The eye finds the data first, then the scale.
• Dash differentiation: multiple flights get different line dash patterns
  in addition to different gray levels.
"""
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd


def _v(series) -> list:
    """Convert a pandas Series or numpy array to a plain Python list.

    Plotly 6.x encodes numpy arrays as binary (bdata) by default, which
    the version of plotly.js bundled with Dash 4 does not support.
    Passing plain Python lists forces standard JSON serialisation.
    """
    if hasattr(series, "tolist"):
        return series.tolist()
    return list(series)

# ── Palette ───────────────────────────────────────────────────────────────────

# Soft grays — multi-flight comparison (flight index → color)
FLIGHT_COLORS = [
    "#c4c4c4",
    "#686868",
    "#9e9e9e",
    "#484848",
    "#848484",
    "#363636",
    "#b0b0b0",
    "#585858",
]

FLIGHT_DASHES = [
    "solid", "dash", "dashdot", "dot", "longdash",
]

# Distinct series colors — used when multiple data series appear on one graph.
# Color = series type; dash pattern = flight index for multi-flight comparison.
SERIES_COLORS = [
    "#7aadca",   # slate blue   — estimated / primary
    "#ca9a56",   # warm amber   — setpoint / commanded
    "#76b876",   # sage green   — integral / derived
    "#9a76b8",   # muted purple — 4th series
    "#b87676",   # muted coral  — 5th series
]


def _line(i: int, width: float = 1.8) -> dict:
    return dict(
        color=FLIGHT_COLORS[i % len(FLIGHT_COLORS)],
        dash=FLIGHT_DASHES[i % len(FLIGHT_DASHES)],
        width=width,
    )


def _color(i: int) -> str:
    return FLIGHT_COLORS[i % len(FLIGHT_COLORS)]


def _series_line(series_i: int, flight_i: int = 0, width: float = 1.6) -> dict:
    """Color = data series type; dash = flight index for multi-flight."""
    return dict(
        color=SERIES_COLORS[series_i % len(SERIES_COLORS)],
        dash=FLIGHT_DASHES[flight_i % len(FLIGHT_DASHES)],
        width=width,
    )


def _fmt_t(secs: float) -> str:
    """Format seconds as H:MM:SS (or M:SS if under an hour)."""
    secs = int(secs)
    h, rem = divmod(abs(secs), 3600)
    m, s   = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _time_ticks(t_vals: np.ndarray) -> dict:
    """Return tickmode/tickvals/ticktext for a formatted time x-axis."""
    if len(t_vals) == 0:
        return {}
    max_t = float(t_vals.max())
    for interval in [10, 30, 60, 120, 300, 600, 1200, 1800, 3600]:
        if max_t / interval <= 10:
            break
    vals  = list(range(0, int(max_t) + interval, interval))
    texts = [_fmt_t(v) for v in vals]
    return dict(tickmode="array", tickvals=vals, ticktext=texts)


PX_PER_ROW = 280   # pixel height per subplot row for multi-row figures


def _fig_height(n_rows: int) -> int | None:
    """Return an explicit height for multi-row figures; None lets CSS fill the container."""
    return None if n_rows <= 1 else n_rows * PX_PER_ROW


# ── Chart theme ───────────────────────────────────────────────────────────────

THEME = dict(
    paper_bgcolor="#000000",
    plot_bgcolor="#000000",      # matches page bg → seamless, no chart "box"
    font=dict(
        color="#909090",
        family="'Inter', system-ui, -apple-system, sans-serif",
        size=11,
    ),
    title_font=dict(
        color="#b0b0b0",
        size=11,
        family="'Inter', system-ui, sans-serif",
    ),
    xaxis=dict(
        gridcolor="#1c1c1c",
        zerolinecolor="#2a2a2a",
        linecolor="#2a2a2a",
        tickfont=dict(color="#909090", family="'JetBrains Mono', monospace", size=10),
        title_font=dict(color="#a0a0a0"),
        showspikes=True,
        spikesnap="cursor",
        spikemode="across",
        spikethickness=1,
        spikecolor="#606060",
    ),
    yaxis=dict(
        gridcolor="#1c1c1c",
        zerolinecolor="#2a2a2a",
        linecolor="#2a2a2a",
        tickfont=dict(color="#909090", family="'JetBrains Mono', monospace", size=10),
        title_font=dict(color="#a0a0a0"),
    ),
    legend=dict(
        bgcolor="rgba(0,0,0,0)",
        bordercolor="#2a2a2a",
        borderwidth=1,
        font=dict(color="#909090", size=11),
    ),
    margin=dict(l=56, r=16, t=44, b=44),
    hovermode="x unified",
    hoverlabel=dict(
        bgcolor="#0d0d0d",
        bordercolor="#2a2a2a",
        font=dict(color="#c0c0c0", family="'JetBrains Mono', monospace", size=11),
    ),
)


def _apply_theme(fig: go.Figure, title: str = "", n_rows: int = 1) -> go.Figure:
    h = _fig_height(n_rows)
    # Multi-row: fixed pixel height so the chart scrolls inside #chart-loading.
    # Single-row: autosize=True so Plotly fills the CSS-defined container height
    # on first render without any JS relayout call (which was covering the tab bar).
    extra = {"height": h, "autosize": False} if h is not None else {}
    fig.update_layout(
        **THEME,
        title=dict(text=title, font=THEME["title_font"], x=0.01, xanchor="left"),
        **extra,
    )
    for ax in (a for a in dir(fig.layout) if a.startswith("xaxis") or a.startswith("yaxis")):
        prefix = "xaxis" if ax.startswith("x") else "yaxis"
        fig.update_layout(**{ax: THEME[prefix]})
    # Subplot annotation titles — keep them dim and small
    fig.update_annotations(
        font=dict(color="#808080", size=10, family="'Inter', system-ui, sans-serif")
    )
    return fig


def _empty(message: str = "No flight data selected") -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(
        text=message,
        x=0.5, y=0.5, xref="paper", yref="paper",
        showarrow=False,
        font=dict(color="#606060", size=15, family="'Inter', system-ui, sans-serif"),
    )
    return _apply_theme(fig)


# ── Pitch — estimated vs setpoint ────────────────────────────────────────────

def _rolling_rms(series: pd.Series, t_s: pd.Series, window_s: float = 1.0) -> pd.Series:
    dt  = float(t_s.iloc[-1] - t_s.iloc[0]) / max(len(t_s) - 1, 1)
    win = max(2, int(window_s / dt)) if dt > 0 else 50
    return np.sqrt((series ** 2).rolling(window=win, center=True, min_periods=1).mean())


def attitude(flights_data: list[tuple[dict, pd.DataFrame | None]]) -> go.Figure:
    valid = [(f, df) for f, df in flights_data if df is not None and not df.empty]
    if not valid:
        return _empty()

    n      = len(valid)
    rows   = n * 2
    titles = []
    for f, _ in valid:
        titles += [f["name"], "RMS Error"]

    fig = make_subplots(
        rows=rows, cols=1, shared_xaxes=False,
        subplot_titles=titles,
        row_heights=[0.7, 0.3] * n,
        vertical_spacing=min(0.12, max(0.06, 0.25 / rows)),
    )

    added_labels: set[str] = set()
    all_t = []

    for fi, (flight, df) in enumerate(valid):
        name    = flight["name"]
        main_r  = fi * 2 + 1
        err_r   = fi * 2 + 2
        t_fmt   = [_fmt_t(t) for t in df["t_s"]]

        if "pitch_deg" in df.columns:
            label = "Estimated"
            fig.add_trace(go.Scatter(
                x=_v(df["t_s"]), y=_v(df["pitch_deg"]),
                name=label, legendgroup=label,
                showlegend=(label not in added_labels),
                line=_series_line(0), customdata=t_fmt,
                hovertemplate=f"<b>{name}</b> est  %{{y:.1f}}°  <i>%{{customdata}}</i><extra></extra>",
            ), row=main_r, col=1)
            added_labels.add(label)

        if "pitch_setpoint_deg" in df.columns:
            label = "Setpoint"
            fig.add_trace(go.Scatter(
                x=_v(df["t_s"]), y=_v(df["pitch_setpoint_deg"]),
                name=label, legendgroup=label,
                showlegend=(label not in added_labels),
                line=_series_line(1), customdata=t_fmt,
                hovertemplate=f"<b>{name}</b> sp  %{{y:.1f}}°  <i>%{{customdata}}</i><extra></extra>",
            ), row=main_r, col=1)
            added_labels.add(label)

        if "pitch_deg" in df.columns and "pitch_setpoint_deg" in df.columns:
            err = df["pitch_deg"] - df["pitch_setpoint_deg"]
            rms = _rolling_rms(err, df["t_s"])
            label = "RMS Error"
            fig.add_trace(go.Scatter(
                x=_v(df["t_s"]), y=_v(rms),
                name=label, legendgroup=label,
                showlegend=(label not in added_labels),
                line=_series_line(2), customdata=t_fmt,
                hovertemplate=f"<b>{name}</b> RMS  %{{y:.2f}}°  <i>%{{customdata}}</i><extra></extra>",
            ), row=err_r, col=1)
            added_labels.add(label)
            fig.update_yaxes(title_text="° RMS", row=err_r, col=1)

        fig.update_yaxes(title_text="°", row=main_r, col=1)
        all_t.extend(df["t_s"].tolist())

    _apply_theme(fig, "Pitch Angle", n_rows=rows)
    fig.update_xaxes(title_text="Time", **_time_ticks(np.array(all_t)))
    return fig


# ── Roll rate — estimated, setpoint, integral ─────────────────────────────────

def roll_rate(flights_data: list[tuple[dict, pd.DataFrame | None]]) -> go.Figure:
    valid = [(f, df) for f, df in flights_data if df is not None and not df.empty]
    if not valid:
        return _empty()

    series = [
        ("roll_rate_deg_s",    "Rate Est",      0),
        ("roll_setpoint_deg_s","Rate Setpoint", 1),
        ("roll_integ_x100",    "Integ ×100",    2),
    ]

    n      = len(valid)
    rows   = n * 2
    titles = []
    for f, _ in valid:
        titles += [f["name"], "RMS Error"]

    fig = make_subplots(
        rows=rows, cols=1, shared_xaxes=False,
        subplot_titles=titles,
        row_heights=[0.7, 0.3] * n,
        vertical_spacing=min(0.12, max(0.06, 0.25 / rows)),
    )

    added_labels: set[str] = set()
    all_t = []

    for fi, (flight, df) in enumerate(valid):
        name   = flight["name"]
        main_r = fi * 2 + 1
        err_r  = fi * 2 + 2
        t_fmt  = [_fmt_t(t) for t in df["t_s"]]

        for col, label, si in series:
            if col not in df.columns:
                continue
            fig.add_trace(go.Scatter(
                x=_v(df["t_s"]), y=_v(df[col]),
                name=label, legendgroup=label,
                showlegend=(label not in added_labels),
                line=_series_line(si), customdata=t_fmt,
                hovertemplate=f"<b>{name}</b> {label}  %{{y:.2f}}  <i>%{{customdata}}</i><extra></extra>",
            ), row=main_r, col=1)
            added_labels.add(label)

        if "roll_rate_deg_s" in df.columns and "roll_setpoint_deg_s" in df.columns:
            err = df["roll_rate_deg_s"] - df["roll_setpoint_deg_s"]
            rms = _rolling_rms(err, df["t_s"])
            label = "RMS Error"
            fig.add_trace(go.Scatter(
                x=_v(df["t_s"]), y=_v(rms),
                name=label, legendgroup=label,
                showlegend=(label not in added_labels),
                line=_series_line(3), customdata=t_fmt,
                hovertemplate=f"<b>{name}</b> RMS  %{{y:.2f}} °/s  <i>%{{customdata}}</i><extra></extra>",
            ), row=err_r, col=1)
            added_labels.add(label)
            fig.update_yaxes(title_text="°/s RMS", row=err_r, col=1)

        fig.update_yaxes(title_text="deg/s", row=main_r, col=1)
        all_t.extend(df["t_s"].tolist())

    _apply_theme(fig, "Roll Rate", n_rows=rows)
    fig.update_xaxes(title_text="Time", **_time_ticks(np.array(all_t)))
    return fig


# ── Altitude estimate — fused, baro, GPS, setpoint ───────────────────────────

def altitude_est(flights_data: list[tuple[dict, pd.DataFrame | None]]) -> go.Figure:
    valid = [(f, df) for f, df in flights_data if df is not None and not df.empty]
    if not valid:
        return _empty()

    series = [
        ("fused_alt_m", "Fused Est", 0),
        ("baro_alt_m",  "Baro",      1),
        ("gps_alt_m",   "GPS (MSL)", 2),
    ]

    n = len(valid)
    fig = make_subplots(rows=n, cols=1, shared_xaxes=False,
                        subplot_titles=[f["name"] for f, _ in valid],
                        vertical_spacing=min(0.18, max(0.12, 0.3 / n))) if n > 1 else go.Figure()

    added_labels: set[str] = set()
    all_t = []

    for row, (flight, df) in enumerate(valid, 1):
        name  = flight["name"]
        t_fmt = [_fmt_t(t) for t in df["t_s"]]
        kw    = dict(row=row, col=1) if n > 1 else {}
        for col, label, si in series:
            if col not in df.columns:
                continue
            fig.add_trace(go.Scatter(
                x=_v(df["t_s"]), y=_v(df[col]),
                name=label, legendgroup=label,
                showlegend=(label not in added_labels),
                line=_series_line(si), customdata=t_fmt,
                hovertemplate=f"<b>{name}</b> {label}  %{{y:.1f}} m  <i>%{{customdata}}</i><extra></extra>",
            ), **kw)
            added_labels.add(label)
        all_t.extend(df["t_s"].tolist())

    _apply_theme(fig, "Altitude Estimate", n_rows=n)
    fig.update_xaxes(title_text="Time", **_time_ticks(np.array(all_t)))
    fig.update_yaxes(title_text="m (AGL)")
    return fig


# ── Motor RPM ─────────────────────────────────────────────────────────────────

def motor_rpm(flights_data: list[tuple[dict, pd.DataFrame | None]]) -> go.Figure:
    motor_palette = [
        "#7aadca", "#ca9a56", "#76b876", "#9a76b8",
        "#b87676", "#76b8b8", "#b8b876", "#b876b8",
    ]

    valid = [(f, df) for f, df in flights_data if df is not None and not df.empty]
    if not valid:
        return _empty()

    n = len(valid)

    if n == 1:
        flight, df = valid[0]
        rpm_cols = sorted([c for c in df.columns if c.startswith("rpm_") and df[c].abs().max() > 0])
        if not rpm_cols:
            return _empty("No ESC RPM data in this log — requires ESC telemetry (DSHOT)")

        fig = go.Figure()
        t_fmt = [_fmt_t(t) for t in df["t_s"]]
        win = max(5, len(df) // 200)   # smooth ~0.5% of samples
        for j, col in enumerate(rpm_cols):
            motor_num = col.split("_")[1]
            smoothed = df[col].rolling(window=win, center=True, min_periods=1).mean()
            fig.add_trace(go.Scatter(
                x=_v(df["t_s"]), y=_v(smoothed),
                name=f"Motor {motor_num}",
                line=dict(color=motor_palette[j % len(motor_palette)], width=2.0),
                customdata=t_fmt,
                hovertemplate=f"Motor {motor_num}  %{{y:,.0f}} RPM  <i>%{{customdata}}</i><extra></extra>",
            ))
        _apply_theme(fig, f"Motor RPM — {flight['name']}", n_rows=1)
        fig.update_xaxes(title_text="Time", **_time_ticks(df["t_s"].values))
        fig.update_yaxes(title_text="RPM", rangemode="tozero",
                         tickformat=",d", nticks=6)
        return fig

    # Multi-flight: one subplot per flight, all motors overlaid for comparison
    fig = make_subplots(
        rows=n, cols=1, shared_xaxes=False,
        subplot_titles=[f["name"] for f, _ in valid],
        vertical_spacing=min(0.15, max(0.08, 0.25 / n)),
    )
    all_t = []
    added_motors: set[str] = set()
    for row, (flight, df) in enumerate(valid, 1):
        rpm_cols = sorted([c for c in df.columns if c.startswith("rpm_") and df[c].abs().max() > 0])
        if not rpm_cols:
            continue
        t_fmt = [_fmt_t(t) for t in df["t_s"]]
        for j, col in enumerate(rpm_cols):
            motor_num = col.split("_")[1]
            label = f"Motor {motor_num}"
            fig.add_trace(go.Scatter(
                x=_v(df["t_s"]), y=_v(df[col]),
                name=label, legendgroup=label,
                showlegend=(label not in added_motors),
                line=dict(color=motor_palette[j % len(motor_palette)], width=1.8),
                customdata=t_fmt,
                hovertemplate=f"<b>{flight['name']}</b>  {label}  %{{y:,.0f}} RPM  <i>%{{customdata}}</i><extra></extra>",
            ), row=row, col=1)
            added_motors.add(label)
        all_t.extend(df["t_s"].tolist())

    _apply_theme(fig, "Motor RPM", n_rows=n)
    fig.update_xaxes(title_text="Time")
    fig.update_yaxes(title_text="RPM")
    if all_t:
        fig.update_xaxes(**_time_ticks(np.array(all_t)))
    return fig


# ── Position / GPS map ────────────────────────────────────────────────────────

def position(flights_data: list[tuple[dict, pd.DataFrame | None]]) -> go.Figure:
    import math
    valid = [(f, df) for f, df in flights_data if df is not None and not df.empty]
    if not valid:
        return _empty()

    has_gps = any("lat" in df.columns for _, df in valid)
    if not has_gps:
        return _empty("GPS data not available in this log")

    # Marker colours — consistent across all flights
    CLR_START   = "#76b876"   # sage green
    CLR_RELEASE = "#ca9a56"   # amber
    CLR_LAND    = "#b87676"   # coral

    fig = go.Figure()
    all_lats, all_lons = [], []

    for i, (flight, df) in enumerate(valid):
        if "lat" not in df.columns:
            continue
        all_lats.extend(df["lat"].tolist())
        all_lons.extend(df["lon"].tolist())
        step  = max(1, len(df) // 10000)
        df_s  = df.iloc[::step]
        color = _color(i)
        first = i == 0   # only first flight contributes legend entries for markers

        # Route line — customdata carries [formatted_time, alt] for hover
        t_fmt   = [_fmt_t(t) for t in df_s["t_s"]] if "t_s" in df_s.columns else [""] * len(df_s)
        alt_arr = df_s["alt"].values if "alt" in df_s.columns else np.zeros(len(df_s))
        custom  = [[t, float(a)] for t, a in zip(t_fmt, alt_arr)]
        hover = (
            f"<b>{flight['name']}</b><br>"
            "%{customdata[0]}<br>"
            "Alt: %{customdata[1]:.0f} m<extra></extra>"
        )
        fig.add_trace(go.Scattermapbox(
            lat=_v(df_s["lat"]), lon=_v(df_s["lon"]),
            mode="lines+markers",
            marker=dict(size=3, color=color, opacity=0.7),
            line=dict(color=color, width=2),
            name=flight["name"],
            customdata=custom,
            hovertemplate=hover,
        ))

        # ── Start marker ──────────────────────────────────────────────────────
        start_lat = float(df["lat"].iloc[0])
        start_lon = float(df["lon"].iloc[0])
        fig.add_trace(go.Scattermapbox(
            lat=[start_lat], lon=[start_lon],
            mode="markers+text",
            marker=dict(size=14, color=CLR_START),
            text=["Start"],
            textposition="top right",
            textfont=dict(color=CLR_START, size=11),
            name="Start",
            legendgroup="start",
            showlegend=first,
            hovertemplate=(
                f"<b>{flight['name']} — Start</b><br>"
                f"Lat: {start_lat:.6f}°<br>Lon: {start_lon:.6f}°<extra></extra>"
            ),
        ))

        # ── Release marker — highest altitude point (balloon release) ─────────
        if "alt" in df.columns:
            rel_idx = int(df["alt"].idxmax())
        else:
            rel_idx = len(df) // 2
        rel_lat = float(df["lat"].iloc[rel_idx])
        rel_lon = float(df["lon"].iloc[rel_idx])
        rel_alt = float(df["alt"].iloc[rel_idx]) if "alt" in df.columns else 0
        fig.add_trace(go.Scattermapbox(
            lat=[rel_lat], lon=[rel_lon],
            mode="markers+text",
            marker=dict(size=14, color=CLR_RELEASE),
            text=["Release"],
            textposition="top right",
            textfont=dict(color=CLR_RELEASE, size=11),
            name="Release",
            legendgroup="release",
            showlegend=first,
            hovertemplate=(
                f"<b>{flight['name']} — Release</b><br>"
                f"Alt: {rel_alt:.0f} m<br>"
                f"Lat: {rel_lat:.6f}°<br>Lon: {rel_lon:.6f}°<extra></extra>"
            ),
        ))

        # ── Landing marker ────────────────────────────────────────────────────
        land_lat = float(df["lat"].iloc[-1])
        land_lon = float(df["lon"].iloc[-1])
        fig.add_trace(go.Scattermapbox(
            lat=[land_lat], lon=[land_lon],
            mode="markers+text",
            marker=dict(size=14, color=CLR_LAND),
            text=["Landing"],
            textposition="top right",
            textfont=dict(color=CLR_LAND, size=11),
            name="Landing",
            legendgroup="landing",
            showlegend=first,
            hovertemplate=(
                f"<b>{flight['name']} — Landing</b><br>"
                f"Lat: {land_lat:.6f}°<br>Lon: {land_lon:.6f}°<extra></extra>"
            ),
        ))

    # Fit map to full extent of all tracks with padding
    lat_arr = np.array(all_lats)
    lon_arr = np.array(all_lons)
    lat_min, lat_max = float(lat_arr.min()), float(lat_arr.max())
    lon_min, lon_max = float(lon_arr.min()), float(lon_arr.max())

    lat_pad = max((lat_max - lat_min) * 0.08, 0.001)
    lon_pad = max((lon_max - lon_min) * 0.08, 0.001)
    center_lat = (lat_min + lat_max) / 2
    center_lon = (lon_min + lon_max) / 2
    lat_zoom = math.log2(180 / (lat_max - lat_min + 2 * lat_pad))
    lon_zoom = math.log2(360 / (lon_max - lon_min + 2 * lon_pad))
    zoom = max(2.0, min(17.0, min(lat_zoom, lon_zoom) - 0.3))

    fig.update_layout(
        mapbox=dict(
            style="carto-darkmatter",
            center=dict(lat=center_lat, lon=center_lon),
            zoom=zoom,
        ),
        margin=dict(l=0, r=0, t=28, b=0),
        paper_bgcolor="#000000",
        font=dict(color="#909090", family="'Inter', system-ui, sans-serif"),
        hoverlabel=THEME["hoverlabel"],
        legend=dict(
            bgcolor="rgba(0,0,0,0.6)", bordercolor="#2a2a2a", borderwidth=1,
            font=dict(color="#909090"),
        ),
        title=dict(
            text="GPS Track",
            font=dict(color="#b0b0b0", size=11, family="'Inter', system-ui, sans-serif"),
            x=0.01, xanchor="left",
        ),
    )
    return fig


# ── Battery ───────────────────────────────────────────────────────────────────

def battery(flights_data: list[tuple[dict, pd.DataFrame | None]]) -> go.Figure:
    valid = [(f, df) for f, df in flights_data if df is not None and not df.empty]
    if not valid:
        return _empty()

    has_current   = any("current_a"     in df.columns for _, df in valid)
    has_remaining = any("remaining_pct" in df.columns for _, df in valid)

    metrics_per_flight = 1 + int(has_current) + int(has_remaining)
    n = len(valid)
    total_rows = n * metrics_per_flight

    titles = []
    for flight, _ in valid:
        titles.append(f"{flight['name']} — Voltage (V)")
        if has_current:   titles.append(f"{flight['name']} — Current (A)")
        if has_remaining: titles.append(f"{flight['name']} — Remaining (%)")

    fig = make_subplots(
        rows=total_rows, cols=1, shared_xaxes=False,
        row_heights=[1 / total_rows] * total_rows,
        vertical_spacing=min(0.15, max(0.10, 0.25 / total_rows)),
        subplot_titles=titles,
    )

    all_t = []
    for fi, (flight, df) in enumerate(valid):
        name   = flight["name"]
        color  = _color(0)   # same series color — flight identified by subplot title
        ln     = dict(color=color, width=1.8)
        base   = fi * metrics_per_flight
        t_fmt  = [_fmt_t(t) for t in df["t_s"]]
        all_t.extend(df["t_s"].tolist())

        if "voltage_v" in df.columns:
            fig.add_trace(go.Scatter(
                x=_v(df["t_s"]), y=_v(df["voltage_v"]),
                name="Voltage", legendgroup="voltage",
                showlegend=(fi == 0),
                line=ln, customdata=t_fmt,
                hovertemplate=f"<b>{name}</b>  %{{y:.2f}} V  <i>%{{customdata}}</i><extra></extra>",
            ), row=base + 1, col=1)

        if has_current:
            if "current_a" in df.columns:
                fig.add_trace(go.Scatter(
                    x=_v(df["t_s"]), y=_v(df["current_a"]),
                    name="Current", legendgroup="current",
                    showlegend=(fi == 0),
                    line=dict(color=SERIES_COLORS[1], width=1.8), customdata=t_fmt,
                    hovertemplate=f"<b>{name}</b>  %{{y:.1f}} A  <i>%{{customdata}}</i><extra></extra>",
                ), row=base + 2, col=1)

        if has_remaining:
            if "remaining_pct" in df.columns:
                c = SERIES_COLORS[2]
                fig.add_trace(go.Scatter(
                    x=_v(df["t_s"]), y=_v(df["remaining_pct"]),
                    name="Remaining", legendgroup="remaining",
                    showlegend=(fi == 0),
                    line=dict(color=c, width=1.8),
                    fill="tozeroy",
                    fillcolor=f"rgba({int(c[1:3],16)},{int(c[3:5],16)},{int(c[5:7],16)},0.06)",
                    customdata=t_fmt,
                    hovertemplate=f"<b>{name}</b>  %{{y:.0f}}%  <i>%{{customdata}}</i><extra></extra>",
                ), row=base + metrics_per_flight, col=1)

    _apply_theme(fig, "Battery", n_rows=total_rows)
    fig.update_xaxes(title_text="Time", row=total_rows, col=1,
                     **_time_ticks(np.array(all_t)))
    return fig


# ── Vibration ─────────────────────────────────────────────────────────────────

def servos(flights_data: list[tuple[dict, pd.DataFrame | None]]) -> go.Figure:
    valid = [(f, df) for f, df in flights_data if df is not None and not df.empty]
    if not valid:
        return _empty()

    servo_palette = ["#7aadca", "#ca9a56", "#76b876", "#9a76b8",
                     "#b87676", "#76b8b8", "#b8b876", "#b876b8"]

    n = len(valid)
    # 3 rows per flight: positions, current, voltage
    rows  = n * 3
    titles = []
    for f, _ in valid:
        titles += [f"{f['name']} — Servo Position (−1 → +1)",
                   f"{f['name']} — Rail Current (A)",
                   f"{f['name']} — Rail Voltage (V)"]

    fig = make_subplots(
        rows=rows, cols=1, shared_xaxes=False,
        subplot_titles=titles,
        row_heights=[0.5, 0.3, 0.2] * n,
        vertical_spacing=min(0.10, max(0.05, 0.2 / rows)),
    )

    added_servo_labels: set[str] = set()
    all_t = []

    for fi, (flight, df) in enumerate(valid):
        name     = flight["name"]
        pos_row  = fi * 3 + 1
        cur_row  = fi * 3 + 2
        volt_row = fi * 3 + 3
        t_fmt    = [_fmt_t(t) for t in df["t_s"]]

        srv_cols = sorted([c for c in df.columns if c.startswith("servo_")])
        for j, col in enumerate(srv_cols):
            label = f"Servo {col.split('_')[1]}"
            fig.add_trace(go.Scatter(
                x=_v(df["t_s"]), y=_v(df[col]),
                name=label, legendgroup=label,
                showlegend=(label not in added_servo_labels),
                line=dict(color=servo_palette[j % len(servo_palette)], width=1.6),
                customdata=t_fmt,
                hovertemplate=f"<b>{name}</b> {label}  %{{y:.3f}}  <i>%{{customdata}}</i><extra></extra>",
            ), row=pos_row, col=1)
            added_servo_labels.add(label)
        fig.update_yaxes(title_text="deflection", range=[-1.1, 1.1],
                         zeroline=True, zerolinecolor="#1a1a1a",
                         row=pos_row, col=1)

        if "rail_current_a" in df.columns:
            fig.add_trace(go.Scatter(
                x=_v(df["t_s"]), y=_v(df["rail_current_a"]),
                name="Rail Current", legendgroup="rail_current",
                showlegend=(fi == 0),
                line=dict(color=SERIES_COLORS[4], width=1.8),
                fill="tozeroy",
                fillcolor=f"rgba({int(SERIES_COLORS[4][1:3],16)},"
                          f"{int(SERIES_COLORS[4][3:5],16)},"
                          f"{int(SERIES_COLORS[4][5:7],16)},0.08)",
                customdata=t_fmt,
                hovertemplate=f"<b>{name}</b>  %{{y:.2f}} A  <i>%{{customdata}}</i><extra></extra>",
            ), row=cur_row, col=1)
            fig.update_yaxes(title_text="A", rangemode="tozero", row=cur_row, col=1)

        if "rail_voltage_v" in df.columns:
            fig.add_trace(go.Scatter(
                x=_v(df["t_s"]), y=_v(df["rail_voltage_v"]),
                name="Rail Voltage", legendgroup="rail_voltage",
                showlegend=(fi == 0),
                line=dict(color=SERIES_COLORS[0], width=1.8),
                customdata=t_fmt,
                hovertemplate=f"<b>{name}</b>  %{{y:.2f}} V  <i>%{{customdata}}</i><extra></extra>",
            ), row=volt_row, col=1)
            fig.update_yaxes(title_text="V", row=volt_row, col=1)

        all_t.extend(df["t_s"].tolist())

    _apply_theme(fig, "Servos — Rail: Ch3", n_rows=rows)
    fig.update_xaxes(title_text="Time", **_time_ticks(np.array(all_t)))
    return fig


def airspeed(flights_data: list[tuple[dict, pd.DataFrame | None]]) -> go.Figure:
    valid = [(f, df) for f, df in flights_data if df is not None and not df.empty]
    if not valid:
        return _empty()

    n = len(valid)
    fig = make_subplots(rows=n, cols=1, shared_xaxes=False,
                        subplot_titles=[f["name"] for f, _ in valid],
                        vertical_spacing=min(0.18, max(0.12, 0.3 / n))) if n > 1 else go.Figure()

    added_labels: set[str] = set()
    all_t = []

    for row, (flight, df) in enumerate(valid, 1):
        name  = flight["name"]
        t_fmt = [_fmt_t(t) for t in df["t_s"]]
        kw    = dict(row=row, col=1) if n > 1 else {}

        for col, label, si in [("ias_ms", "IAS", 0), ("tas_ms", "TAS", 1)]:
            if col not in df.columns:
                continue
            fig.add_trace(go.Scatter(
                x=_v(df["t_s"]), y=_v(df[col]),
                name=label, legendgroup=label,
                showlegend=(label not in added_labels),
                line=_series_line(si), customdata=t_fmt,
                hovertemplate=f"<b>{name}</b> {label}  %{{y:.1f}} m/s  <i>%{{customdata}}</i><extra></extra>",
            ), **kw)
            added_labels.add(label)

        all_t.extend(df["t_s"].tolist())

    _apply_theme(fig, "Airspeed", n_rows=n)
    fig.update_xaxes(title_text="Time", **_time_ticks(np.array(all_t)))
    fig.update_yaxes(title_text="m/s")
    return fig


def temperature(flights_data: list[tuple[dict, pd.DataFrame | None]]) -> go.Figure:
    TEMP_PALETTE = {
        "motor_coil_temp_c": ("#b87676", "Motor Coil"),
        "motor_ctrl_temp_c": ("#ca9a56", "Motor Controller"),
        "fc_temp_c":         ("#7aadca", "Flight Computer"),
        "power_temp_c":      ("#9a76b8", "Power Module"),
        "pitot_temp_c":      ("#76b8b8", "Pitot/Airspeed"),
        "radio_temp_c":      ("#76b876", "Radio"),
        "payload_temp_c":    ("#b8b876", "Payload"),
    }

    valid = [(f, df) for f, df in flights_data if df is not None and not df.empty]
    if not valid:
        return _empty()

    n = len(valid)
    fig = make_subplots(rows=n, cols=1, shared_xaxes=False,
                        subplot_titles=[f["name"] for f, _ in valid],
                        vertical_spacing=min(0.18, max(0.12, 0.3 / n))) if n > 1 else go.Figure()

    added_labels: set[str] = set()
    all_t = []

    for row, (flight, df) in enumerate(valid, 1):
        name  = flight["name"]
        t_fmt = [_fmt_t(t) for t in df["t_s"]]
        kw    = dict(row=row, col=1) if n > 1 else {}

        for col, (color, label) in TEMP_PALETTE.items():
            if col not in df.columns:
                continue
            fig.add_trace(go.Scatter(
                x=_v(df["t_s"]), y=_v(df[col]),
                name=label, legendgroup=label,
                showlegend=(label not in added_labels),
                line=dict(color=color, width=1.8), customdata=t_fmt,
                hovertemplate=f"<b>{name}</b> {label}  %{{y:.1f}}°C  <i>%{{customdata}}</i><extra></extra>",
            ), **kw)
            added_labels.add(label)

        all_t.extend(df["t_s"].tolist())

    _apply_theme(fig, "Temperature", n_rows=n)
    fig.update_xaxes(title_text="Time", **_time_ticks(np.array(all_t)))
    fig.update_yaxes(title_text="°C")
    return fig


def radio(flights_data: list[tuple[dict, pd.DataFrame | None]]) -> go.Figure:
    valid = [(f, df) for f, df in flights_data if df is not None and not df.empty]
    if not valid:
        return _empty()

    n = len(valid)
    rows = n * 2
    titles = []
    for f, _ in valid:
        titles += [f"{f['name']} — SNR (dB)", f"{f['name']} — RSSI per Antenna (dBm)"]

    fig = make_subplots(
        rows=rows, cols=1, shared_xaxes=False,
        subplot_titles=titles,
        row_heights=[0.5, 0.5] * n,
        vertical_spacing=min(0.12, max(0.06, 0.25 / rows)),
    )

    ant_colors = ["#7aadca", "#ca9a56", "#76b876", "#9a76b8"]
    added_labels: set[str] = set()
    all_t = []

    for fi, (flight, df) in enumerate(valid):
        name    = flight["name"]
        snr_row = fi * 2 + 1
        ant_row = fi * 2 + 2
        t_fmt   = [_fmt_t(t) for t in df["t_s"]]

        if "snr_db" in df.columns:
            label = "SNR"
            fig.add_trace(go.Scatter(
                x=_v(df["t_s"]), y=_v(df["snr_db"]),
                name=label, legendgroup=label,
                showlegend=(label not in added_labels),
                line=_series_line(0), customdata=t_fmt,
                hovertemplate=f"<b>{name}</b> SNR  %{{y:.1f}} dB  <i>%{{customdata}}</i><extra></extra>",
            ), row=snr_row, col=1)
            added_labels.add(label)
            fig.update_yaxes(title_text="dB", row=snr_row, col=1)

        ant_cols = [c for c in df.columns if c.startswith("ant") and c.endswith("rssi_dbm")]
        for j, col in enumerate(sorted(ant_cols)):
            ant_num = col[3]
            label = f"Ant {ant_num}"
            fig.add_trace(go.Scatter(
                x=_v(df["t_s"]), y=_v(df[col]),
                name=label, legendgroup=label,
                showlegend=(label not in added_labels),
                line=dict(color=ant_colors[j % len(ant_colors)], width=1.6), customdata=t_fmt,
                hovertemplate=f"<b>{name}</b> {label}  %{{y:.1f}} dBm  <i>%{{customdata}}</i><extra></extra>",
            ), row=ant_row, col=1)
            added_labels.add(label)

        fig.update_yaxes(title_text="dBm", row=ant_row, col=1)
        all_t.extend(df["t_s"].tolist())

    _apply_theme(fig, "Radio Link — Silvus", n_rows=rows)
    fig.update_xaxes(title_text="Time", **_time_ticks(np.array(all_t)))
    return fig


def vibration(flights_data: list[tuple[dict, pd.DataFrame | None]]) -> go.Figure:
    valid = [(f, df) for f, df in flights_data if df is not None and not df.empty]
    if not valid:
        return _empty()

    n = len(valid)
    titles = []
    for flight, _ in valid:
        titles += [f"{flight['name']} — Accel Magnitude (m/s²)",
                   f"{flight['name']} — 1 s RMS Deviation from 1 g"]

    fig = make_subplots(
        rows=n * 2, cols=1, shared_xaxes=False,
        row_heights=[0.5] * (n * 2),
        vertical_spacing=min(0.15, max(0.10, 0.25 / (n * 2))),
        subplot_titles=titles,
    )

    all_t = []
    for fi, (flight, df) in enumerate(valid):
        name  = flight["name"]
        color = SERIES_COLORS[0]
        if "accel_mag" not in df.columns:
            continue

        step = max(1, len(df) // 5000)
        df_s = df.iloc[::step]
        t_fmt = [_fmt_t(t) for t in df_s["t_s"]]
        all_t.extend(df["t_s"].tolist())

        fig.add_trace(go.Scatter(
            x=_v(df_s["t_s"]), y=_v(df_s["accel_mag"]),
            name="Accel Mag", legendgroup="accel",
            showlegend=(fi == 0),
            line=dict(color=color, width=1.0),
            opacity=0.55, customdata=t_fmt,
            hovertemplate=f"<b>{name}</b>  %{{y:.2f}} m/s²  <i>%{{customdata}}</i><extra></extra>",
        ), row=fi * 2 + 1, col=1)

        dev = (df["accel_mag"] - 9.81) ** 2
        dt  = float(df["t_s"].iloc[-1] - df["t_s"].iloc[0]) / max(len(df), 1)
        win = max(1, int(1.0 / dt)) if dt > 0 else 50
        rms = np.sqrt(dev.rolling(window=win, center=True, min_periods=1).mean())
        t_fmt_rms = [_fmt_t(t) for t in df["t_s"].iloc[::step]]

        fig.add_trace(go.Scatter(
            x=_v(df["t_s"].iloc[::step]), y=_v(rms.iloc[::step]),
            name="RMS", legendgroup="rms",
            showlegend=(fi == 0),
            line=dict(color=SERIES_COLORS[1], width=2.0),
            customdata=t_fmt_rms,
            hovertemplate=f"<b>{name}</b>  RMS %{{y:.3f}} m/s²  <i>%{{customdata}}</i><extra></extra>",
        ), row=fi * 2 + 2, col=1)

    # Add RMS threshold lines on every RMS subplot row
    for fi in range(n):
        rms_row = fi * 2 + 2
        for rms_val, label in [(0.3, "LOW"), (1.0, "HIGH")]:
            fig.add_hline(
                y=rms_val, row=rms_row, col=1,
                line_dash="dot", line_color="#3a3a3a",
                annotation_text=label,
                annotation_font_color="#707070",
                annotation_font_size=9,
            )

    _apply_theme(fig, "Vibration", n_rows=n * 2)
    fig.update_yaxes(title_text="m/s²")
    fig.update_xaxes(title_text="Time", row=n * 2, col=1,
                     **_time_ticks(np.array(all_t)))
    return fig


# ── Custom multi-signal view ──────────────────────────────────────────────────

_CUSTOM_ROW_PX = 190   # pixels per signal row

# One distinctive color per signal row — first entry reserved for altitude
_CUSTOM_SIGNAL_COLORS = [
    "#7aadca",   # slate blue  — altitude (pinned row 0)
    "#c4c4c4",   # soft white
    "#ca9a56",   # warm amber
    "#76b876",   # sage green
    "#9a76b8",   # muted purple
    "#b87676",   # muted coral
    "#76b8b8",   # teal
    "#c4b44a",   # gold
    "#b876b8",   # mauve
    "#7ab8a0",   # seafoam
]

# Dash pattern per flight index — color distinguishes signal, dash distinguishes flight
_CUSTOM_FLIGHT_DASHES = ["solid", "dash", "dot", "dashdot", "longdash"]


def custom(signals_data: list[dict]) -> go.Figure:
    """
    Multi-subplot chart with one row per selected signal and a shared time axis.

    Color encodes the signal (so engineers immediately know which panel is which).
    Dash pattern encodes the flight (for multi-flight comparison).
    Spike lines across all subplots give a synchronized crosshair cursor.

    signals_data format:
        [{"sig": {"id", "label", "unit"}, "traces": [(flight_dict, t_arr, y_arr), ...]}, ...]
    """
    valid = [
        sd for sd in signals_data
        if any(t is not None for _, t, _ in sd["traces"])
    ]
    if not valid:
        return _empty("Select signals from the sidebar to build your custom view")

    n      = len(valid)
    height = max(480, n * _CUSTOM_ROW_PX)

    fig = make_subplots(
        rows=n, cols=1,
        shared_xaxes=True,
        vertical_spacing=max(0.012, min(0.035, 1.0 / n)),
    ) if n > 1 else go.Figure()

    all_t: list[float] = []

    # Build a stable flight-index map so dash assignment is consistent
    flight_ids: list[str] = []
    for sd in valid:
        for flight, t_arr, _ in sd["traces"]:
            if t_arr is not None and flight["id"] not in flight_ids:
                flight_ids.append(flight["id"])

    legend_shown: set[str] = set()   # (fid, row_i) key — one legend entry per flight

    for row_i, sd in enumerate(valid, 1):
        sig         = sd["sig"]
        sig_color   = _CUSTOM_SIGNAL_COLORS[row_i - 1 if row_i <= len(_CUSTOM_SIGNAL_COLORS) else -1]
        y_label     = f"{sig['label']}  ({sig['unit']})" if sig.get("unit") else sig["label"]
        kw          = dict(row=row_i, col=1) if n > 1 else {}

        for flight, t_arr, y_arr in sd["traces"]:
            if t_arr is None or y_arr is None:
                continue

            fid         = flight["id"]
            fname       = flight.get("name", flight.get("filename", fid))
            fi          = flight_ids.index(fid) if fid in flight_ids else 0
            dash        = _CUSTOM_FLIGHT_DASHES[fi % len(_CUSTOM_FLIGHT_DASHES)]
            # Multi-flight: slightly dim non-primary flights
            opacity     = 1.0 if fi == 0 else 0.72
            show_legend = fid not in legend_shown
            legend_name = fname if len(flight_ids) > 1 else sig["label"]

            t_fmt = [_fmt_t(float(t)) for t in t_arr]

            fig.add_trace(
                go.Scatter(
                    x=_v(t_arr),
                    y=_v(y_arr),
                    name=legend_name,
                    legendgroup=fid,
                    showlegend=show_legend,
                    opacity=opacity,
                    line=dict(color=sig_color, width=1.8, dash=dash),
                    customdata=t_fmt,
                    hovertemplate=(
                        f"<b>{fname}</b>  {sig['label']}  "
                        f"%{{y:.3g}} {sig.get('unit', '')}  "
                        f"<i>%{{customdata}}</i><extra></extra>"
                    ),
                ),
                **kw,
            )
            legend_shown.add(fid)
            all_t.extend(t_arr.tolist())

        # Y-axis: colored to match the trace
        axis_key = "yaxis" if row_i == 1 else f"yaxis{row_i}"
        fig.update_layout(**{
            axis_key: dict(
                title_text=y_label,
                title_font=dict(color=sig_color, size=10, family="'Inter', system-ui, sans-serif"),
                gridcolor="#1c1c1c",
                zerolinecolor="#2a2a2a",
                linecolor="#2a2a2a",
                tickfont=dict(color="#909090",
                              family="'JetBrains Mono', monospace", size=9),
            )
        })

    # ── Theme & axes ──────────────────────────────────────────────────────────
    tick_cfg      = _time_ticks(np.array(all_t)) if all_t else {}
    bottom_xaxis  = "xaxis" if n == 1 else f"xaxis{n}"

    _apply_theme(fig, n_rows=n)

    fig.update_layout(
        height=height,
        autosize=False,
        hovermode="x",
        legend=dict(
            orientation="h",
            yanchor="bottom", y=1.01,
            xanchor="left",   x=0,
            font=dict(color="#686868", size=11),
            bgcolor="rgba(0,0,0,0)",
        ),
        margin=dict(l=88, r=16, t=36, b=48),
    )

    # Bottom x-axis: time labels + spike
    fig.update_layout(**{
        bottom_xaxis: dict(
            title_text="Time",
            title_font=dict(color="#484848"),
            gridcolor="#0e0e0e",
            tickfont=dict(color="#323232",
                          family="'JetBrains Mono', monospace", size=10),
            showspikes=True, spikemode="across",
            spikesnap="cursor", spikethickness=1, spikecolor="#505050",
            **tick_cfg,
        )
    })

    # All upper x-axes: spike only, no labels
    for i in range(1, n):
        ax = "xaxis" if i == 1 else f"xaxis{i}"
        fig.update_layout(**{
            ax: dict(
                showticklabels=False,
                gridcolor="#0e0e0e",
                showspikes=True, spikemode="across",
                spikesnap="cursor", spikethickness=1, spikecolor="#505050",
            )
        })

    return fig
