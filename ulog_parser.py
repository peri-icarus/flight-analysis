"""
ULog parser — extracts key flight topics into normalised DataFrames
and computes per-flight insight metrics.
"""
import hashlib
import numpy as np
import pandas as pd
from pyulog import ULog

# Topics we try to extract (gracefully skip missing ones)
TOPICS = {
    "altitude":     ["vehicle_air_data", "vehicle_local_position", "vehicle_global_position"],
    "attitude":     ["vehicle_attitude", "vehicle_attitude_setpoint"],
    "battery":      ["battery_status"],
    "motors":       ["actuator_outputs"],
    "vibration":    ["sensor_combined"],
    "gps":          ["vehicle_global_position", "vehicle_gps_position", "sensor_gps"],
    "roll_rate":    ["vehicle_angular_velocity", "vehicle_rates_setpoint", "rate_ctrl_status"],
    "motor_rpm":    ["esc_status"],
    "altitude_est": ["vehicle_local_position", "vehicle_air_data", "sensor_gps",
                     "vehicle_gps_position", "vehicle_local_position_setpoint"],
}


def make_flight_id(content_bytes: bytes) -> str:
    """Deterministic 8-char ID from file content — prevents duplicate imports."""
    return hashlib.md5(content_bytes).hexdigest()[:8]


def make_flight_id_from_path(filepath: str) -> str:
    """Stream-hash a file in 8 MB chunks — safe for multi-GB logs."""
    h = hashlib.md5()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()[:8]


def _find_release_start_s(ulog: ULog, window_s: float = 2.0) -> float:
    """Detect when the vehicle was released from its carrier (e.g. balloon launch).

    Uses vertical velocity (vz) from vehicle_local_position. In PX4 NED coordinates
    vz > 0 means descending. While carried upward vz is negative; after release the
    vehicle descends so vz flips positive. Returns the t_s of that transition, or
    0.0 if the signal is unavailable (no crop applied).
    """
    lp = _get_df(ulog, "vehicle_local_position")
    if lp is None or "vz" not in lp.columns or "timestamp" not in lp.columns:
        return 0.0

    lp = _normalise_time(lp)
    t_s = lp["t_s"].values
    vz  = lp["vz"].values

    for i in range(len(t_s)):
        j = int(np.searchsorted(t_s, t_s[i] + window_s))
        if j > i and np.mean(vz[i:j]) > 0.5:   # sustained descent > 0.5 m/s
            return float(t_s[i])
    return 0.0


def parse_ulog(filepath: str) -> tuple[str, float, dict, dict]:
    """
    Parse a ULog file.

    Returns
    -------
    fid         : 8-char hex flight ID
    duration_s  : flight duration in seconds
    insights    : dict of key scalar metrics
    topic_dfs   : dict of normalised DataFrames keyed by topic name
    """
    fid = make_flight_id_from_path(filepath)

    ulog = ULog(filepath, disable_str_exceptions=True)
    topic_dfs: dict[str, pd.DataFrame] = {}

    alt_df = _extract_altitude_speed(ulog)
    if alt_df is not None:
        topic_dfs["altitude"] = alt_df

    att_df = _extract_attitude(ulog)

    # Find release point from sustained descent in vehicle_local_position.vz
    t_active_s = _find_release_start_s(ulog)

    if att_df is not None:
        if t_active_s > 0:
            att_df = att_df[att_df["t_s"] >= t_active_s].reset_index(drop=True)
        topic_dfs["attitude"] = att_df

    bat_df = _extract_battery(ulog)
    if bat_df is not None:
        topic_dfs["battery"] = bat_df

    mot_df = _extract_motors(ulog)
    if mot_df is not None:
        topic_dfs["motors"] = mot_df

    vib_df = _extract_vibration(ulog)
    if vib_df is not None:
        topic_dfs["vibration"] = vib_df

    gps_df = _extract_gps(ulog)
    if gps_df is not None:
        topic_dfs["gps"] = gps_df

    roll_df = _extract_roll_rate(ulog)
    if roll_df is not None:
        if t_active_s > 0:
            roll_df = roll_df[roll_df["t_s"] >= t_active_s].reset_index(drop=True)
        topic_dfs["roll_rate"] = roll_df

    rpm_df = _extract_motor_rpm(ulog)
    if rpm_df is not None:
        topic_dfs["motor_rpm"] = rpm_df

    alt_est_df = _extract_altitude_est(ulog)
    if alt_est_df is not None:
        topic_dfs["altitude_est"] = alt_est_df

    insights = _compute_insights(topic_dfs, ulog)
    duration_s = insights.get("duration_s", 0.0)

    return fid, duration_s, insights, topic_dfs


