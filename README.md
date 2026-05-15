# Flight Analyzer

A web app for analyzing and comparing PX4 UAV post-flight logs (`.ulg` files). Built with Dash, pyulog, and SQLite.

---

## Quick Start (local)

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

Drop `.ulg` files into the `logs/` folder. On startup the app automatically imports any files not already in the database, and removes database entries for files that have been deleted.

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
The top bar shows key stats for the selected flight(s):

| Card | Description |
|------|-------------|
| Duration | Total flight time |
| Max Alt | Highest recorded altitude (m) |
| Max Speed | Peak horizontal speed (m/s) |
| Min Voltage | Lowest battery voltage recorded (V) |
| Distance | Total GPS distance flown |
| Health | Health score (0–100) |

When multiple flights are selected each flight gets its own row of cards.

### Chart Tabs

| Tab | Signals |
|-----|---------|
| **Pitch** | Pitch angle and pitch setpoint (degrees) |
| **Roll** | Roll rate, setpoint, and integrator (deg/s) |
| **Altitude** | Fused, barometric, and GPS altitude + setpoint (m) |
| **Position** | GPS track plotted on a map |
| **Battery** | Voltage (V), current (A), and remaining capacity (%) |
| **Motors** | Per-motor RPM (up to 8 motors) |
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

## Production Server (AWS EC2 + Tailscale)

The app is hosted on an AWS EC2 instance accessible via the Tailscale VPN.

### Accessing the app

Connect to the icarus.one Tailscale network, then open:

```
http://flight-analyzer:8050
```

or by IP:

```
http://100.94.107.41:8050
```

### Deploying code changes

From your local machine, sync the project files to the server (excludes logs and the database):

```bash
rsync -avz --progress -e "ssh -i ~/Downloads/flight-analyzer.pem" \
  --exclude 'logs/' --exclude 'uploads/' \
  --exclude '*.db' --exclude '*.db-shm' --exclude '*.db-wal' \
  --exclude '__pycache__/' --exclude '.venv/' \
  /home/peri/Development/flight-analysis/ \
  ubuntu@100.94.107.41:/home/ubuntu/flight-analysis/
```

Then restart the service (see below).

### Syncing ULog files to the server

```bash
rsync -avz --delete --progress -e "ssh -i ~/Downloads/flight-analyzer.pem" \
  /home/peri/Development/flight-analysis/logs/ \
  ubuntu@100.94.107.41:/home/ubuntu/flight-analysis/logs/
```

The app picks up new files automatically on next restart.

### Restarting the service

```bash
ssh -i ~/Downloads/flight-analyzer.pem ubuntu@100.94.107.41 "sudo systemctl restart flight-analysis"
```

To SSH in and check status or tail logs:

```bash
ssh -i ~/Downloads/flight-analyzer.pem ubuntu@100.94.107.41
sudo systemctl status flight-analysis
sudo journalctl -u flight-analysis -f
```
