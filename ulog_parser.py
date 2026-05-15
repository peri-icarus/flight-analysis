"""
ULog parser — extracts key flight topics into normalised DataFrames
and computes per-flight insight metrics.

All t_s values are relative to ulog.start_timestamp so that release_t_s
(computed from vehicle_local_position) correctly slices every other topic.
"""
import hashlib
import numpy as np
import pandas as pd
from pyulog import ULog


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


def _normalise_time(df: pd.DataFrame, col: str = "timestamp", t0_us: int = 0) -> pd.DataFrame:
    """Add t_s column: seconds since t0_us (the ULog start_timestamp)."""
    df = df.copy()
    df["t_s"] = (df[col] - t0_us) / 1e6
    return df


def _clean(df: pd.DataFrame, key_cols: list[str]) -> pd.DataFrame:
    return (df
            .dropna(subset=key_cols)
            .sort_values("t_s")
            .drop_duplicates("t_s")
            .reset_index(drop=True))


def _get_df(ulog: ULog, topic: str) -> pd.DataFrame | None:
    try:
        ds = ulog.get_dataset(topic)
        df = pd.DataFrame(ds.data)
        return df if not df.empty else None
    except Exception:
        return None


def _find_release_start_s(ulog: ULog, t0_us: int,
                          window_s: float = 2.0,
                          min_carrier_alt_m: float = 200.0) -> float:
    """Detect balloon/carrier release: first sustained descent (vz > 0.5 m/s for
    window_s) that follows the vehicle having risen at least min_carrier_alt_m
    above its starting position.

    Returns t_s relative to t0_us, or 0.0 for ground-launched vehicles or when
    the signal is unavailable.
    """
    lp = _get_df(ulog, "vehicle_local_position")
    if lp is None or not {"vz", "z", "timestamp"}.issubset(lp.columns):
        return 0.0

    lp = _normalise_time(lp, t0_us=t0_us)
    t_s = lp["t_s"].values
    vz  = lp["vz"].values
    alt = -lp["z"].values   # NED → positive-up, relative to EKF origin

    alt_start  = alt[0]
    peak_so_far = alt_start

    for i in range(len(t_s)):
        peak_so_far = max(peak_so_far, alt[i])
        j = int(np.searchsorted(t_s, t_s[i] + window_s))
        if j > i and np.mean(vz[i:j]) > 0.5:
            if (peak_so_far - alt_start) >= min_carrier_alt_m:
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
    t0_us: int = ulog.start_timestamp   # global time reference for all topics

    topic_dfs: dict[str, pd.DataFrame] = {}

    alt_df = _extract_altitude_speed(ulog, t0_us)
    if alt_df is not None:
        topic_dfs["altitude"] = alt_df

    att_df = _extract_attitude(ulog, t0_us)
    if att_df is not None:
        topic_dfs["attitude"] = att_df

    bat_df = _extract_battery(ulog, t0_us)
    if bat_df is not None:
        topic_dfs["battery"] = bat_df

    mot_df = _extract_motors(ulog, t0_us)
    if mot_df is not None:
        topic_dfs["motors"] = mot_df

    vib_df = _extract_vibration(ulog, t0_us)
    if vib_df is not None:
        topic_dfs["vibration"] = vib_df

    gps_df = _extract_gps(ulog, t0_us)
    if gps_df is not None:
        topic_dfs["gps"] = gps_df

    roll_df = _extract_roll_rate(ulog, t0_us)
    if roll_df is not None:
        topic_dfs["roll_rate"] = roll_df

    rpm_df = _extract_motor_rpm(ulog, t0_us)
    if rpm_df is not None:
        topic_dfs["motor_rpm"] = rpm_df

    alt_est_df = _extract_altitude_est(ulog, t0_us)
    if alt_est_df is not None:
        topic_dfs["altitude_est"] = alt_est_df

    servo_df = _extract_servos(ulog, t0_us)
    if servo_df is not None:
        topic_dfs["servos"] = servo_df

    airspeed_df = _extract_airspeed(ulog, t0_us)
    if airspeed_df is not None:
        topic_dfs["airspeed"] = airspeed_df

    temp_df = _extract_temperature(ulog, t0_us)
    if temp_df is not None:
        topic_dfs["temperature"] = temp_df

    radio_df = _extract_radio(ulog, t0_us)
    if radio_df is not None:
        topic_dfs["radio"] = radio_df

    # Release detection — uses consistent t0_us so release_t_s aligns with all topics
    t_active_s = _find_release_start_s(ulog, t0_us)

    insights = _compute_insights(topic_dfs, ulog)
    if t_active_s > 0:
        insights["release_t_s"] = t_active_s
    duration_s = insights.get("duration_s", 0.0)

    return fid, duration_s, insights, topic_dfs


