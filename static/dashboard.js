/**
 * dashboard.js – CrowdGuard live dashboard logic
 *
 * Responsibilities:
 *  • Poll /api/stats every second → update all UI elements
 *  • Poll /api/history every 5s  → refresh alert table
 *  • Drive Chart.js people-count trend graph
 *  • Show/hide alert banner and behavior toasts
 *  • Render zone density grid dynamically
 */

// ─── Chart.js setup ──────────────────────────────────────────
const MAX_CHART_POINTS = 60;   // 60 seconds of history
const chartData = {
  labels: [],
  datasets: [{
    label: "People Count",
    data: [],
    borderColor: "#3b82f6",
    backgroundColor: "rgba(59,130,246,0.08)",
    borderWidth: 2,
    pointRadius: 2,
    tension: 0.4,
    fill: true,
  }, {
    label: "Threshold",
    data: [],
    borderColor: "rgba(220,38,38,0.55)",
    borderWidth: 1.5,
    borderDash: [6, 3],
    pointRadius: 0,
    fill: false,
  }]
};

const ctx = document.getElementById("countChart").getContext("2d");
const countChart = new Chart(ctx, {
  type: "line",
  data: chartData,
  options: {
    responsive: true,
    maintainAspectRatio: false,
    animation: { duration: 300 },
    scales: {
      x: {
        ticks: { color: "#94a3b8", font: { size: 10 }, maxTicksLimit: 8 },
        grid: { color: "rgba(0,0,0,0.05)" },
      },
      y: {
        beginAtZero: true,
        ticks: { color: "#94a3b8", font: { size: 10 }, stepSize: 1 },
        grid: { color: "rgba(0,0,0,0.06)" },
      }
    },
    plugins: {
      legend: { labels: { color: "#64748b", font: { size: 11 } } },
      tooltip: {
        backgroundColor: "#1e293b",
        titleColor: "#fff",
        bodyColor: "#e2e8f0",
        borderColor: "rgba(0,0,0,0.1)",
        borderWidth: 1,
      }
    }
  }
});

// ─── Clock ───────────────────────────────────────────────────
function updateClock() {
  document.getElementById("clockDisplay").textContent =
    new Date().toLocaleTimeString("en-IN", { hour12: false });
}
setInterval(updateClock, 1000);
updateClock();

// ─── Threshold controls ───────────────────────────────────────
let currentThreshold = parseInt(
  document.getElementById("threshSlider").value
);

function updateThresholdLabel(val) {
  document.getElementById("threshLabel").textContent = val;
}

async function applyThreshold() {
  const val = parseInt(document.getElementById("threshSlider").value);
  try {
    const resp = await fetch("/api/threshold", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ threshold: val }),
    });
    const data = await resp.json();
    if (data.ok) {
      currentThreshold = val;
      showToast(`✓ Threshold set to ${val} people`, "success");
    }
  } catch (e) {
    showToast("Failed to update threshold", "error");
  }
}

// ─── Stats polling (1 second) ─────────────────────────────────
async function fetchStats() {
  try {
    const resp = await fetch("/api/stats");
    if (!resp.ok) return;
    const s = await resp.json();
    applyStats(s);
  } catch (_) { }
}

