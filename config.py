"""
config.py – Central configuration for the Crowd Management System.
All tunable parameters are defined here. Override via .env or CLI args.
"""
import os
from dotenv import load_dotenv

load_dotenv()

# ─────────────────────────────────────────────────────────────
# MODEL SELECTION
# Options: "nano" (yolov8n), "small" (yolov8s), "medium" (yolov8m)
#          "large" (yolov8l), "xlarge" (yolov8x)
# Latest Ultralytics also supports YOLO11 weights (yolo11n, yolo11s …)
# Recommended: "small" for balanced speed/accuracy on GPU
#              "nano"  for edge devices (RPi 5, Jetson Nano)
# ─────────────────────────────────────────────────────────────
MODEL_SIZE = "nano"    # "nano" = fastest; "small"+ needs more GPU time
USE_YOLO11 = True      # Set False to use YOLOv8 (often a bit faster than 11)

# Weight filenames (auto-downloaded on first run)
YOLO_WEIGHTS = {
    "nano":   "yolo11n.pt"  if USE_YOLO11 else "yolov8n.pt",
    "small":  "yolo11s.pt"  if USE_YOLO11 else "yolov8s.pt",
    "medium": "yolo11m.pt"  if USE_YOLO11 else "yolov8m.pt",
    "large":  "yolo11l.pt"  if USE_YOLO11 else "yolov8l.pt",
    "xlarge": "yolo11x.pt"  if USE_YOLO11 else "yolov8x.pt",
}

MODELS_DIR = os.path.join(os.path.dirname(__file__), "weights")
os.makedirs(MODELS_DIR, exist_ok=True)

# ─────────────────────────────────────────────────────────────
# DETECTION PARAMETERS
# ─────────────────────────────────────────────────────────────
CONFIDENCE_THRESHOLD = 0.25   # Min detection confidence  (0–1) - lower = more detections
IOU_THRESHOLD        = 0.45   # NMS IoU threshold          (0–1)
PERSON_CLASS_ID      = 0      # COCO class id for "person"

# YOLO inference (GPU): FP16 is faster and uses less VRAM; ignored on CPU
YOLO_FP16   = True
YOLO_IMGSZ  = 512              # 640 = sharper; 416–512 = noticeably faster FPS
YOLO_MAX_DET = 50              # Cap detections (lower = faster NMS in busy scenes)
YOLO_FUSE   = True             # Fuse Conv+BN in weights (free speedup on GPU/CPU)

# Log once per N seconds: mean ms spent in YOLO vs rest of loop (0 = off)
LOG_PERF_INTERVAL_SEC = 0

# ─────────────────────────────────────────────────────────────
# VIDEO / PERFORMANCE
# ─────────────────────────────────────────────────────────────
VIDEO_SOURCE   = 0            # 0 = webcam | RTSP URL | file path
RESIZE_WIDTH   = 512          # Match YOLO_IMGSZ for best FPS (use 640 if you need detail)
TARGET_FPS     = 30           # Target processing FPS
DISPLAY_WINDOW = True         # Show OpenCV window
SAVE_OUTPUT    = False        # True = write OUTPUT_PATH (hurts FPS; use when recording)
OUTPUT_PATH    = "output.avi" # Output video file path

# Dashboard: full JPEG encode every frame is expensive; push video every N frames (metrics still every frame)
DASHBOARD_JPEG_EVERY_N = 3    # 1 = every frame, 2 ≈ halves JPEG cost
DASHBOARD_JPEG_QUALITY = 70   # Lower = faster encode, smaller images (1–100)

# ─────────────────────────────────────────────────────────────
# ZONE ANALYSIS
# ─────────────────────────────────────────────────────────────
ZONE_ROWS        = 3          # Grid rows
ZONE_COLS        = 4          # Grid columns
FRAME_AREA_M2    = 50.0       # Real-world area covered by camera (m²)
DENSITY_THRESHOLD = 1.5       # People per m² → overcrowding flag

# ─────────────────────────────────────────────────────────────
# HEATMAP
# ─────────────────────────────────────────────────────────────
HEATMAP_OPACITY  = 0.45       # Blend alpha (0=invisible, 1=full)
HEATMAP_DECAY    = 0.92       # Frame-to-frame decay (lower = faster fade)
HEATMAP_RADIUS   = 30         # Gaussian kernel radius in pixels