# ── Topic extractors ──────────────────────────────────────────────────────────

def _extract_altitude_speed(ulog: ULog, t0_us: int) -> pd.DataFrame | None:
    alt_s = spd_s = None

    # ── Baro altitude ──
    baro = _get_df(ulog, "vehicle_air_data")
    if baro is not None and "baro_alt_meter" in baro.columns:
        baro = _normalise_time(baro, t0_us=t0_us)
        alt_s = baro.set_index("t_s")["baro_alt_meter"]

    # ── Local position: speed + fallback altitude ──
    lp = _get_df(ulog, "vehicle_local_position")
    if lp is not None:
        lp = _normalise_time(lp, t0_us=t0_us)
        if {"vx", "vy"}.issubset(lp.columns):
            spd = np.sqrt(lp["vx"] ** 2 + lp["vy"] ** 2)
            spd_s = pd.Series(spd.values, index=lp["t_s"].values, name="speed_ms")
        if alt_s is None and "z" in lp.columns:
            alt_s = pd.Series(-lp["z"].values, index=lp["t_s"].values, name="altitude_m")

    # ── Global position fallback ──
    if alt_s is None:
        gp = _get_df(ulog, "vehicle_global_position")
        if gp is not None and "alt" in gp.columns:
            gp = _normalise_time(gp, t0_us=t0_us)
            alt_s = pd.Series(gp["alt"].values, index=gp["t_s"].values, name="altitude_m")

    if alt_s is None and spd_s is None:
        return None

    frames = []
    if alt_s is not None:
        frames.append(alt_s.rename("altitude_m").reset_index().rename(columns={"index": "t_s"}))
    if spd_s is not None:
        frames.append(spd_s.rename("speed_ms").reset_index().rename(columns={"index": "t_s"}))

    df = frames[0] if len(frames) == 1 else frames[0].merge(frames[1], on="t_s", how="outer").sort_values("t_s")
    return _clean(df, ["t_s"])


def _extract_attitude(ulog: ULog, t0_us: int) -> pd.DataFrame | None:
    att = _get_df(ulog, "vehicle_attitude")
    if att is None or "q[0]" not in att.columns:
        return None

    att_ts_raw = att["timestamp"].values.copy()
    att = _normalise_time(att, t0_us=t0_us)

    q0, q1, q2, q3 = att["q[0]"].values, att["q[1]"].values, att["q[2]"].values, att["q[3]"].values
    roll  = np.degrees(np.arctan2(2*(q0*q1 + q2*q3), 1 - 2*(q1**2 + q2**2)))
    sinp  = np.clip(2*(q0*q2 - q3*q1), -1, 1)
    pitch = np.degrees(np.arcsin(sinp))
    yaw   = np.degrees(np.arctan2(2*(q0*q3 + q1*q2), 1 - 2*(q2**2 + q3**2)))

    df = pd.DataFrame({
        "t_s":       att["t_s"].values,
        "roll_deg":  roll,
        "pitch_deg": pitch,
        "yaw_deg":   yaw,
    })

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


