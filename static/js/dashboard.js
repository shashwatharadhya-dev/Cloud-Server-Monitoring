(() => {
  "use strict";

  const REFRESH_MS = 2000;
  const HISTORY_SIZE = 60;
  let paused = false;
  let refreshTimer;
  let toastTimer;
  let resourceChart;
  let networkChart;
  const labels = [];
  const resourceData = { cpu: [], memory: [] };
  const networkData = { upload: [], download: [] };

  const byId = (id) => document.getElementById(id);
  const clampPercent = (value) => Math.min(100, Math.max(0, value));

  function formatBytes(bytes) {
    if (!Number.isFinite(bytes) || bytes < 0) return "--";
    if (bytes < 1024) return `${bytes.toFixed(0)} B`;
    const units = ["KB", "MB", "GB", "TB", "PB"];
    let value = bytes / 1024;
    let unitIndex = 0;
    while (value >= 1024 && unitIndex < units.length - 1) {
      value /= 1024;
      unitIndex += 1;
    }
    return `${value.toFixed(value >= 100 ? 0 : 1)} ${units[unitIndex]}`;
  }

  function formatSpeed(bytesPerSecond) {
    return `${formatBytes(bytesPerSecond)}/s`;
  }

  function formatUptime(seconds) {
    const days = Math.floor(seconds / 86400);
    const hours = Math.floor((seconds % 86400) / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    const parts = [];
    if (days) parts.push(`${days}d`);
    parts.push(`${hours}h`, `${minutes}m`);
    return parts.join(" ");
  }

  async function getJson(path) {
    const response = await fetch(path, { headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error(`${path} returned HTTP ${response.status}`);
    return response.json();
  }

  function showError(error) {
    const toast = byId("error-toast");
    toast.textContent = `Unable to load current server metrics: ${error.message}`;
    toast.classList.add("visible");
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => toast.classList.remove("visible"), 5000);
    setConnection(false);
  }

  function setConnection(online, degraded = false) {
    const label = byId("connection-status");
    label.textContent = online ? (degraded ? "Degraded" : "Online") : "Connection lost";
    [byId("connection-dot"), byId("sidebar-status-dot"), byId("footer-status-dot")].forEach((dot) => {
      dot.classList.toggle("online", online && !degraded);
      dot.classList.toggle("warning", online && degraded);
    });
  }

  function setMetric(id, progressId, value) {
    const safeValue = Number.isFinite(value) ? value : 0;
    byId(id).textContent = safeValue.toFixed(1);
    byId(progressId).style.width = `${clampPercent(safeValue)}%`;
  }

  function setThresholdState(id, value, threshold) {
    const element = byId(id);
    const warning = value >= threshold;
    element.textContent = warning ? "High" : "Normal";
    element.classList.toggle("warning", warning);
  }

  function updateAlerts(alerts) {
    const list = byId("alerts-list");
    const count = alerts.length;
    byId("alert-count").textContent = String(count);
    byId("alert-count").classList.toggle("has-alerts", count > 0);
    byId("sidebar-alert-count").textContent = String(count);
    list.replaceChildren();
    if (count === 0) {
      const empty = document.createElement("div");
      empty.className = "empty-state";
      empty.innerHTML = '<span class="check-mark">✓</span><span>All systems operating normally</span>';
      list.appendChild(empty);
      return;
    }
    alerts.forEach((alert) => {
      const item = document.createElement("div");
      item.className = "alert-item";
      const dot = document.createElement("i");
      const message = document.createElement("span");
      message.textContent = alert.message;
      item.append(dot, message);
      list.appendChild(item);
    });
  }

  function addChartPoint(metrics) {
    const date = new Date(metrics.timestamp);
    labels.push(date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }));
    resourceData.cpu.push(metrics.cpu.percent);
    resourceData.memory.push(metrics.memory.percent);
    networkData.upload.push(metrics.network.upload_bytes_per_sec);
    networkData.download.push(metrics.network.download_bytes_per_sec);
    [labels, resourceData.cpu, resourceData.memory, networkData.upload, networkData.download].forEach((series) => {
      if (series.length > HISTORY_SIZE) series.shift();
    });
    if (resourceChart) {
      resourceChart.data.labels = labels;
      resourceChart.data.datasets[0].data = resourceData.cpu;
      resourceChart.data.datasets[1].data = resourceData.memory;
      resourceChart.update("none");
    }
    if (networkChart) {
      networkChart.data.labels = labels;
      networkChart.data.datasets[0].data = networkData.upload;
      networkChart.data.datasets[1].data = networkData.download;
      networkChart.update("none");
    }
  }

  function initializeCharts() {
    if (!window.Chart) return;
    const commonOptions = {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      interaction: { intersect: false, mode: "index" },
      plugins: {
        legend: { display: false },
        tooltip: { backgroundColor: "#0b1020", borderColor: "rgba(148,163,184,.2)", borderWidth: 1, titleColor: "#dce6f7", bodyColor: "#aebbd0", padding: 9 }
      },
      scales: {
        x: { grid: { display: false }, border: { display: false }, ticks: { color: "#67758d", maxTicksLimit: 6, maxRotation: 0, font: { size: 8 } } },
        y: { min: 0, grid: { color: "rgba(148,163,184,.09)" }, border: { display: false }, ticks: { color: "#67758d", font: { size: 8 }, padding: 8 } }
      }
    };
    const chartColors = { cyan: "#45d6c5", purple: "#a68bfa", blue: "#6b8cff" };
    resourceChart = new Chart(byId("resource-chart"), {
      type: "line",
      data: { labels, datasets: [
        { label: "CPU", data: resourceData.cpu, borderColor: chartColors.cyan, backgroundColor: "rgba(69,214,197,.08)", borderWidth: 2, pointRadius: 0, tension: .35, fill: true },
        { label: "Memory", data: resourceData.memory, borderColor: chartColors.purple, backgroundColor: "rgba(166,139,250,.04)", borderWidth: 1.5, pointRadius: 0, tension: .35 }
      ] },
      options: { ...commonOptions, scales: { ...commonOptions.scales, y: { ...commonOptions.scales.y, max: 100, ticks: { ...commonOptions.scales.y.ticks, callback: (value) => `${value}%` } } } }
    });
    networkChart = new Chart(byId("network-chart"), {
      type: "line",
      data: { labels, datasets: [
        { label: "Upload", data: networkData.upload, borderColor: chartColors.blue, borderWidth: 1.7, pointRadius: 0, tension: .35 },
        { label: "Download", data: networkData.download, borderColor: chartColors.cyan, borderWidth: 1.7, pointRadius: 0, tension: .35 }
      ] },
      options: { ...commonOptions, scales: { ...commonOptions.scales, y: { ...commonOptions.scales.y, beginAtZero: true, ticks: { ...commonOptions.scales.y.ticks, callback: (value) => formatBytes(value) } } } }
    });
  }

  function renderMetrics(metrics) {
    const health = metrics.health;
    const thresholds = health.thresholds;
    setMetric("cpu-value", "cpu-progress", metrics.cpu.percent);
    setMetric("memory-value", "memory-progress", metrics.memory.percent);
    setMetric("disk-value", "disk-progress", metrics.disk.percent);
    setThresholdState("cpu-state", metrics.cpu.percent, thresholds.cpu);
    setThresholdState("memory-state", metrics.memory.percent, thresholds.memory);
    byId("cpu-threshold").textContent = thresholds.cpu;
    byId("memory-threshold").textContent = thresholds.memory;
    byId("disk-threshold").textContent = thresholds.disk;
    byId("disk-path").textContent = metrics.disk.path;
    byId("disk-path").classList.toggle("warning", metrics.disk.percent >= thresholds.disk);
    byId("memory-detail").textContent = `${formatBytes(metrics.memory.available_bytes)} available / ${formatBytes(metrics.memory.total_bytes)} total`;
    byId("disk-detail").textContent = `${formatBytes(metrics.disk.free_bytes)} free`;
    byId("disk-path").title = `Filesystem: ${metrics.disk.path}`;
    byId("upload-speed").textContent = formatSpeed(metrics.network.upload_bytes_per_sec);
    byId("download-speed").textContent = formatSpeed(metrics.network.download_bytes_per_sec);
    byId("total-sent").textContent = formatBytes(metrics.network.bytes_sent);
    byId("total-received").textContent = formatBytes(metrics.network.bytes_received);
    byId("system-uptime").textContent = formatUptime(metrics.uptime_seconds);
    byId("last-updated").textContent = new Date(metrics.timestamp).toLocaleTimeString();
    setConnection(true, health.status === "degraded");
    updateAlerts(health.alerts);
    addChartPoint(metrics);
  }

  async function refresh() {
    try {
      const [metrics, system] = await Promise.all([getJson("/api/metrics"), getJson("/api/system")]);
      renderMetrics(metrics);
      byId("system-hostname").textContent = system.hostname;
      byId("system-os").textContent = `${system.operating_system} ${system.os_release}`;
      byId("system-architecture").textContent = system.architecture;
      byId("sidebar-hostname").textContent = system.hostname;
      byId("system-hostname").title = system.hostname;
      byId("system-os").title = system.os_version;
    } catch (error) {
      showError(error);
    }
  }

  function setPaused(nextPaused) {
    paused = nextPaused;
    byId("pause-icon").textContent = paused ? "▶" : "Ⅱ";
    byId("pause-button").setAttribute("aria-label", paused ? "Resume live updates" : "Pause live updates");
    byId("pause-button").title = paused ? "Resume live updates" : "Pause live updates";
    if (!paused) refresh();
  }

  function start() {
    initializeCharts();
    byId("refresh-button").addEventListener("click", refresh);
    byId("pause-button").addEventListener("click", () => setPaused(!paused));
    refresh();
    refreshTimer = window.setInterval(() => {
      if (!paused) refresh();
    }, REFRESH_MS);
  }

  window.addEventListener("DOMContentLoaded", start);
  window.addEventListener("beforeunload", () => window.clearInterval(refreshTimer));
})();