# ─────────────────────────────────────────────────────────────
# CROWD THRESHOLDS & ALERTS
# ─────────────────────────────────────────────────────────────
CROWD_THRESHOLD      = 10     # Alert when ≥ N people in frame
SURGE_RATE_THRESHOLD = 0.30   # 30% count increase in SURGE_WINDOW frames
SURGE_WINDOW_FRAMES  = 10
VELOCITY_THRESHOLD   = 80.0   # px/frame avg – rapid movement
PANIC_VELOCITY       = 120.0  # px/frame avg – panic cluster
# Speed-based alerts (rapid/panic) use noisy bbox motion; with 1–2 people jitter
# often exceeds VELOCITY_THRESHOLD. Only evaluate when count >= this.
MOTION_ALERT_MIN_PEOPLE = 3
ALERT_COOLDOWN_SEC   = 15     # Min seconds between repeat alerts

# ─────────────────────────────────────────────────────────────
# ALERT CHANNELS  (enable/disable independently)
# ─────────────────────────────────────────────────────────────
ENABLE_SOUND    = os.getenv("ENABLE_SOUND", "true").lower() == "true"
ENABLE_SMS      = os.getenv("ENABLE_SMS", "false").lower() == "true"       # Requires Twilio credentials in .env
ENABLE_EMAIL    = os.getenv("ENABLE_EMAIL", "false").lower() == "true"     # Requires SMTP credentials in .env
ENABLE_TELEGRAM = os.getenv("ENABLE_TELEGRAM", "false").lower() == "true"  # Requires Telegram bot token in .env

# ─────────────────────────────────────────────────────────────
# VOICE CALL ALERTS  (Twilio Voice / TwiML)
# ─────────────────────────────────────────────────────────────
ENABLE_CALL       = os.getenv("ENABLE_CALL", "false").lower() == "true"
CALL_MIN_SEVERITY = os.getenv("CALL_MIN_SEVERITY", "high")  # high | critical

# ─────────────────────────────────────────────────────────────
# SMS REPORT  (periodic summary sent via SMS)
# ─────────────────────────────────────────────────────────────
SMS_REPORT_ENABLED      = os.getenv("SMS_REPORT_ENABLED", "false").lower() == "true"
SMS_REPORT_INTERVAL_SEC = int(os.getenv("SMS_REPORT_INTERVAL_SEC", 300))  # 5 min

# ─────────────────────────────────────────────────────────────
# REPORT OUTPUT
# ─────────────────────────────────────────────────────────────
REPORT_DIR = os.path.join(os.path.dirname(__file__), "logs")

# ─────────────────────────────────────────────────────────────
# TWILIO
# ─────────────────────────────────────────────────────────────
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN  = os.getenv("TWILIO_AUTH_TOKEN", "")
TWILIO_FROM        = os.getenv("TWILIO_FROM_NUMBER", "")
TWILIO_TO          = os.getenv("TWILIO_TO_NUMBER", "")

# ─────────────────────────────────────────────────────────────
# SMTP EMAIL
# ─────────────────────────────────────────────────────────────
SMTP_HOST     = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT     = int(os.getenv("SMTP_PORT", 587))
SMTP_USER     = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
ALERT_EMAIL_TO = os.getenv("ALERT_EMAIL_TO", "")

# ─────────────────────────────────────────────────────────────
# TELEGRAM
# ─────────────────────────────────────────────────────────────
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID   = os.getenv("TELEGRAM_CHAT_ID", "")

# ─────────────────────────────────────────────────────────────
# FLASK DASHBOARD
# ─────────────────────────────────────────────────────────────
FLASK_HOST       = "0.0.0.0"
FLASK_PORT       = 5000
FLASK_SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "crowd-mgmt-secret-2026")
MAX_HISTORY_ROWS = 200        # Max alert rows kept in memory

# ─────────────────────────────────────────────────────────────
# LOGGING
# ─────────────────────────────────────────────────────────────
LOGS_DIR = os.path.join(os.path.dirname(__file__), "logs")
os.makedirs(LOGS_DIR, exist_ok=True)
LOG_FILE = os.path.join(LOGS_DIR, "events.csv")
