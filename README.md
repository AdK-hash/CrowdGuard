# CrowdGuard

Real-time crowd monitoring, density analysis, and alerting system built with Ultralytics YOLO, OpenCV, and Flask.

CrowdGuard processes live webcams, RTSP camera streams, or recorded video files to detect and track people, measure per-zone crowd density, flag anomalous crowd behavior, stream annotated video to a web dashboard, and dispatch multi-channel alerts.

---

## Preview

### Web Monitoring Dashboard
![CrowdGuard Live Dashboard](docs/images/dashboard.png)

### Annotated Detection, Zone Grid & Heatmap Output
![CrowdGuard Detection and Heatmap Sample](docs/images/detection_sample.png)

---

## Features

- **Person Detection:** Ultralytics YOLO11 (`yolo11n`/`s`/`m`/`l`/`x`, with YOLOv8 fallback), automatic CUDA/CPU selection, Conv+BN fusion, and optional FP16 inference on GPU.
- **Multi-Object Tracking:** IoU-based tracker (`CrowdTracker`) maintaining persistent person IDs, rolling centroid trajectories, per-track velocities, and unique session counts.
- **Zone Density Grid:** Splits the frame into a configurable `N × M` grid (`3 × 4` by default), calculates people per square meter (`people/m²`), and highlights moderate and overcrowded zones.
- **Crowd Heatmap:** Optional rolling Gaussian accumulation heatmap with configurable decay and opacity (`--heatmap`).
- **Behavior Analysis:** Detects sudden crowd surges (`SURGE`), fast collective motion (`RAPID_MOVEMENT`), and high-velocity panic conditions (`PANIC`).
- **Multi-Channel Alerting:** Configurable cooldown-gated alerts with on-frame warning banners, local WAV alarm audio (`pygame` / `winsound`), Twilio SMS and TwiML voice calls, SMTP email, and Telegram bot notifications.
- **Web Dashboard & Reporting:** Live MJPEG video stream, real-time metrics, 60-second Chart.js trend graph, interactive zone grid, live threshold slider, runtime alert settings modal, CSV event export, and generated HTML/PDF summary reports.

---

## Project Structure

```text
CrowdGuard/
├── core/
│   ├── detector.py          # Ultralytics YOLO person detection
│   ├── tracker.py           # IoU multi-object tracking & velocity history
│   ├── zone_analyzer.py     # N×M spatial density grid & overlay
│   ├── heatmap.py           # Rolling Gaussian heatmap overlay
│   └── behavior.py          # Surge, rapid movement, and panic detection
├── alerts/
│   ├── alert_manager.py     # Threshold evaluation, cooldowns, frame overlay
│   ├── notifier.py          # Multi-channel dispatcher (SMS, Call, Email, Telegram)
│   ├── sms_notifier.py      # Twilio SMS & TwiML voice call client with retries
│   ├── sound_alert.py       # Cross-platform alarm audio playback
│   └── report_generator.py  # HTML report & concise SMS summary builder
├── models/                  # Dataclasses & enums (DetectionResult, TrackState, ZoneInfo, AlertState, etc.)
├── utils/
│   ├── video_source.py      # Threaded capture reader (webcam / RTSP / video file)
│   └── logger.py            # Thread-safe CSV & in-memory event logger (IST timestamps)
├── templates/
│   └── index.html           # Dashboard UI
├── static/
│   ├── style.css            # Dashboard styling
│   ├── dashboard.js         # Live polling, Chart.js trend, zone grid, settings modal
│   └── sounds/              # Alarm WAV files
├── tests/                   # Unit tests
├── scripts/
│   └── export_report_to_pdf.py
├── docs/
│   ├── images/              # Dashboard and detection preview screenshots
│   ├── TECHNICAL_REPORT.md  # Full system architecture & technical documentation
│   ├── TUNING.md            # Performance tuning notes
│   └── FUTURE.md            # Future roadmap
├── main.py                  # CLI entry point
├── app.py                   # Flask dashboard & REST API server
├── config.py                # Central configuration
├── requirements.txt
└── .env.example
```

---

## Getting Started

### 1. Prerequisites
- Python **3.10+**
- Optional: NVIDIA GPU with CUDA for accelerated inference (runs on CPU as well)