# ── Topic extractors ──────────────────────────────────────────────────────────

def _get_df(ulog: ULog, topic: str) -> pd.DataFrame | None:
    try:
        ds = ulog.get_dataset(topic)
        df = pd.DataFrame(ds.data)
        return df if not df.empty else None
    except Exception:
        return None


def _normalise_time(df: pd.DataFrame, col: str = "timestamp") -> pd.DataFrame:
    df = df.copy()
    t0 = df[col].min()
    df["t_s"] = (df[col] - t0) / 1e6
    return df


def _clean(df: pd.DataFrame, key_cols: list[str]) -> pd.DataFrame:
    return (df
            .dropna(subset=key_cols)
            .sort_values("t_s")
            .drop_duplicates("t_s")
            .reset_index(drop=True))


def _extract_altitude_speed(ulog: ULog) -> pd.DataFrame | None:
    alt_s = spd_s = None

    # ── Baro altitude ──
    baro = _get_df(ulog, "vehicle_air_data")
    if baro is not None and "baro_alt_meter" in baro.columns:
        baro = _normalise_time(baro)
        alt_s = baro.set_index("t_s")["baro_alt_meter"]

    # ── Local position: speed + fallback altitude ──
    lp = _get_df(ulog, "vehicle_local_position")
    if lp is not None:
        lp = _normalise_time(lp)
        if {"vx", "vy"}.issubset(lp.columns):
            spd = np.sqrt(lp["vx"] ** 2 + lp["vy"] ** 2)
            spd_s = pd.Series(spd.values, index=lp["t_s"].values, name="speed_ms")
        if alt_s is None and "z" in lp.columns:
            # NED → positive up
            alt_s = pd.Series(-lp["z"].values, index=lp["t_s"].values, name="altitude_m")

    # ── Global position fallback ──
    if alt_s is None:
        gp = _get_df(ulog, "vehicle_global_position")
        if gp is not None and "alt" in gp.columns:
            gp = _normalise_time(gp)
            alt_s = pd.Series(gp["alt"].values, index=gp["t_s"].values, name="altitude_m")

    if alt_s is None and spd_s is None:
        return None

    frames = []
    if alt_s is not None:
        frames.append(alt_s.rename("altitude_m").reset_index().rename(columns={"index": "t_s"}))
    if spd_s is not None:
        frames.append(spd_s.rename("speed_ms").reset_index().rename(columns={"index": "t_s"}))

    if len(frames) == 1:
        df = frames[0]
    else:
        df = frames[0].merge(frames[1], on="t_s", how="outer").sort_values("t_s")

    return _clean(df, ["t_s"])