def _extract_battery(ulog: ULog, t0_us: int) -> pd.DataFrame | None:
    bat = _get_df(ulog, "battery_status")
    if bat is None:
        return None

    bat = _normalise_time(bat, t0_us=t0_us)
    row: dict = {"t_s": bat["t_s"].values}

    if "voltage_v"  in bat.columns: row["voltage_v"]     = bat["voltage_v"].values
    if "current_a"  in bat.columns: row["current_a"]     = bat["current_a"].values
    if "remaining"  in bat.columns: row["remaining_pct"] = bat["remaining"].values * 100

    if len(row) < 2:
        return None

    return _clean(pd.DataFrame(row), ["t_s"])


def _extract_motors(ulog: ULog, t0_us: int) -> pd.DataFrame | None:
    mot = _get_df(ulog, "actuator_outputs")
    if mot is None:
        return None

    mot = _normalise_time(mot, t0_us=t0_us)
    out_cols = sorted([c for c in mot.columns if c.startswith("output[")])[:8]
    if not out_cols:
        return None

    df = pd.DataFrame({"t_s": mot["t_s"].values})
    for col in out_cols:
        idx = col.replace("output[", "").replace("]", "")
        df[f"motor_{idx}"] = mot[col].values

    motor_cols = [c for c in df.columns if c.startswith("motor_")]
    df = df[df[motor_cols].max(axis=1) > 900]
    return _clean(df, ["t_s"]) if not df.empty else None


def _extract_vibration(ulog: ULog, t0_us: int) -> pd.DataFrame | None:
    sensor = _get_df(ulog, "sensor_combined")
    if sensor is None:
        return None

    sensor = _normalise_time(sensor, t0_us=t0_us)
    acols = [c for c in sensor.columns if "accelerometer_m_s2" in c]
    if len(acols) < 3:
        return None

    ax, ay, az = sensor[acols[0]].values, sensor[acols[1]].values, sensor[acols[2]].values
    df = pd.DataFrame({
        "t_s":      sensor["t_s"].values,
        "accel_x":  ax,
        "accel_y":  ay,
        "accel_z":  az,
        "accel_mag": np.sqrt(ax**2 + ay**2 + az**2),
    })
    return _clean(df, ["t_s"])


def _extract_gps(ulog: ULog, t0_us: int) -> pd.DataFrame | None:
    gp = _get_df(ulog, "vehicle_global_position")
    if gp is not None and {"lat", "lon", "alt"}.issubset(gp.columns):
        gp = _normalise_time(gp, t0_us=t0_us)
        df = pd.DataFrame({
            "t_s": gp["t_s"].values,
            "lat": gp["lat"].values,
            "lon": gp["lon"].values,
            "alt": gp["alt"].values,
        })
        df = df[(df["lat"].between(-90, 90)) & (df["lon"].between(-180, 180)) &
                (df["lat"] != 0) & (df["lon"] != 0)]
        if not df.empty:
            return _clean(df, ["t_s", "lat", "lon"])

    for topic in ("vehicle_gps_position", "sensor_gps"):
        raw = _get_df(ulog, topic)
        if raw is not None and {"lat", "lon"}.issubset(raw.columns):
            raw = _normalise_time(raw, t0_us=t0_us)
            lat = raw["lat"].values / 1e7
            lon = raw["lon"].values / 1e7
            alt = raw["alt"].values / 1e3 if "alt" in raw.columns else np.zeros(len(raw))
            df = pd.DataFrame({"t_s": raw["t_s"].values, "lat": lat, "lon": lon, "alt": alt})
            df = df[(df["lat"].between(-90, 90)) & (df["lon"].between(-180, 180)) &
                    (df["lat"] != 0) & (df["lon"] != 0)]
            if not df.empty:
                return _clean(df, ["t_s", "lat", "lon"])

    return None