function applyStats(s) {
  // ── Status dot ──────────────────────────────────────────────
  const dot = document.getElementById("statusDot");
  const label = document.getElementById("statusLabel");
  if (s.alert_active) {
    dot.className = "status-dot alert";
    label.textContent = "ALERT ACTIVE";
  } else {
    dot.className = "status-dot";
    label.textContent = "System Online";
  }

  // ── Metric cards ────────────────────────────────────────────
  setEl("metCount", s.count);
  setEl("metUnique", `Session: ${s.total_unique}`);
  setEl("metDensity", s.max_density.toFixed(2));
  setEl("metFps", s.fps.toFixed(1));
  setEl("fpsBadge", `${s.fps.toFixed(1)} FPS`);

  // Density bar (0–2.0 scale capped at 100%)
  const densityPct = Math.min((s.max_density / 2.0) * 100, 100);
  document.getElementById("densityBar").style.width = densityPct + "%";

  // Alert card
  const alertVal = document.getElementById("metAlert");
  const alertReason = document.getElementById("metAlertReason");
  if (s.alert_active) {
    alertVal.textContent = s.alert_severity.toUpperCase();
    alertVal.className = "metric-value alert-value alerting";
    alertReason.textContent = s.alert_reason.substring(0, 60);
    document.getElementById("alertBanner").style.display = "flex";
    document.getElementById("alertText").textContent =
      `${s.alert_severity.toUpperCase()}: ${s.alert_reason}`;
  } else {
    alertVal.textContent = "NORMAL";
    alertVal.className = "metric-value alert-value";
    alertReason.textContent = "";
    document.getElementById("alertBanner").style.display = "none";
  }

  // ── Count chart ─────────────────────────────────────────────
  const now = new Date().toLocaleTimeString("en-IN", {
    hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false
  });
  chartData.labels.push(now);
  chartData.datasets[0].data.push(s.count);
  chartData.datasets[1].data.push(currentThreshold);
  if (chartData.labels.length > MAX_CHART_POINTS) {
    chartData.labels.shift();
    chartData.datasets[0].data.shift();
    chartData.datasets[1].data.shift();
  }
  countChart.update("none");   // no animation for real-time feel

  // ── Zone grid ────────────────────────────────────────────────
  renderZones(s.zones);

  // ── Behavior toasts ──────────────────────────────────────────
  if (s.behavior_flags && s.behavior_flags.length > 0) {
    showBehaviorToast(s.behavior_flags[0]);
  }
}

// ─── Zone renderer ───────────────────────────────────────────
function renderZones(zones) {
  if (!zones || zones.length === 0) return;
  const grid = document.getElementById("zoneGrid");
  if (grid.children.length !== zones.length) {
    grid.innerHTML = "";
    zones.forEach(z => {
      const cell = document.createElement("div");
      cell.className = "zone-cell";
      cell.id = `zone-${z.id}`;
      cell.innerHTML = `
        <div class="zone-id">${z.id}</div>
        <div class="zone-count">0</div>
        <div class="zone-dens">0.00/m²</div>
      `;
      grid.appendChild(cell);
    });
  }
  zones.forEach(z => {
    const cell = document.getElementById(`zone-${z.id}`);
    if (!cell) return;
    cell.querySelector(".zone-count").textContent = z.count;
    cell.querySelector(".zone-dens").textContent = `${z.density.toFixed(2)}/m²`;
    // Update class
    if (z.overcrowded) {
      cell.className = "zone-cell overcrowded";
    } else if (z.density > 0.25) {
      cell.className = "zone-cell moderate";
    } else {
      cell.className = "zone-cell safe";
    }
  });
}

// ─── Alert history polling (5 seconds) ───────────────────────
async function fetchHistory() {
  try {
    const resp = await fetch("/api/history?n=50");
    if (!resp.ok) return;
    const events = await resp.json();
    renderHistory(events);
  } catch (_) { }
}

function renderHistory(events) {
  const tbody = document.getElementById("alertBody");
  if (events.length === 0) {
    tbody.innerHTML = `<tr><td colspan="5" class="empty-row">No alerts yet.</td></tr>`;
    return;
  }
  tbody.innerHTML = events.map(e => {
    const sevClass = `sev-${(e.severity || "").toLowerCase()}`;
    return `<tr>
      <td>${e.timestamp || ""}</td>
      <td>${e.event_type || ""}</td>
      <td>${e.count ?? ""}</td>
      <td>${e.zone || "–"}</td>
      <td class="${sevClass}">${(e.severity || "").toUpperCase()}</td>
    </tr>`;
  }).join("");
}

// ─── Behavior / generic toast ────────────────────────────────
let _toastTimer = null;
let _lastToastMsg = "";

