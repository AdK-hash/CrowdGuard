# Performance Tuning Guide

Tips for achieving 20–30 FPS on edge and GPU hardware.

---

## 1. Model Selection
- **RPi 5 / Jetson Nano** → always use `--model nano` (`yolo11n.pt`)  
  Expect ~12–18 FPS on CPU, ~20–25 FPS with Jetson GPU.
- **Jetson Xavier / Modern GPU** → use `--model small` for 30+ FPS.
- Export to ONNX or TensorRT for 2–4× speedup on Jetson:
  ```python
  from ultralytics import YOLO
  model = YOLO("yolo11n.pt")
  model.export(format="engine", half=True)  # TensorRT FP16
  ```
  Then use `yolo11n.engine` as the weight path in `config.py`.

---

## 2. Frame Resizing
Lower `RESIZE_WIDTH` in `config.py` for faster inference:
```
640 px → full quality  (default)
480 px → ~30% faster on CPU
416 px → recommended for edge
320 px → fastest, slight accuracy loss
```

---

## 3. FP16 / Half Precision (GPU)
FP16 is **automatically enabled** for CUDA devices in `detector.py`.  
On Jetson use TensorRT export (see §1). On CPU, FP16 is ignored.

---

## 4. Reduce Zone Complexity
Fewer zones = less CPU overhead per frame:
```python
ZONE_ROWS = 2
ZONE_COLS = 3
```

---

## 5. Heatmap Decay Tuning
A higher `HEATMAP_DECAY` value (closer to 1.0) keeps the heatmap
visible longer but costs nothing extra in processing.  
Disable entirely by not passing `--heatmap` flag.

---

## 6. Alert Cooldown
Increase `ALERT_COOLDOWN_SEC` to reduce notification overhead on
slow connections (especially Twilio / email):
```python
ALERT_COOLDOWN_SEC = 30  # one alert per 30 seconds max
```

---

## 7. Thread Buffer Size
In `utils/video_source.py`, `buffer_size=4` (default) keeps latency
under 2 frames. Reduce to `2` on low-RAM devices (RPi).

---

## 8. Dashboard Refresh Rate
The Flask MJPEG stream caps at 30 FPS. On slow networks, reduce
quality in `main.py`:
```python
cv2.IMWRITE_JPEG_QUALITY, 60   # lower = smaller payload
```

---

## 9. Disable OpenCV Window
On servers and RPi running headless, always use `--no-display`.
The OpenCV GUI adds ~5ms overhead per frame from the display driver.

---

## 10. RTSP Buffer Size
For RTSP streams, add `CAP_PROP_BUFFERSIZE` tuning in `video_source.py`:
```python
self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # minimal buffer = low latency
```