def _extract_attitude(ulog: ULog) -> pd.DataFrame | None:
    att = _get_df(ulog, "vehicle_attitude")
    if att is None or "q[0]" not in att.columns:
        return None

    # Keep raw timestamps for cross-topic interpolation before normalising
    att_ts_raw = att["timestamp"].values.copy()

    att = _normalise_time(att)
    q0, q1, q2, q3 = att["q[0]"].values, att["q[1]"].values, att["q[2]"].values, att["q[3]"].values

    roll = np.degrees(np.arctan2(2*(q0*q1 + q2*q3), 1 - 2*(q1**2 + q2**2)))
    sinp = np.clip(2*(q0*q2 - q3*q1), -1, 1)
    pitch = np.degrees(np.arcsin(sinp))
    yaw = np.degrees(np.arctan2(2*(q0*q3 + q1*q2), 1 - 2*(q2**2 + q3**2)))

    df = pd.DataFrame({
        "t_s": att["t_s"].values,
        "roll_deg": roll,
        "pitch_deg": pitch,
        "yaw_deg": yaw,
    })

    # Pitch setpoint — interpolate vehicle_attitude_setpoint onto attitude timestamps.
    # PX4 stores the desired attitude as quaternion q_d, not pitch_body.
    sp = _get_df(ulog, "vehicle_attitude_setpoint")
    if sp is not None and "timestamp" in sp.columns:
        q_cols = ["q_d[0]", "q_d[1]", "q_d[2]", "q_d[3]"]
        if all(c in sp.columns for c in q_cols):
            q0, q1, q2, q3 = (sp[c].values for c in q_cols)
            sinp = np.clip(2 * (q0 * q2 - q3 * q1), -1, 1)
            sp_pitch = np.degrees(np.arcsin(sinp))
            sp_ts = sp["timestamp"].values
            sort_idx = np.argsort(sp_ts)
            df["pitch_setpoint_deg"] = np.interp(
                att_ts_raw, sp_ts[sort_idx], sp_pitch[sort_idx]
            )

    return _clean(df, ["t_s"])


def _extract_battery(ulog: ULog) -> pd.DataFrame | None:
    bat = _get_df(ulog, "battery_status")
    if bat is None:
        return None

    bat = _normalise_time(bat)
    row: dict = {"t_s": bat["t_s"].values}

    if "voltage_v" in bat.columns:
        row["voltage_v"] = bat["voltage_v"].values
    if "current_a" in bat.columns:
        row["current_a"] = bat["current_a"].values
    if "remaining" in bat.columns:
        row["remaining_pct"] = bat["remaining"].values * 100

    if len(row) < 2:
        return None

    df = pd.DataFrame(row)
    return _clean(df, ["t_s"])


def _extract_motors(ulog: ULog) -> pd.DataFrame | None:
    mot = _get_df(ulog, "actuator_outputs")
    if mot is None:
        return None

    mot = _normalise_time(mot)
    out_cols = sorted([c for c in mot.columns if c.startswith("output[")])[:8]
    if not out_cols:
        return None

    df = pd.DataFrame({"t_s": mot["t_s"].values})
    for col in out_cols:
        idx = col.replace("output[", "").replace("]", "")
        df[f"motor_{idx}"] = mot[col].values

    motor_cols = [c for c in df.columns if c.startswith("motor_")]
    df = df[df[motor_cols].max(axis=1) > 900]   # filter disarmed (PWM < 900µs)
    return _clean(df, ["t_s"]) if not df.empty else None


def _extract_vibration(ulog: ULog) -> pd.DataFrame | None:
    sensor = _get_df(ulog, "sensor_combined")
    if sensor is None:
        return None

    sensor = _normalise_time(sensor)
    acols = [c for c in sensor.columns if "accelerometer_m_s2" in c]
    if len(acols) < 3:
        return None

    ax, ay, az = sensor[acols[0]].values, sensor[acols[1]].values, sensor[acols[2]].values
    df = pd.DataFrame({
        "t_s": sensor["t_s"].values,
        "accel_x": ax,
        "accel_y": ay,
        "accel_z": az,
        "accel_mag": np.sqrt(ax**2 + ay**2 + az**2),
    })
    return _clean(df, ["t_s"])


