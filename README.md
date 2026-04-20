# Flight Analyzer

A web app for analyzing and comparing PX4 UAV post-flight logs (`.ulg` files). Built with Dash, pyulog, and SQLite.

## Quick Start

**1. Install dependencies**

```bash
pip install dash pyulog pandas numpy plotly
```

**2. Run the app**

```bash
python app.py
```

**3. Open in your browser**

```
http://localhost:8050
```

Flights are persisted to `flights.db` — they survive restarts and don't need to be re-imported.

---

## Importing Flights

### Browser upload
Drag and drop one or more `.ulg` files onto the upload zone in the sidebar, or click it to open a file picker. Multiple files can be imported at once.

### Local path loader
Paste an absolute file path into the **"Or paste local file path…"** input and click **Load**. This reads the file directly from disk, bypassing browser memory limits — useful for large logs.

Duplicate imports are detected by file content hash and silently skipped.

---

## Features

### Flight List
All imported flights appear in the sidebar. Each entry shows:
- Flight name (derived from filename)
- Duration
- **Health score** (0–100, described below)

Click a flight to toggle it on/off. Use **All** / **None** to bulk-select. Click **×** to permanently delete a flight from the database.

### Insight Cards
The top bar shows aggregate stats across all selected flights:

| Card | Description |
|------|-------------|
| Duration | Total flight time (summed across selected flights) |
| Max Alt | Highest recorded altitude (m) |
| Max Speed | Peak horizontal speed (m/s) |
| Min Voltage | Lowest battery voltage recorded (V) |
| Distance | Total GPS distance flown |
| Health | Average health score across selected flights |

### Chart Tabs

| Tab | Signals |
|-----|---------|
| **Overview** | Altitude (m) and ground speed (m/s) over time |
| **Attitude** | Roll, pitch, and yaw angles (degrees) over time |
| **Position** | GPS track plotted on a map |
| **Battery** | Voltage (V), current (A), and remaining capacity (%) |
| **Motors** | Per-motor PWM output (up to 8 motors) |
| **Vibration** | Accelerometer magnitude over time |

Multiple selected flights are overlaid on the same chart for comparison.

### Signal Processing

Controls in the sidebar let you clean and smooth data before plotting:

**Smoothing**
- **None** — raw signal
- **Rolling Mean** — centered rolling average
- **EWMA** — exponentially weighted moving average
- **Median** — rolling median (robust to spikes)
- **Window** slider: 2–100 samples

**Outlier Removal** (applied before smoothing)
- **None** — no filtering
- **IQR** — replaces values outside `Q1/Q3 ± threshold × IQR` with NaN
- **Z-Score** — replaces values beyond `threshold` standard deviations with NaN
- **Threshold** slider: 1.0–5.0

### Health Score

Each flight receives a 0–100 health score based on four categories:

| Category | Max Points | Penalised by |
|----------|-----------|--------------|
| Battery | 35 | Large voltage drop, deep discharge below 15% |
| Vibration | 30 | High accelerometer RMS deviation from 1 g |
| GPS | 20 | Missing GPS data (10 pt penalty) |
| Efficiency | 15 | High energy consumption rate (% per minute) |

---

## Production Deployment

`app.py` exposes the Flask server as `app.server`. Mount it with any WSGI host:

```bash
gunicorn app:server
```