### 2. Create a Virtual Environment & Install Dependencies
```bash
python -m venv .venv

# Linux / macOS:
source .venv/bin/activate

# Windows:
.venv\Scripts\activate

pip install -r requirements.txt
```
> **GPU users:** Install the CUDA-enabled build of PyTorch from [pytorch.org](https://pytorch.org/get-started/locally/) if needed for your CUDA toolkit version.

### 3. Configure Environment Variables (Optional)
Copy `.env.example` to `.env` if you want to enable Twilio SMS/Voice, SMTP email, or Telegram notifications:
```bash
cp .env.example .env
```
Edit `.env` with your credentials and toggle the channels you want to use (`ENABLE_SMS`, `ENABLE_EMAIL`, `ENABLE_TELEGRAM`, `ENABLE_CALL`, etc.).

### 4. Run CrowdGuard
```bash
# Default webcam, nano model, OpenCV preview + web dashboard
python main.py

# Choose model size and crowd alert threshold
python main.py --source 0 --model small --threshold 15

# Process a video file with heatmap overlay (headless)
python main.py --source path/to/video.mp4 --no-display --heatmap

# RTSP IP camera
python main.py --source "rtsp://user:password@192.168.1.64:554/stream"

# Edge / headless mode without web dashboard
python main.py --source 0 --model nano --no-display --no-dashboard

# Save annotated video to OUTPUT_PATH
python main.py --source path/to/video.mp4 --save --no-display
```

YOLO weights (`yolo11n.pt`, `yolo11s.pt`, etc.) are automatically downloaded into `weights/` on first run if not already present.

### 5. Open the Dashboard
While `main.py` is running (without `--no-dashboard`), open:

```text
http://localhost:5000
```

---

## CLI Options

| Flag | Description | Default |
|---|---|---|
| `--source` | Webcam index (`0`), RTSP URL, or video file path | `0` |
| `--model` | `nano`, `small`, `medium`, `large`, or `xlarge` | `nano` |
| `--threshold` | People count threshold to trigger an alert | `10` |
| `--no-display` | Disable the local OpenCV window | `False` |
| `--no-dashboard` | Disable the Flask web dashboard | `False` |
| `--heatmap` | Enable rolling Gaussian heatmap overlay | `False` |
| `--save` / `--no-save` | Save or skip writing annotated output video | `False` |
| `--sms` | Enable Twilio SMS alerts | `False` |
| `--call` | Enable Twilio voice calls on `high` / `critical` alerts | `False` |
| `--sms-report` | Send periodic SMS summary reports | `False` |
| `--debug` | Enable verbose debug logging | `False` |

---

## Configuration (`config.py`)

Key parameters can be tuned in `config.py` or overridden via `.env` / CLI flags:

- **Model & Inference:** `MODEL_SIZE`, `USE_YOLO11`, `CONFIDENCE_THRESHOLD`, `IOU_THRESHOLD`, `YOLO_IMGSZ`, `YOLO_FP16`, `YOLO_MAX_DET`
- **Zones & Density:** `ZONE_ROWS`, `ZONE_COLS`, `FRAME_AREA_M2`, `DENSITY_THRESHOLD`
- **Behavior & Alerts:** `CROWD_THRESHOLD`, `SURGE_RATE_THRESHOLD`, `SURGE_WINDOW_FRAMES`, `VELOCITY_THRESHOLD`, `PANIC_VELOCITY`, `ALERT_COOLDOWN_SEC`
- **Dashboard & Output:** `FLASK_HOST`, `FLASK_PORT`, `DASHBOARD_JPEG_EVERY_N`, `DASHBOARD_JPEG_QUALITY`, `LOG_FILE`, `REPORT_DIR`

See [docs/TUNING.md](docs/TUNING.md) for FPS optimization tips on laptops, workstations, Raspberry Pi 5, and NVIDIA Jetson devices.

---

## Dashboard Endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/` | `GET` | Live monitoring dashboard |
| `/video_feed` | `GET` | MJPEG annotated video stream |
| `/api/stats` | `GET` | Current count, unique total, density, alert state, zones, FPS |
| `/api/history` | `GET` | Recent alert records (`?n=50`) |
| `/api/threshold` | `POST` | Update crowd alert threshold at runtime |
| `/api/settings` | `GET` / `POST` | Read or update SMS/Email settings (persisted to `.env`) |
| `/api/export` | `GET` | Download `crowd_events.csv` |
| `/api/report` | `GET` | Download generated HTML summary report |
| `/api/report_stats` | `GET` | Aggregated alert statistics JSON |

---

## Running Tests

```bash
python -m unittest discover -s tests -v
```

---

## Documentation

For detailed architecture diagrams, pipeline design, API specifications, and ethics/calibration notes, see [docs/TECHNICAL_REPORT.md](docs/TECHNICAL_REPORT.md) and [docs/TUNING.md](docs/TUNING.md).