def _extract_roll_rate(ulog: ULog, t0_us: int) -> pd.DataFrame | None:
    av = _get_df(ulog, "vehicle_angular_velocity")
    if av is None:
        return None

    av_ts_raw = av["timestamp"].values.copy()
    av = _normalise_time(av, t0_us=t0_us)

    roll_col = next((c for c in ["xyz[0]", "rollspeed"] if c in av.columns), None)
    if roll_col is None:
        return None

    df = pd.DataFrame({
        "t_s":              av["t_s"].values,
        "roll_rate_deg_s":  np.degrees(av[roll_col].values),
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


def _extract_motor_rpm(ulog: ULog, t0_us: int) -> pd.DataFrame | None:
    esc = _get_df(ulog, "esc_status")
    if esc is None:
        return None

    esc = _normalise_time(esc, t0_us=t0_us)
    rpm_cols = sorted([c for c in esc.columns if "esc_rpm" in c])[:8]
    if not rpm_cols:
        return None

    df = pd.DataFrame({"t_s": esc["t_s"].values})
    for i, col in enumerate(rpm_cols):
        df[f"rpm_{i}"] = np.abs(esc[col].values)

    rpm_data_cols = [c for c in df.columns if c.startswith("rpm_")]
    df = df[df[rpm_data_cols].max(axis=1) > 0]
    return _clean(df, ["t_s"]) if not df.empty else None


def _extract_altitude_est(ulog: ULog, t0_us: int) -> pd.DataFrame | None:
    lp = _get_df(ulog, "vehicle_local_position")
    if lp is None or "z" not in lp.columns:
        return None

    lp_ts_raw = lp["timestamp"].values.copy()
    lp = _normalise_time(lp, t0_us=t0_us)

    df = pd.DataFrame({
        "t_s":         lp["t_s"].values,
        "fused_alt_m": -lp["z"].values,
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

    # Normalise all altitude series to 0 at log start so they share AGL reference
    fused_0 = df["fused_alt_m"].iloc[0]
    df["fused_alt_m"] -= fused_0
    if "baro_alt_m" in df.columns: df["baro_alt_m"] -= df["baro_alt_m"].iloc[0]
    if "gps_alt_m"  in df.columns: df["gps_alt_m"]  -= df["gps_alt_m"].iloc[0]

    return _clean(df, ["t_s"])


def _extract_servos(ulog: ULog, t0_us: int) -> pd.DataFrame | None:
    srv = _get_df(ulog, "actuator_servos")
    if srv is None:
        return None

    srv = _normalise_time(srv, t0_us=t0_us)
    ctrl_cols = sorted([c for c in srv.columns if c.startswith("control[")])
    if not ctrl_cols:
        return None

    df = pd.DataFrame({"t_s": srv["t_s"].values})
    for col in ctrl_cols:
        vals = srv[col].values.astype(float)
        if not np.all(np.isnan(vals)):
            idx = col.replace("control[", "servo_").replace("]", "")
            df[idx] = vals

    pwr = _get_df(ulog, "/zeus/power")
    if pwr is not None and "timestamp" in pwr.columns:
        pwr = _normalise_time(pwr, t0_us=t0_us)
        pwr_ts = pwr["t_s"].values
        idx = np.argsort(pwr_ts)
        for col, dst in [("pm_ch3_voltage_v", "rail_voltage_v"),
                         ("pm_ch3_current_a", "rail_current_a"),
                         ("pm_ch3_power_w",   "rail_power_w")]:
            if col in pwr.columns:
                df[dst] = np.interp(srv["t_s"].values, pwr_ts[idx], pwr[col].values[idx])

    if len(df.columns) < 2:
        return None
    return _clean(df, ["t_s"])


def _extract_airspeed(ulog: ULog, t0_us: int) -> pd.DataFrame | None:
    val = _get_df(ulog, "airspeed_validated")
    if val is None:
        return None

    val = _normalise_time(val, t0_us=t0_us)
    df = pd.DataFrame({"t_s": val["t_s"].values})

    if "indicated_airspeed_m_s" in val.columns:
        ias = val["indicated_airspeed_m_s"].copy().astype(float)
        ias[ias < 0] = np.nan
        df["ias_ms"] = ias

    if "true_airspeed_m_s" in val.columns:
        tas = val["true_airspeed_m_s"].copy().astype(float)
        tas[tas < 0] = np.nan
        df["tas_ms"] = tas

    if "airspeed_sensor_measurement_valid" in val.columns:
        df["sensor_valid"] = val["airspeed_sensor_measurement_valid"].values.astype(float)

    if len(df.columns) < 2:
        return None
    return _clean(df, ["t_s"])


_TEMP_SENTINEL = -200.0

def _extract_temperature(ulog: ULog, t0_us: int) -> pd.DataFrame | None:
    raw = _get_df(ulog, "/zeus/temperature")
    if raw is None or "timestamp" not in raw.columns:
        return None

    raw = _normalise_time(raw, t0_us=t0_us)
    temp_cols = {
        "motor_coil_temp_c":       "motor_coil_temp_c",
        "motor_controller_temp_c": "motor_ctrl_temp_c",
        "flight_computer_temp_c":  "fc_temp_c",
        "power_module_temp_c":     "power_temp_c",
        "airspeed_sensor_temp_c":  "pitot_temp_c",
        "radio_temp_c":            "radio_temp_c",
        "payload_temp_c":          "payload_temp_c",
    }
    df = pd.DataFrame({"t_s": raw["t_s"].values})
    for src, dst in temp_cols.items():
        if src in raw.columns:
            vals = raw[src].copy().astype(float)
            vals[vals < _TEMP_SENTINEL] = np.nan
            if vals.notna().any():
                df[dst] = vals

    if len(df.columns) < 2:
        return None
    return _clean(df, ["t_s"])


_RSSI_FLOOR = -105.0

def _extract_radio(ulog: ULog, t0_us: int) -> pd.DataFrame | None:
    raw = _get_df(ulog, "/zeus/silvus_0")
    if raw is None or "timestamp" not in raw.columns:
        return None

    raw = _normalise_time(raw, t0_us=t0_us)
    df = pd.DataFrame({"t_s": raw["t_s"].values})

    if "snr_db"    in raw.columns: df["snr_db"]   = raw["snr_db"].values.astype(float)
    if "rssi_dbm"  in raw.columns: df["rssi_dbm"]  = raw["rssi_dbm"].values.astype(float)
    if "noise_dbm" in raw.columns: df["noise_dbm"] = raw["noise_dbm"].values.astype(float)
    if "connected" in raw.columns: df["connected"] = raw["connected"].values.astype(float)

    for i in range(4):
        col = f"rssi_ant{i}_dbm"
        if col in raw.columns:
            vals = raw[col].values.astype(float)
            if np.nanmedian(vals) > _RSSI_FLOOR:
                df[f"ant{i}_rssi_dbm"] = vals

    if len(df.columns) < 2:
        return None
    return _clean(df, ["t_s"])


# ── Insights ──────────────────────────────────────────────────────────────────

def _compute_insights(topic_dfs: dict, ulog: ULog) -> dict:
    ins: dict = {}

    try:
        ins["duration_s"] = (ulog.last_timestamp - ulog.start_timestamp) / 1e6
    except Exception:
        if "altitude" in topic_dfs:
            ins["duration_s"] = float(topic_dfs["altitude"]["t_s"].max())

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

    if "battery" in topic_dfs:
        bat = topic_dfs["battery"]
        if "voltage_v" in bat.columns:
            v = bat["voltage_v"].dropna()
            if not v.empty:
                ins["max_voltage_v"]   = float(v.max())
                ins["min_voltage_v"]   = float(v.min())
                ins["voltage_drop_v"]  = float(v.iloc[0] - v.iloc[-1])
        if "remaining_pct" in bat.columns:
            v = bat["remaining_pct"].dropna()
            if not v.empty:
                ins["min_remaining_pct"] = float(v.min())
                ins["energy_used_pct"]   = float(v.iloc[0] - v.min())

    if "gps" in topic_dfs:
        gps = topic_dfs["gps"]
        if len(gps) > 1:
            try:
                ins["total_distance_m"] = _haversine_total(
                    gps["lat"].values, gps["lon"].values
                )
            except Exception:
                pass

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
