"""
Signal processing utilities: smoothing, outlier removal, flight health scoring.
No scipy dependency — uses only pandas and numpy.
"""
import numpy as np
import pandas as pd


# ── Smoothing ─────────────────────────────────────────────────────────────────

def smooth(series: pd.Series, method: str, window: int) -> pd.Series:
    """Apply smoothing to a pandas Series."""
    if method == "none" or window <= 1:
        return series
    s = series.copy().astype(float)
    if method == "rolling":
        return s.rolling(window=window, center=True, min_periods=1).mean()
    if method == "ewma":
        return s.ewm(span=window, adjust=False).mean()
    if method == "median":
        return s.rolling(window=window, center=True, min_periods=1).median()
    return s


# ── Outlier removal ───────────────────────────────────────────────────────────

def remove_outliers(series: pd.Series, method: str, threshold: float) -> pd.Series:
    """Replace outlier values with NaN."""
    if method == "none":
        return series
    s = series.copy().astype(float)
    if method == "iqr":
        q1, q3 = s.quantile(0.25), s.quantile(0.75)
        iqr = q3 - q1
        s[(s < q1 - threshold * iqr) | (s > q3 + threshold * iqr)] = np.nan
    elif method == "zscore":
        std = s.std()
        if std > 0:
            s[((s - s.mean()) / std).abs() > threshold] = np.nan
    return s


def process_columns(df: pd.DataFrame, columns: list[str],
                    smooth_method: str, smooth_window: int,
                    outlier_method: str, outlier_threshold: float) -> pd.DataFrame:
    """Apply outlier removal then smoothing to listed columns."""
    df = df.copy()
    for col in columns:
        if col in df.columns:
            s = df[col].astype(float)
            s = remove_outliers(s, outlier_method, outlier_threshold)
            s = smooth(s, smooth_method, smooth_window)
            df[col] = s
    return df


# ── Flight health score ───────────────────────────────────────────────────────

def flight_score(insights: dict) -> tuple[int, dict]:
    """
    Compute a 0-100 health score from insight metrics.
    Returns (score, breakdown_dict) where breakdown shows points per category.
    """
    breakdown = {}

    # Battery health (0–35 pts)
    bat = 35.0
    drop = insights.get("voltage_drop_v", 0)
    bat -= min(25.0, drop * 6)          # penalise large voltage drop
    remaining = insights.get("min_remaining_pct", 100)
    if remaining < 15:
        bat -= (15 - remaining) * 0.8   # penalise deep discharge
    breakdown["Battery"] = max(0.0, bat)

    # Vibration (0–30 pts)
    vib = 30.0
    vrms = insights.get("vibration_rms", 0)
    if vrms > 0.3:
        vib -= min(30.0, (vrms - 0.3) * 18)
    breakdown["Vibration"] = max(0.0, vib)

    # GPS / position quality (0–20 pts)
    gps = 20.0 if "total_distance_m" in insights else 10.0
    breakdown["GPS"] = gps

    # Efficiency (0–15 pts)
    eff = 15.0
    energy = insights.get("energy_used_pct", 0)
    dur_min = insights.get("duration_s", 60) / 60
    if dur_min > 0:
        rate = energy / dur_min          # % per minute
        if rate > 6:
            eff -= min(15.0, (rate - 6) * 1.5)
    breakdown["Efficiency"] = max(0.0, eff)

    total = int(round(sum(breakdown.values())))
    return total, breakdown


# ── Formatting helpers ────────────────────────────────────────────────────────

def fmt_duration(seconds: float) -> str:
    s = int(seconds)
    if s < 3600:
        return f"{s // 60:02d}:{s % 60:02d}"
    return f"{s // 3600:d}:{(s % 3600) // 60:02d}:{s % 60:02d}"


def fmt_distance(metres: float) -> str:
    if metres >= 1000:
        return f"{metres / 1000:.1f} km"
    return f"{metres:.0f} m"


def score_color(score: int) -> str:
    if score >= 80:
        return "#10b981"   # green
    if score >= 55:
        return "#f59e0b"   # amber
    return "#ef4444"       # red