def _extract_gps(ulog: ULog) -> pd.DataFrame | None:
    # vehicle_global_position: lat/lon already in degrees (double)
    gp = _get_df(ulog, "vehicle_global_position")
    if gp is not None and {"lat", "lon", "alt"}.issubset(gp.columns):
        gp = _normalise_time(gp)
        df = pd.DataFrame({
            "t_s":  gp["t_s"].values,
            "lat":  gp["lat"].values,
            "lon":  gp["lon"].values,
            "alt":  gp["alt"].values,
        })
        df = df[(df["lat"].between(-90, 90)) & (df["lon"].between(-180, 180)) &
                (df["lat"] != 0) & (df["lon"] != 0)]
        if not df.empty:
            return _clean(df, ["t_s", "lat", "lon"])

    # vehicle_gps_position / sensor_gps: lat/lon in deg*1e7, alt in mm
    for topic in ("vehicle_gps_position", "sensor_gps"):
        raw = _get_df(ulog, topic)
        if raw is not None and {"lat", "lon"}.issubset(raw.columns):
            raw = _normalise_time(raw)
            lat = raw["lat"].values / 1e7
            lon = raw["lon"].values / 1e7
            alt = raw["alt"].values / 1e3 if "alt" in raw.columns else np.zeros(len(raw))
            df = pd.DataFrame({"t_s": raw["t_s"].values, "lat": lat, "lon": lon, "alt": alt})
            df = df[(df["lat"].between(-90, 90)) & (df["lon"].between(-180, 180)) &
                    (df["lat"] != 0) & (df["lon"] != 0)]
            if not df.empty:
                return _clean(df, ["t_s", "lat", "lon"])

    return None


# ── Roll rate ────────────────────────────────────────────────────────────────

def _extract_roll_rate(ulog: ULog) -> pd.DataFrame | None:
    av = _get_df(ulog, "vehicle_angular_velocity")
    if av is None:
        return None

    av_ts_raw = av["timestamp"].values.copy()
    av = _normalise_time(av)

    roll_col = next((c for c in ["xyz[0]", "rollspeed"] if c in av.columns), None)
    if roll_col is None:
        return None

    df = pd.DataFrame({
        "t_s": av["t_s"].values,
        "roll_rate_deg_s": np.degrees(av[roll_col].values),
    })

    rs = _get_df(ulog, "vehicle_rates_setpoint")
    if rs is not None and "timestamp" in rs.columns:
        sp_col = next((c for c in ["roll", "roll_body"] if c in rs.columns), None)
        if sp_col is not None:
            idx = np.argsort(rs["timestamp"].values)
            df["roll_setpoint_deg_s"] = np.interp(
                av_ts_raw, rs["timestamp"].values[idx],
                np.degrees(rs[sp_col].values[idx]),
            )

    rcs = _get_df(ulog, "rate_ctrl_status")
    if rcs is not None and "rollspeed_integ" in rcs.columns and "timestamp" in rcs.columns:
        idx = np.argsort(rcs["timestamp"].values)
        df["roll_integ_x100"] = np.interp(
            av_ts_raw, rcs["timestamp"].values[idx],
            rcs["rollspeed_integ"].values[idx] * 100,
        )

    return _clean(df, ["t_s"])


# ── Motor RPM ─────────────────────────────────────────────────────────────────

def _extract_motor_rpm(ulog: ULog) -> pd.DataFrame | None:
    esc = _get_df(ulog, "esc_status")
    if esc is None:
        return None

    esc = _normalise_time(esc)
    rpm_cols = sorted([c for c in esc.columns if "esc_rpm" in c])[:8]
    if not rpm_cols:
        return None

    df = pd.DataFrame({"t_s": esc["t_s"].values})
    for i, col in enumerate(rpm_cols):
        df[f"rpm_{i}"] = np.abs(esc[col].values)

    rpm_data_cols = [c for c in df.columns if c.startswith("rpm_")]
    df = df[df[rpm_data_cols].max(axis=1) > 0]
    return _clean(df, ["t_s"]) if not df.empty else None


# ── Altitude estimate (multi-source) ──────────────────────────────────────────

