"""
Signal catalog — defines every channel available for the Custom tab.
Signal IDs use the format  "topic|column"  which directly maps to the
DB table and column that holds the data.
"""

CATALOG = [
    {
        "group": "ATTITUDE",
        "signals": [
            {"id": "attitude|roll_deg",             "label": "Roll",             "unit": "deg"},
            {"id": "attitude|pitch_deg",            "label": "Pitch",            "unit": "deg"},
            {"id": "attitude|yaw_deg",              "label": "Yaw",              "unit": "deg"},
            {"id": "attitude|pitch_setpoint_deg",   "label": "Pitch Setpoint",   "unit": "deg"},
        ],
    },
    {
        "group": "ROLL RATE",
        "signals": [
            {"id": "roll_rate|roll_rate_deg_s",     "label": "Roll Rate",        "unit": "deg/s"},
            {"id": "roll_rate|roll_setpoint_deg_s", "label": "Roll Setpoint",    "unit": "deg/s"},
            {"id": "roll_rate|roll_integ_x100",     "label": "Roll Integrator",  "unit": "×100"},
        ],
    },
    {
        "group": "ALTITUDE",
        "signals": [
            {"id": "altitude_est|fused_alt_m",      "label": "Fused Estimate",   "unit": "m"},
            {"id": "altitude_est|baro_alt_m",       "label": "Baro",             "unit": "m"},
            {"id": "altitude_est|gps_alt_m",        "label": "GPS Alt",          "unit": "m"},
        ],
    },
    {
        "group": "BATTERY",
        "signals": [
            {"id": "battery|voltage_v",             "label": "Voltage",          "unit": "V"},
            {"id": "battery|current_a",             "label": "Current",          "unit": "A"},
            {"id": "battery|remaining_pct",         "label": "Remaining",        "unit": "%"},
        ],
    },
    {
        "group": "MOTOR RPM",
        "signals": [
            {"id": "motor_rpm|rpm_0",               "label": "Motor 1",          "unit": "RPM"},
            {"id": "motor_rpm|rpm_1",               "label": "Motor 2",          "unit": "RPM"},
            {"id": "motor_rpm|rpm_2",               "label": "Motor 3",          "unit": "RPM"},
            {"id": "motor_rpm|rpm_3",               "label": "Motor 4",          "unit": "RPM"},
        ],
    },
    {
        "group": "SERVOS",
        "signals": [
            {"id": "servos|servo_0",                "label": "Servo 1",          "unit": "cmd"},
            {"id": "servos|servo_1",                "label": "Servo 2",          "unit": "cmd"},
            {"id": "servos|servo_2",                "label": "Servo 3",          "unit": "cmd"},
            {"id": "servos|servo_3",                "label": "Servo 4",          "unit": "cmd"},
            {"id": "servos|rail_current_a",         "label": "Rail Current",     "unit": "A"},
            {"id": "servos|rail_voltage_v",         "label": "Rail Voltage",     "unit": "V"},
        ],
    },
    {
        "group": "AIRSPEED",
        "signals": [
            {"id": "airspeed|ias_ms",               "label": "IAS",              "unit": "m/s"},
            {"id": "airspeed|tas_ms",               "label": "TAS",              "unit": "m/s"},
        ],
    },
    {
        "group": "TEMPERATURE",
        "signals": [
            {"id": "temperature|motor_coil_temp_c", "label": "Motor Coil",       "unit": "°C"},
            {"id": "temperature|motor_ctrl_temp_c", "label": "Motor Controller", "unit": "°C"},
            {"id": "temperature|fc_temp_c",         "label": "Flight Computer",  "unit": "°C"},
            {"id": "temperature|power_temp_c",      "label": "Power Module",     "unit": "°C"},
            {"id": "temperature|pitot_temp_c",      "label": "Pitot Sensor",     "unit": "°C"},
            {"id": "temperature|radio_temp_c",      "label": "Radio",            "unit": "°C"},
            {"id": "temperature|payload_temp_c",    "label": "Payload",          "unit": "°C"},
        ],
    },
    {
        "group": "RADIO",
        "signals": [
            {"id": "radio|snr_db",                  "label": "SNR",              "unit": "dB"},
            {"id": "radio|rssi_dbm",                "label": "RSSI",             "unit": "dBm"},
        ],
    },
]

# Flat lookup by signal ID
SIGNAL_BY_ID: dict[str, dict] = {
    s["id"]: s
    for group in CATALOG
    for s in group["signals"]
}