function showBehaviorToast(msg) {
  if (msg === _lastToastMsg) return;   // suppress duplicates
  _lastToastMsg = msg;
  const toast = document.getElementById("behaviorToast");
  toast.textContent = `⚠ ${msg}`;
  toast.style.display = "block";
  clearTimeout(_toastTimer);
  _toastTimer = setTimeout(() => {
    toast.style.display = "none";
    _lastToastMsg = "";
  }, 5000);
}

function showToast(msg, type = "info") {
  const toast = document.getElementById("behaviorToast");
  toast.textContent = msg;
  toast.style.background = type === "error"
    ? "#dc2626" : "#16a34a";
  toast.style.display = "block";
  clearTimeout(_toastTimer);
  _toastTimer = setTimeout(() => { toast.style.display = "none"; }, 3000);
}

// ─── Chart clear ────────────────────────────────────────────
function clearChart() {
  chartData.labels = [];
  chartData.datasets.forEach(d => d.data = []);
  countChart.update();
}

// ─── Helpers ────────────────────────────────────────────────
function setEl(id, val) {
  const el = document.getElementById(id);
  if (el) el.textContent = val;
}

// ─── Start polling loops ──────────────────────────────────────
fetchStats();
fetchHistory();
setInterval(fetchStats, 1000);
setInterval(fetchHistory, 5000);

// ─── Settings Modal ────────────────────────────────────────────
const _overlay = document.getElementById("settingsOverlay");

async function openSettings() {
  try {
    const resp = await fetch("/api/settings");
    if (resp.ok) {
      const s = await resp.json();
      document.getElementById("toNumber").value = s.to_number || "";
      document.getElementById("alertEmailTo").value = s.alert_email_to || "";
      document.getElementById("smtpUser").value = s.smtp_user || "";
      document.getElementById("smtpPassword").value = s.smtp_password || "";
      document.getElementById("enableSms").checked = !!s.enable_sms;
      document.getElementById("enableEmail").checked = !!s.enable_email;
      toggleSmsFields();
      toggleEmailFields();
    }
  } catch (_) { }
  _overlay.classList.add("open");
  document.body.style.overflow = "hidden";   // prevent background scroll
}

function closeSettings() {
  _overlay.classList.remove("open");
  document.body.style.overflow = "";
}

function closeSettingsOnOverlay(event) {
  // Only close when clicking the dark backdrop, not the card itself
  if (event.target === _overlay) closeSettings();
}

function toggleSmsFields() {
  const enabled = document.getElementById("enableSms").checked;
  document.getElementById("smsFields").classList.toggle("collapsed", !enabled);
}

function toggleEmailFields() {
  const enabled = document.getElementById("enableEmail").checked;
  document.getElementById("emailFields").classList.toggle("collapsed", !enabled);
}

async function saveSettings() {
  const btn = document.getElementById("saveSettingsBtn");
  const txt = document.getElementById("saveBtnText");
  txt.textContent = "Saving…";
  btn.disabled = true;

  const payload = {
    to_number: document.getElementById("toNumber").value.trim(),
    alert_email_to: document.getElementById("alertEmailTo").value.trim(),
    smtp_user: document.getElementById("smtpUser").value.trim(),
    smtp_password: document.getElementById("smtpPassword").value,   // raw
    enable_sms: document.getElementById("enableSms").checked,
    enable_email: document.getElementById("enableEmail").checked,
  };

  try {
    const resp = await fetch("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await resp.json();
    if (data.ok) {
      showToast("✓ Settings saved successfully", "success");
      closeSettings();
    } else {
      showToast("Failed to save settings", "error");
    }
  } catch (e) {
    showToast("Network error – could not save settings", "error");
  } finally {
    txt.textContent = "💾 Save Settings";
    btn.disabled = false;
  }
}

// Close modal with Escape key
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && _overlay.classList.contains("open")) {
    closeSettings();
  }
});
