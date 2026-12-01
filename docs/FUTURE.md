# Future Enhancement Scope

Planned and community-suggested improvements for CrowdGuard.

---

## 🔮 Short-Term (Next Release)

| Feature | Description |
|---|---|
| **Re-ID across cameras** | Multi-camera person re-identification using OSNet |
| **TensorRT auto-export** | One-command export to `.engine` for Jetson devices |
| **WebSocket push** | Replace polling with Socket.IO push for sub-100ms UI updates |
| **Mobile dashboard** | PWA-compatible responsive layout with push notifications |
| **Docker image** | `Dockerfile` + `docker-compose.yml` for instant deployment |

---

## 🛣️ Medium-Term

| Feature | Description |
|---|---|
| **Age & Gender estimation** | Secondary attribute model on detected persons |
| **Crowd flow direction** | Optical flow (Farneback) to visualise movement vectors |
| **Multi-zone thresholds** | Independent alert thresholds per zone (not just global) |
| **Database backend** | PostgreSQL / SQLite for persistent event storage |
| **REST API auth** | JWT-secured API endpoints for production use |
| **Alert escalation** | Tiered alerts: warning → critical → emergency with increasing urgency |
| **Pre-recorded video support** | Full batch processing mode with timeline scrubbing |

---

## 🚀 Long-Term / Research

| Feature | Description |
|---|---|
| **Crowd simulation integration** | Couple with agent-based simulation (Mesa) to predict crowd evolution |
| **3D density mapping** | Stereo / depth camera integration for volumetric crowd analysis |
| **GNN social distancing** | Graph Neural Network to detect unusual social clustering |
| **Predictive surge model** | LSTM forecaster trained on historical event data |
| **Federated learning** | On-device model fine-tuning with privacy (no video upload) |
| **Drone integration** | MAVLINK-compatible feed ingest from UAV cameras |
| **ONVIF PTZ control** | Automatically pan/tilt/zoom camera to focus on detected surge zone |

---

## 🔒 Security & Privacy

- **Face blurring** before frame is streamed to dashboard (GDPR compliance)
- **Frame retention policy** – configurable auto-delete after N hours
- **Role-based dashboard access** – viewer / operator / admin roles
- **End-to-end TLS** for RTSP and Flask dashboard
- **Audit log** – who changed thresholds, when

---

## 📦 Packaging

- `pyinstaller` single-file executable for non-technical operators
- `snap` / `flatpak` packaging for Linux edge devices
- HMI integration (SCADA) via MQTT for enterprise venues