def _extract_altitude_est(ulog: ULog) -> pd.DataFrame | None:
    lp = _get_df(ulog, "vehicle_local_position")
    if lp is None or "z" not in lp.columns:
        return None

    lp_ts_raw = lp["timestamp"].values.copy()
    lp = _normalise_time(lp)

    df = pd.DataFrame({
        "t_s":          lp["t_s"].values,
        "fused_alt_m":  -lp["z"].values,
    })

    air = _get_df(ulog, "vehicle_air_data")
    if air is not None and "baro_alt_meter" in air.columns and "timestamp" in air.columns:
        idx = np.argsort(air["timestamp"].values)
        df["baro_alt_m"] = np.interp(
            lp_ts_raw, air["timestamp"].values[idx], air["baro_alt_meter"].values[idx]
        )

    for topic in ("sensor_gps", "vehicle_gps_position"):
        raw = _get_df(ulog, topic)
        if raw is not None and "alt" in raw.columns and "timestamp" in raw.columns:
            idx = np.argsort(raw["timestamp"].values)
            df["gps_alt_m"] = np.interp(
                lp_ts_raw, raw["timestamp"].values[idx], raw["alt"].values[idx] / 1000.0
            )
            break

    lps = _get_df(ulog, "vehicle_local_position_setpoint")
    if lps is not None and "z" in lps.columns and "timestamp" in lps.columns:
        idx = np.argsort(lps["timestamp"].values)
        df["alt_setpoint_m"] = np.interp(
            lp_ts_raw, lps["timestamp"].values[idx], -lps["z"].values[idx]
        )

    # Normalise everything to the fused estimate's starting value so all series
    # share the same AGL-like reference frame (0 = ground at log start)
    fused_0 = df["fused_alt_m"].iloc[0]
    df["fused_alt_m"] -= fused_0
    if "baro_alt_m"    in df.columns: df["baro_alt_m"]    -= df["baro_alt_m"].iloc[0]
    if "gps_alt_m"     in df.columns: df["gps_alt_m"]     -= df["gps_alt_m"].iloc[0]
    if "alt_setpoint_m" in df.columns: df["alt_setpoint_m"] -= fused_0

    return _clean(df, ["t_s"])


# ── Insights ──────────────────────────────────────────────────────────────────

def _compute_insights(topic_dfs: dict, ulog: ULog) -> dict:
    ins: dict = {}

    # Duration
    try:
        ins["duration_s"] = (ulog.last_timestamp - ulog.start_timestamp) / 1e6
    except Exception:
        if "altitude" in topic_dfs:
            ins["duration_s"] = float(topic_dfs["altitude"]["t_s"].max())

    # Altitude & speed
    if "altitude" in topic_dfs:
        alt = topic_dfs["altitude"]
        if "altitude_m" in alt.columns:
            v = alt["altitude_m"].dropna()
            if not v.empty:
                ins["max_altitude_m"] = float(v.max())
                ins["min_altitude_m"] = float(v.min())
        if "speed_ms" in alt.columns:
            v = alt["speed_ms"].dropna()
            if not v.empty:
                ins["max_speed_ms"] = float(v.max())
                ins["avg_speed_ms"] = float(v.mean())

    # Battery
    if "battery" in topic_dfs:
        bat = topic_dfs["battery"]
        if "voltage_v" in bat.columns:
            v = bat["voltage_v"].dropna()
            if not v.empty:
                ins["max_voltage_v"] = float(v.max())
                ins["min_voltage_v"] = float(v.min())
                ins["voltage_drop_v"] = float(v.iloc[0] - v.iloc[-1])
        if "remaining_pct" in bat.columns:
            v = bat["remaining_pct"].dropna()
            if not v.empty:
                ins["min_remaining_pct"] = float(v.min())
                ins["energy_used_pct"] = float(v.iloc[0] - v.min())

    # GPS distance
    if "gps" in topic_dfs:
        gps = topic_dfs["gps"]
        if len(gps) > 1:
            try:
                ins["total_distance_m"] = _haversine_total(
                    gps["lat"].values, gps["lon"].values
                )
            except Exception:
                pass

    # Vibration RMS (deviation from 1 g)
    if "vibration" in topic_dfs:
        vib = topic_dfs["vibration"]
        if "accel_mag" in vib.columns:
            mag = vib["accel_mag"].dropna()
            if not mag.empty:
                ins["vibration_rms"] = float(np.sqrt(((mag - 9.81) ** 2).mean()))

    return ins


def _haversine_total(lats: np.ndarray, lons: np.ndarray) -> float:
    R = 6_371_000.0
    dlat = np.radians(np.diff(lats))
    dlon = np.radians(np.diff(lons))
    a = (np.sin(dlat / 2) ** 2
         + np.cos(np.radians(lats[:-1])) * np.cos(np.radians(lats[1:]))
         * np.sin(dlon / 2) ** 2)
    return float(np.sum(R * 2 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))))
