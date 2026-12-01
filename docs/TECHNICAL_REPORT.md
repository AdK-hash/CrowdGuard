# CrowdGuard — Technical Report

## Abstract

Crowd management is essential for safety in transportation hubs, shopping centres, and large public venues. Manual monitoring of CCTV feeds is labour-intensive and error-prone. **CrowdGuard** is a real-time AI-based crowd detection, density analysis, and alerting system built with computer vision and deep learning.

The system accepts video from a **webcam, RTSP stream, or video file**. Each frame is processed by an **Ultralytics YOLO** model (configurable **YOLO11** or **YOLOv8** weights) to detect persons (COCO class `"person"`). A lightweight **IoU-based multi-object tracker** (`CrowdTracker`) assigns persistent IDs and estimates per-track velocity. Each frame is divided into a configurable **grid of zones** (`ZONE_ROWS × ZONE_COLS`), where crowd density (`people/m²`) is computed from a calibrated ground area (`FRAME_AREA_M2`). **Behaviour analysis** detects head-count surges, rapid collective movement, and high-velocity panic conditions.

Alerts are raised when global person count reaches `CROWD_THRESHOLD`, any zone reaches `DENSITY_THRESHOLD`, or a high/critical behaviour event is triggered. Notifications include an on-frame warning overlay, optional local alarm audio, CSV event logging, HTML summary reports, and optional Twilio SMS, Twilio voice calls, SMTP email, and Telegram alerts. A **Flask** web dashboard streams live MJPEG video, metrics, zone densities, and runtime configuration endpoints.

**Keywords:** Crowd monitoring, YOLO, object tracking, density estimation, Flask, real-time alerts.

---

## Table of Contents

1. [Introduction](#1-introduction)
2. [Literature Survey](#2-literature-survey)
3. [Proposed System](#3-proposed-system)
4. [System Design](#4-system-design)
5. [System Requirements](#5-system-requirements)
6. [Solution Methodology](#6-solution-methodology)
7. [Implementation](#7-implementation)
8. [Design Goals](#8-design-goals)
9. [Results and Discussion](#9-results-and-discussion)
10. [Conclusion and Future Scope](#10-conclusion-and-future-scope)
11. [References](#references)
12. [Appendix A — Main Pipeline](#appendix-a--main-pipeline)
13. [Appendix B — Configuration & CLI](#appendix-b--configuration-reference-and-cli)
14. [Appendix C — Flask Dashboard API](#appendix-c--flask-dashboard-api-summary)
15. [Appendix D — Sample CSV Format](#appendix-d--sample-eventscsv-format)
16. [Appendix E — Ethics, Limitations, and Privacy](#appendix-e--ethics-limitations-and-privacy)

---

## List of Abbreviations

| Abbreviation | Description |
|---|---|
| AI | Artificial Intelligence |
| API | Application Programming Interface |
| BGR | Blue–Green–Red (colour order in OpenCV) |
| CNN | Convolutional Neural Network |
| CPU | Central Processing Unit |
| CUDA | Compute Unified Device Architecture (NVIDIA GPU) |
| CV | Computer Vision |
| DFD | Data Flow Diagram |
| FPS | Frames Per Second |
| GPU | Graphics Processing Unit |
| HTML | HyperText Markup Language |
| HTTP | Hypertext Transfer Protocol |
| IoU | Intersection over Union |
| JPEG | Joint Photographic Experts Group |
| MJPEG | Motion JPEG |
| NMS | Non-Maximum Suppression |
| RTSP | Real Time Streaming Protocol |
| SMTP | Simple Mail Transfer Protocol |
| UI | User Interface |
| YOLO | You Only Look Once (object detector family) |

---

## 1. Introduction

Crowd management is critical in railway stations, malls, airports, and public events. Conventional surveillance depends on human operators watching multiple feeds simultaneously, which is fatiguing and prone to delayed detection under stress.

**CrowdGuard** automates person detection, tracking, zone-wise density estimation, behaviour heuristics, and multi-channel alerting, paired with a Flask dashboard for live monitoring. The system is implemented in **Python 3.10+** using OpenCV, PyTorch, Ultralytics YOLO, and Flask.

### 1.1 Problem Statement

Manual crowd monitoring does not scale; operators may miss rapid crowd build-up or sudden anomalous movement. An automated system that flags threshold breaches and logs events enables faster situational awareness and response.

### 1.2 Objectives

- Detect persons in each video frame using a YOLO-based detector.
- Track persons across frames with persistent IDs and estimate velocity for behaviour rules.
- Compute per-zone density and global count against configurable limits.
- Emit alerts (visual overlay, audible alarm, CSV/HTML logs, and optional remote notifications).
- Provide a live web dashboard with real-time metrics, charts, and runtime threshold controls.

### 1.3 Scope

The system targets single-source real-time processing, configurable heuristic alerting, and single-host deployment (with LAN/browser access to the dashboard). Multi-camera fusion and distributed cloud scaling are documented under future work.

---

## 2. Literature Survey

- **Object detection:** Redmon et al. introduced YOLO for single-pass real-time object detection [1]. Later iterations (YOLOv8, YOLO11) improved accuracy-per-FLOP through updated backbones and anchor-free heads via Ultralytics [2].
- **Crowd density:** Density-map regression models such as MCNN [8] estimate counts in ultra-dense scenes. CrowdGuard uses explicit bounding-box detection paired with spatial grid density for clear, zone-level interpretability.
- **Tracking:** Multi-object tracking associates detections across frames via IoU matching and motion models. CrowdGuard implements a zero-overhead greedy IoU tracker with rolling centroid history in `core/tracker.py`.
- **Behaviour heuristics:** Rather than training a heavy action-recognition network, CrowdGuard evaluates frame-to-frame count surges and average track speed thresholds [9].
- **Web dashboards:** Flask with MJPEG multipart streaming provides low-latency browser visibility without requiring specialized client software.

---

## 3. Proposed System

### 3.1 Pipeline Overview

CrowdGuard is structured as a modular real-time pipeline:

`VideoSource` → `PersonDetector (YOLO)` → `CrowdTracker` → `ZoneAnalyzer` → `BehaviorAnalyzer` → `AlertManager` → `Visualization (OpenCV + optional Heatmap)` → `Flask SharedState / Notifier`

| Check | Condition |
|---|---|
| Global count | `count >= CROWD_THRESHOLD` |
| Zone density | Zone density `>= DENSITY_THRESHOLD` people/m² |
| Behaviour | `SURGE`, `RAPID_MOVEMENT`, or `PANIC` (gated by `MOTION_ALERT_MIN_PEOPLE` for speed checks) |

A configurable cooldown (`ALERT_COOLDOWN_SEC`) prevents repeated notification spam while alerts remain active.

### 3.2 Advantages

- Automates continuous person detection, counting, and zone monitoring.
- Configurable model scale (`nano` through `xlarge`) for edge or GPU hardware.
- Multi-channel alerting (on-frame overlay, WAV alarm, CSV/HTML reports, Twilio SMS & Voice, SMTP email, Telegram).
- Live web dashboard with runtime threshold and contact updates.

### 3.3 Limitations

- GPU acceleration is recommended for high FPS; CPU-only inference runs at lower frame rates.
- Density accuracy (`people/m²`) depends on calibrating `FRAME_AREA_M2` to the camera's real field of view.
- Heavy occlusion in ultra-dense crowds can reduce detector recall and cause tracker ID switches.
- Heuristic behaviour rules are decision-support aids and not a substitute for certified safety instrumentation.

---

## 4. System Design

### 4.1 Logical Layers

1. **Input Layer (`utils/video_source.py`):** Threaded frame reader (`VideoSource`) supporting webcam indices, RTSP streams, and video files with optional width resizing (`RESIZE_WIDTH`).
2. **Detection Layer (`core/detector.py`):** Wraps `ultralytics.YOLO`, filters COCO class `0` (`person`), supports Conv+BN fusion (`YOLO_FUSE`) and CUDA FP16 (`YOLO_FP16`).
3. **Tracking Layer (`core/tracker.py`):** Greedy IoU matching across consecutive frames, maintaining `TrackHistory` (rolling centroid deque) and instantaneous px/frame velocity.
4. **Analysis Layer (`core/zone_analyzer.py`, `core/behavior.py`, `core/heatmap.py`):** Grid-based density calculation, surge/velocity anomaly checks, and optional Gaussian heatmap accumulation.
5. **Alert Layer (`alerts/`):** Evaluates thresholds, renders warning overlays, logs CSV events (`EventLogger`), generates HTML/SMS summaries (`report_generator`), plays audio (`SoundAlert`), and dispatches outbound messages (`Notifier` / `SmsNotifier`).
6. **Presentation Layer (`app.py`, `templates/`, `static/`):** Optional local OpenCV window, optional AVI recording, and a threaded Flask server serving MJPEG video and JSON APIs.

### 4.2 Data Flow

- **In-process:** Typed dataclasses (`DetectionResult`, `TrackState`, `ZoneInfo`, `BehaviorEvent`, `AlertState`) flow per frame through the main loop in `main.py`.
- **Dashboard sync:** Latest JPEG frame bytes (sampled every `DASHBOARD_JPEG_EVERY_N` frames) and live metrics are written to `app.state` (`SharedState`) under a `threading.Lock`.
- **Persistence:** Alert events append to `logs/events.csv`; an HTML summary report is saved to `logs/` on shutdown.

---

## 5. System Requirements

### 5.1 Hardware

| Component | Specification |
|---|---|
| CPU | Multi-core processor (x86_64 or ARM64 edge device) |
| RAM | 8 GB minimum; 16 GB recommended |
| GPU | NVIDIA CUDA GPU recommended for 30+ FPS (CPU fallback supported) |
| Input | USB webcam, RTSP IP camera, or video file |

### 5.2 Software

| Category | Stack |
|---|---|
| Language | Python 3.10+ |
| Vision & Deep Learning | OpenCV, NumPy, PyTorch, Ultralytics YOLO |
| Web & Visualization | Flask, Chart.js, Matplotlib, SciPy |
| Alerting & Audio | Twilio SDK, `requests`, `smtplib`, Pygame |
| Utilities | `python-dotenv`, `pandas`, `pytz`, `weasyprint` |

---

## 6. Solution Methodology

1. **Frame Acquisition:** A background thread in `VideoSource` decodes frames into a bounded queue. Live streams drop stale queued frames to minimize latency; finite video files preserve every frame and signal clean EOF when finished.
2. **Detection & Tracking:** `PersonDetector` runs YOLO inference at `YOLO_IMGSZ` and `CONFIDENCE_THRESHOLD`. `CrowdTracker` matches boxes via an IoU matrix (`min_iou=0.25`) and tracks active and unique session counts.
3. **Zone & Behaviour Analysis:** Each person centroid maps to a cell `(row, col)` in the `ZONE_ROWS × ZONE_COLS` grid. `BehaviorAnalyzer` checks count growth across `SURGE_WINDOW_FRAMES` and mean track velocity against `VELOCITY_THRESHOLD` and `PANIC_VELOCITY`.
4. **Alerting & Visualization:** `AlertManager` evaluates combined conditions, blends per-zone tints (`draw_zones`), draws bounding boxes and HUD metrics, updates Flask `SharedState`, and dispatches cooldown-gated notifications in daemon threads so the detection loop never blocks.

---

## 7. Implementation

Key modules in the repository:

- `main.py` — CLI argument parsing, component initialization, main processing loop, HUD rendering, periodic SMS summary thread, and shutdown report export.
- `config.py` — Central configuration with `.env` loading and CLI overrides.
- `core/detector.py` — YOLO model loading, CUDA/CPU detection, inference, and annotation.
- `core/tracker.py` — Vectorized `iou_matrix()` and `CrowdTracker` state management.
- `core/zone_analyzer.py` — Spatial grid partitioning, `people/m²` computation, and per-zone ROI blending.
- `core/heatmap.py` — Precomputed Gaussian kernel accumulation with exponential decay and JET colourmap blending.
- `core/behavior.py` — Stateful surge, rapid movement, and panic event detection.
- `alerts/alert_manager.py` — Threshold rules, red warning border/banner overlay, and notification orchestration.
- `alerts/sms_notifier.py` — Thread-safe Twilio SMS and TwiML voice call dispatcher with exponential backoff retries.
- `alerts/report_generator.py` — HTML summary report and `<= 160` char SMS digest formatter.
- `app.py` — Flask dashboard routes, MJPEG generator, runtime threshold API, and `.env`-backed settings API.

---

## 8. Design Goals

- **Real-time responsiveness:** Non-blocking video capture, non-blocking outbound notifications, configurable JPEG cadence (`DASHBOARD_JPEG_EVERY_N`), and FP16 GPU inference.
- **Modularity & testability:** Clean separation between vision, alerting, persistence, and web UI layers, covered by offline unit tests (`tests/`).
- **Operational transparency:** Clear textual alert reasons in the HUD, CSV logs, dashboard, and HTML reports.

---

## 9. Results and Discussion

### 9.1 Outputs

- **Live annotated feed:** Bounding boxes with track IDs and velocities (`#ID px`), colour-coded zone density cells (`green` / `orange` / `red`), optional Gaussian heatmap, top alert banner, and bottom HUD bar.
- **Web dashboard:** Real-time metrics cards, 60-second people-count trend chart against the active threshold line, dynamic zone grid, toast notifications, and downloadable CSV/HTML reports.

### 9.2 Verification

- **Unit tests:** Offline `unittest` suite (`tests/test_sms_notifier.py` and `tests/test_pipeline.py`) verifies Twilio retry logic, TwiML formatting, 160-character SMS bounds, HTML/summary stats generation, threshold severity logging, ROI zone blending, environment flag loading, and finite video EOF handling.
- **End-to-end execution:** Verified on CUDA (`yolo11n.pt`, FP16, `imgsz=512`) with video file input, heatmap overlay, CSV event logging, and automatic HTML report generation on exit.

---

## 10. Conclusion and Future Scope

CrowdGuard integrates YOLO-based person detection, IoU tracking, spatial zone density analysis, heuristic behaviour detection, multi-channel alerting, and a live Flask dashboard into a cohesive, deployable Python application.

### Future Scope

- Multi-camera person re-identification (Re-ID) and homography-calibrated ground-plane density.
- TensorRT / ONNX export automation for edge devices (Jetson / Raspberry Pi).
- WebSocket push updates (Flask-SocketIO) replacing 1-second HTTP polling.
- Role-based authentication and HTTPS/TLS termination for production deployments.
- Privacy-preserving face blurring prior to dashboard streaming.

---

## References

[1] J. Redmon and A. Farhadi, "YOLO9000: Better, Faster, Stronger," *IEEE CVPR*, 2017.  
[2] Ultralytics, "YOLOv8 / YOLO11 Documentation," https://docs.ultralytics.com  
[3] OpenCV Documentation, https://opencv.org  
[4] PyTorch Documentation, https://pytorch.org/docs  
[5] Flask Documentation, https://flask.palletsprojects.com  
[6] NumPy Documentation, https://numpy.org  
[7] A. B. Chan and N. Vasconcelos, "Counting People with Low-Level Features and Bayesian Regression," *IEEE TIP*, 2012.  
[8] Y. Zhang et al., "Single Image Crowd Counting via Multi-Column CNN," *IEEE CVPR*, 2016.  
[9] M. Shah, "Crowd Analysis," *ACM Computing Surveys*.  
[10] Twilio Documentation, https://www.twilio.com/docs  

---

## Appendix A — Main Pipeline

```text
initialize logging, EventLogger, Notifier, SoundAlert
detector      <- PersonDetector(model_size)
tracker       <- CrowdTracker(frame_rate=TARGET_FPS)
behavior      <- BehaviorAnalyzer()
alert_mgr     <- AlertManager(crowd_threshold, event_logger, notifier, sound_alert)
video         <- VideoSource(source, resize_w=RESIZE_WIDTH)
zone_analyzer <- ZoneAnalyzer(video.frame_w, video.frame_h)
optional heatmap / VideoWriter
if dashboard enabled:
    inject_components(event_logger, notifier, alert_mgr)
    run_dashboard()

while True:
    ret, frame <- video.read()
    if not ret or frame is None:
        if video.eof: break
        continue

    detections      <- detector.detect(frame)
    tracked         <- tracker.update(detections)
    centroids       <- tracker.get_centroids(tracked)
    velocities      <- tracker.get_velocities()
    current_count   <- len(tracked)

    zones           <- zone_analyzer.update(centroids)
    optional heatmap.update(centroids) & heatmap.render(frame)
    behavior_events <- behavior.update(current_count, velocities, centroids)

    frame           <- zone_analyzer.draw_zones(frame)
    frame           <- detector.annotate_frame(frame, tracked, labels)
    frame, state    <- alert_mgr.evaluate(frame, current_count, zones, behavior_events)
    frame           <- _draw_hud(frame, ...)

    update Flask SharedState (JPEG every N frames + metrics)
    optional VideoWriter.write(frame) / cv2.imshow
```

---

## Appendix B — Configuration Reference and CLI

### B.1 CLI Flags (`main.py`)

| Argument | Role |
|---|---|
| `--source` | Webcam index, RTSP URL, or video file path |
| `--model` | `nano` \| `small` \| `medium` \| `large` \| `xlarge` |
| `--threshold` | Global crowd count limit (`CROWD_THRESHOLD`) |
| `--no-display` | Disable OpenCV window |
| `--no-dashboard` | Disable Flask dashboard and skip per-frame JPEG encoding |
| `--heatmap` | Enable heatmap overlay |
| `--save` / `--no-save` | Enable or disable writing `OUTPUT_PATH` |
| `--sms`, `--call`, `--sms-report` | Enable Twilio SMS, voice call, or periodic SMS summary |
| `--debug` | Enable debug logging |

### B.2 Key `config.py` Settings

| Key | Meaning |
|---|---|
| `MODEL_SIZE`, `USE_YOLO11` | YOLO model variant and family (`yolo11*.pt` vs `yolov8*.pt`) |
| `CONFIDENCE_THRESHOLD`, `IOU_THRESHOLD` | Detection confidence floor and NMS IoU threshold |
| `YOLO_IMGSZ`, `YOLO_FP16`, `YOLO_MAX_DET`, `YOLO_FUSE` | Inference speed and precision tuning |
| `RESIZE_WIDTH` | Capture width resize target |
| `ZONE_ROWS`, `ZONE_COLS`, `FRAME_AREA_M2`, `DENSITY_THRESHOLD` | Zone grid dimensions and overcrowding threshold |
| `CROWD_THRESHOLD`, `SURGE_*`, `VELOCITY_*`, `PANIC_*`, `MOTION_ALERT_MIN_PEOPLE`, `ALERT_COOLDOWN_SEC` | Alert rules and cooldown |
| `DASHBOARD_JPEG_EVERY_N`, `DASHBOARD_JPEG_QUALITY` | Dashboard streaming bandwidth / CPU trade-off |
| `ENABLE_SOUND`, `ENABLE_SMS`, `ENABLE_EMAIL`, `ENABLE_TELEGRAM`, `ENABLE_CALL` | Notification channel switches |

---

## Appendix C — Flask Dashboard API Summary

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/` | Dashboard HTML |
| `GET` | `/video_feed` | MJPEG live stream |
| `GET` | `/api/stats` | JSON: count, density, alert state, zones, FPS |
| `GET` | `/api/history` | Recent alert rows (`?n=50`) |
| `GET` | `/api/sms_status` | Recent SMS / voice call send records |
| `POST` | `/api/send_report` | Trigger on-demand SMS summary report |
| `GET` | `/api/report` | Generated HTML summary report |
| `GET` | `/api/report_stats` | Aggregated alert statistics JSON |
| `GET` | `/api/export` | Download `crowd_events.csv` |
| `POST` | `/api/threshold` | Update runtime crowd limit (`{"threshold": N}`) |
| `GET` / `POST` | `/api/settings` | Read or update alert contact settings |

---

## Appendix D — Sample `events.csv` Format

Header:

```csv
timestamp,event_type,count,zone,description,severity
```

Illustrative rows:

```csv
2026-03-21 22:17:12 IST,HIGH_ALERT,34,"R1C0, R2C1",Crowd threshold exceeded: 34 people (limit: 10),high
2026-03-21 22:18:03 IST,HIGH_ALERT,3,,Crowd surge: +200% in 10 frames (now 3 people),high
```

---

## Appendix E — Ethics, Limitations, and Privacy

- **Authorized deployment:** Deploy surveillance analytics only where authorized and compliant with local laws and institutional policies.
- **Data minimization:** Event logs store aggregate counts, zone IDs, and alert descriptions rather than personal identities.
- **Human-in-the-loop:** Detection misses and false positives can occur under occlusion or poor lighting; CrowdGuard is designed to assist human operators rather than replace safety judgment.
- **Calibration & security:** Validate `FRAME_AREA_M2` against the camera's real ground coverage, keep credentials in `.env` (excluded from Git), and restrict dashboard network access behind a firewall or reverse proxy in production.
