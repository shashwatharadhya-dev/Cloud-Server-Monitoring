(() => {
  "use strict";

  const REFRESH_MS = 2000;
  const RANGE_LABELS = { 60: "2m", 300: "10m", 1800: "1h" };
  let selectedServer = "local";
  let paused = false;
  let refreshing = false;
  let refreshTimer;
  let toastTimer;
  let servers = [];
  let cpuChart;
  let memoryChart;
  let diskChart;
  let networkChart;
  let performanceChart;
  const labels = [];
  const series = { cpu: [], memory: [], disk: [], upload: [], download: [] };

  const byId = (id) => document.getElementById(id);
  const csrfToken = () => document.querySelector('meta[name="csrf-token"]').content;
  const historyLimit = () => Number(localStorage.getItem("orbit-history-limit")) || 60;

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
    if (!Number.isFinite(seconds) || seconds < 0) return "--";
    const days = Math.floor(seconds / 86400);
    const hours = Math.floor((seconds % 86400) / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    return [days ? `${days}d` : "", `${hours}h`, `${minutes}m`].filter(Boolean).join(" ");
  }

  async function getJson(path) {
    const response = await fetch(path, { headers: { Accept: "application/json" } });
    if (!response.ok) {
      let message = `${path} returned HTTP ${response.status}`;
      try {
        const body = await response.json();
        if (body.error) message = body.error;
      } catch (error) {
        // Keep the HTTP status as the actionable error when the response isn't JSON.
      }
      throw new Error(message);
    }
    return response.json();
  }

  function showToast(message, isError = false) {
    const toast = byId("orbit-toast");
    byId("orbit-toast-msg").textContent = message;
    toast.classList.toggle("border-critical", isError);
    toast.classList.toggle("border-cyan-accent/40", !isError);
    toast.classList.remove("hidden");
    toast.classList.add("flex");
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => {
      toast.classList.add("hidden");
      toast.classList.remove("flex");
    }, 3500);
  }

  function setStatusClasses(element, status) {
    element.dataset.status = status;
  }

  function setConnection(online, degraded = false) {
    const status = !online ? "offline" : degraded ? "degraded" : "healthy";
    const label = !online ? "Connection lost" : degraded ? "Degraded" : "Healthy";
    byId("infra-health-text").textContent = label;
    byId("health-state-label").textContent = label;
    byId("live-status-text").textContent = paused ? "PAUSED" : online ? (degraded ? "DEGRADED" : "LIVE · 2s") : "OFFLINE";
    setStatusClasses(byId("live-status-pill"), status);
    setStatusClasses(byId("infra-health-badge"), status);
    setStatusClasses(byId("health-state-badge"), status);
    byId("summary-health").textContent = label;
    setStatusClasses(byId("summary-health"), status);
    byId("health-ring-progress").setAttribute("stroke", !online ? "#EF4444" : degraded ? "#F59E0B" : "#10B981");
    byId("health-ring-icon").textContent = !online ? "error" : degraded ? "warning" : "check_circle";
    byId("health-ring-icon").className = `material-symbols-outlined absolute text-4xl ${!online ? "text-critical" : degraded ? "text-warning" : "text-success"}`;
    byId("subhealth-api-val").textContent = online ? "Online" : "Offline";
    byId("subhealth-api-bar").style.width = online ? "100%" : "0%";
    byId("subhealth-api-bar").className = `h-full rounded-full ${online ? "bg-success" : "bg-critical"}`;
    const dots = [byId("live-dot-indicator"), byId("footer-status-dot")];
    dots.forEach((dot) => {
      dot.classList.remove("bg-success", "bg-warning", "bg-critical", "live-dot");
      dot.classList.add(!online ? "bg-critical" : degraded ? "bg-warning" : "bg-success");
    });
    if (!paused && online && !degraded) byId("live-dot-indicator").classList.add("live-dot");
  }

  function setPercent(id, value) {
    byId(id).textContent = Number.isFinite(value) ? `${value.toFixed(1)}%` : "--";
  }

  function setBar(id, value) {
    byId(id).style.width = `${Math.min(100, Math.max(0, Number(value) || 0))}%`;
  }

  function setThresholdInputs(thresholds) {
    for (const [key, id] of Object.entries({
      cpu: "cpu-thresh",
      memory: "memory-thresh",
      disk: "disk-thresh",
    })) {
      if (document.activeElement !== byId(id)) byId(id).value = thresholds[key];
    }
    byId("cpu-threshold-display").textContent = `${thresholds.cpu}%`;
  }

  function renderAlerts(alerts) {
    const list = byId("alerts-list");
    const count = alerts.length;
    byId("alerts-count-badge").textContent = String(count);
    byId("sidebar-alert-count").textContent = String(count);
    byId("active-alert-count").textContent = String(count);
    byId("notification-count").textContent = String(count);
    byId("notification-count").classList.toggle("hidden", count === 0);
    list.replaceChildren();
    if (count === 0) {
      const empty = document.createElement("div");
      empty.className = "flex items-center gap-gutter-sm rounded border border-success/20 bg-success-container/30 p-gutter-sm font-body text-body-sm text-on-success-container";
      const icon = document.createElement("span");
      icon.className = "material-symbols-outlined";
      icon.textContent = "check_circle";
      const message = document.createElement("span");
      message.textContent = "All monitored thresholds are within range.";
      empty.append(icon, message);
      list.appendChild(empty);
      return;
    }
    alerts.forEach((alert) => {
      const row = document.createElement("div");
      row.className = "orbit-alert-row flex items-start gap-gutter-sm rounded border border-light-outline-variant bg-light-surface-container p-gutter-sm dark:border-dark-outline-variant dark:bg-dark-surface-container";
      row.dataset.severity = "warning";
      const icon = document.createElement("span");
      icon.className = "material-symbols-outlined mt-0.5 text-warning";
      icon.textContent = "warning";
      const message = document.createElement("span");
      message.className = "font-body text-body-sm";
      message.textContent = alert.message;
      row.append(icon, message);
      list.appendChild(row);
    });
  }

  function makeMiniChart(canvasId, values, color, options = {}) {
    if (!window.Chart) return null;
    return new Chart(byId(canvasId), {
      type: "line",
      data: {
        labels,
        datasets: values.map((data, index) => ({
          data,
          borderColor: index === 1 ? "#22D3EE" : color,
          backgroundColor: index === 1 ? "rgba(34,211,238,.04)" : `${color}18`,
          fill: index === 0,
          tension: 0.35,
          pointRadius: 0,
          borderWidth: 1.7,
        })),
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        plugins: { legend: { display: false }, tooltip: { enabled: true } },
        scales: {
          x: { display: false },
          y: { display: false, beginAtZero: true, ...(options.percent ? { min: 0, max: 100 } : {}) },
        },
      },
    });
  }

  function updateCharts() {
    [cpuChart, memoryChart, diskChart, networkChart, performanceChart].forEach((chart) => {
      if (chart) chart.update("none");
    });
  }

  function initializeCharts() {
    if (!window.Chart) return;
    Chart.defaults.color = "#859397";
    Chart.defaults.font.family = '"JetBrains Mono", monospace';
    Chart.defaults.font.size = 10;

    cpuChart = makeMiniChart("cpuMiniChart", [series.cpu], "#22D3EE", { percent: true });
    memoryChart = makeMiniChart("memMiniChart", [series.memory], "#8B5CF6", { percent: true });
    diskChart = makeMiniChart("diskMiniChart", [series.disk], "#3B82F6", { percent: true });
    networkChart = makeMiniChart("netMiniChart", [series.download, series.upload], "#10B981");
    performanceChart = new Chart(byId("mainPerformanceChart"), {
      type: "line",
      data: {
        labels,
        datasets: [
          { label: "CPU %", data: series.cpu, borderColor: "#22D3EE", backgroundColor: "rgba(34,211,238,.08)", fill: true, tension: .35, borderWidth: 2, pointRadius: 0 },
          { label: "Memory %", data: series.memory, borderColor: "#8B5CF6", backgroundColor: "rgba(139,92,246,.04)", fill: true, tension: .35, borderWidth: 2, pointRadius: 0 },
          { label: "Disk %", data: series.disk, borderColor: "#3B82F6", fill: false, tension: .35, borderWidth: 2, pointRadius: 0 },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: { position: "top", align: "end", labels: { color: "#BBC9CD", boxWidth: 10, usePointStyle: true } },
          tooltip: { backgroundColor: "#151B2B", borderColor: "#3C494C", borderWidth: 1, titleColor: "#DDE2F8", bodyColor: "#BBC9CD" },
        },
        scales: {
          x: { grid: { color: "rgba(60,73,76,.25)" }, ticks: { color: "#859397", maxTicksLimit: 8, maxRotation: 0 } },
          y: { min: 0, max: 100, grid: { color: "rgba(60,73,76,.25)" }, ticks: { color: "#859397", callback: (value) => `${value}%` } },
        },
      },
    });
  }

  function loadChartHistory(entries) {
    labels.length = 0;
    Object.values(series).forEach((values) => { values.length = 0; });
    entries.forEach((entry) => {
      labels.push(new Date(entry.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }));
      series.cpu.push(entry.cpu_percent);
      series.memory.push(entry.memory_percent);
      series.disk.push(null);
      series.upload.push(entry.upload_bytes_per_sec);
      series.download.push(entry.download_bytes_per_sec);
    });
    updateCharts();
  }

  function addChartPoint(metrics) {
    const timestamp = new Date(metrics.timestamp);
    labels.push(timestamp.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }));
    series.cpu.push(metrics.cpu.percent);
    series.memory.push(metrics.memory.percent);
    series.disk.push(metrics.disk.percent);
    series.upload.push(metrics.network.upload_bytes_per_sec);
    series.download.push(metrics.network.download_bytes_per_sec);
    while (labels.length > historyLimit()) {
      labels.shift();
      Object.values(series).forEach((values) => values.shift());
    }
    updateCharts();
  }

  function renderMetrics(metrics, system) {
    const health = metrics.health;
    const thresholds = health.thresholds;
    const memory = metrics.memory;
    const disk = metrics.disk;
    const network = metrics.network;

    setPercent("cpu-pct", metrics.cpu.percent);
    setPercent("mem-pct", memory.percent);
    setPercent("disk-pct", disk.percent);
    byId("mem-used-total").textContent = `${formatBytes(memory.used_bytes)} / ${formatBytes(memory.total_bytes)}`;
    byId("mem-avail").textContent = formatBytes(memory.available_bytes);
    byId("disk-used-total").textContent = `${formatBytes(disk.used_bytes)} / ${formatBytes(disk.total_bytes)}`;
    byId("disk-free").textContent = formatBytes(disk.free_bytes);
    setBar("disk-bar", disk.percent);
    byId("net-down").textContent = formatSpeed(network.download_bytes_per_sec);
    byId("net-up").textContent = formatSpeed(network.upload_bytes_per_sec);
    byId("net-sent").textContent = formatBytes(network.bytes_sent);
    byId("net-received").textContent = formatBytes(network.bytes_received);
    byId("summary-uptime").textContent = formatUptime(metrics.uptime_seconds);
    byId("health-server-name").textContent = system.hostname;
    byId("info-hostname").textContent = system.hostname;
    byId("info-os").textContent = `${system.operating_system} ${system.os_release}`;
    byId("info-architecture").textContent = system.architecture;
    byId("info-processor").textContent = system.processor;
    byId("info-python").textContent = system.python_version;
    byId("info-disk").textContent = system.disk_path;
    byId("info-boot").textContent = new Date(system.boot_time).toLocaleString();
    byId("last-updated").textContent = `Updated ${new Date(metrics.timestamp).toLocaleTimeString()}`;
    setPercent("subhealth-cpu-val", metrics.cpu.percent);
    setPercent("subhealth-mem-val", memory.percent);
    setPercent("subhealth-disk-val", disk.percent);
    setBar("subhealth-cpu-bar", metrics.cpu.percent);
    setBar("subhealth-mem-bar", memory.percent);
    setBar("subhealth-disk-bar", disk.percent);
    setThresholdInputs(thresholds);
    renderAlerts(health.alerts);
    setConnection(true, health.status === "degraded");
    addChartPoint(metrics);
  }

  async function refresh() {
    if (refreshing) return;
    refreshing = true;
    try {
      const snapshot = await getJson(`/api/servers/${encodeURIComponent(selectedServer)}/snapshot`);
      renderMetrics(snapshot.metrics, snapshot.system);
    } catch (error) {
      setConnection(false);
      showToast(`Unable to load current server metrics: ${error.message}`, true);
    } finally {
      refreshing = false;
    }
  }

  async function loadHistory() {
    const result = await getJson(`/api/servers/${encodeURIComponent(selectedServer)}/history?limit=${historyLimit()}`);
    loadChartHistory(result.history);
  }

  async function loadServers() {
    const result = await getJson("/api/servers");
    servers = result.servers;
    const selector = byId("server-selector");
    selector.replaceChildren();
    servers.forEach((server) => {
      const option = document.createElement("option");
      option.value = server.id;
      option.textContent = server.name;
      selector.appendChild(option);
    });
    if (!servers.some((server) => server.id === selectedServer)) selectedServer = "local";
    selector.value = selectedServer;
    byId("configured-target-count").textContent = String(servers.length);
  }

  function setPaused(nextPaused) {
    paused = nextPaused;
    byId("toggle-monitoring-label").textContent = paused ? "Resume monitoring" : "Pause monitoring";
    byId("toggle-monitoring-icon").textContent = paused ? "play_circle" : "pause_circle";
    byId("monitoring-state-card").textContent = paused ? "Paused" : "Active · 2s";
    if (paused) {
      byId("live-status-text").textContent = "PAUSED";
      byId("live-dot-indicator").classList.remove("live-dot");
    } else {
      refresh();
    }
  }

  function applyTheme(theme) {
    const dark = theme === "dark";
    document.documentElement.classList.toggle("dark", dark);
    byId("theme-icon").textContent = dark ? "light_mode" : "dark_mode";
    byId("theme-toggle").setAttribute("aria-label", dark ? "Switch to light theme" : "Switch to dark theme");
    byId("theme-toggle").title = dark ? "Switch to light theme" : "Switch to dark theme";
  }

  function updateRangeSelection(selectedTab) {
    document.querySelectorAll(".range-tab").forEach((tab) => {
      tab.setAttribute("aria-selected", String(tab === selectedTab));
    });
  }

  function setThresholdFormState() {
    const isLocal = selectedServer === "local";
    byId("threshold-form").querySelectorAll("input, button").forEach((control) => {
      control.disabled = !isLocal;
    });
    byId("threshold-save-status").textContent = isLocal ? "" : "Change thresholds on the remote server's dashboard.";
  }

  async function saveThresholds(event) {
    event.preventDefault();
    const status = byId("threshold-save-status");
    status.textContent = "";
    const thresholds = {
      cpu: Number(byId("cpu-thresh").value),
      memory: Number(byId("memory-thresh").value),
      disk: Number(byId("disk-thresh").value),
    };
    if (Object.values(thresholds).some((value) => !Number.isFinite(value) || value < 0 || value > 100)) {
      status.textContent = "Enter threshold values from 0 to 100.";
      return;
    }
    try {
      const response = await fetch("/api/settings/thresholds", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken() },
        body: JSON.stringify(thresholds),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
      status.textContent = "Thresholds saved.";
      showToast("Alert thresholds updated.");
      await refresh();
    } catch (error) {
      status.textContent = error.message;
    }
  }

  function start() {
    const savedTheme = localStorage.getItem("orbit-theme");
    applyTheme(savedTheme === "light" ? "light" : "dark");
    selectedServer = localStorage.getItem("orbit-server") || "local";
    const savedRange = Number(localStorage.getItem("orbit-history-limit"));
    const range = RANGE_LABELS[savedRange] ? savedRange : 60;
    localStorage.setItem("orbit-history-limit", String(range));
    const rangeTab = document.querySelector(`.range-tab[data-range="${range}"]`);
    updateRangeSelection(rangeTab);
    initializeCharts();

    const sidebar = byId("app-sidebar");
    const backdrop = byId("sidebar-backdrop");
    byId("open-sidebar-btn").addEventListener("click", () => {
      sidebar.classList.remove("-translate-x-full");
      backdrop.classList.remove("hidden");
    });
    const closeSidebar = () => {
      sidebar.classList.add("-translate-x-full");
      backdrop.classList.add("hidden");
    };
    byId("close-sidebar-btn").addEventListener("click", closeSidebar);
    backdrop.addEventListener("click", closeSidebar);

    byId("toggle-monitoring-btn").addEventListener("click", () => setPaused(!paused));
    byId("refresh-metrics-btn").addEventListener("click", refresh);
    byId("notifications-btn").addEventListener("click", () => byId("alerts").scrollIntoView());
    byId("theme-toggle").addEventListener("click", () => {
      const theme = document.documentElement.classList.contains("dark") ? "light" : "dark";
      localStorage.setItem("orbit-theme", theme);
      applyTheme(theme);
    });
    byId("export-report-btn").addEventListener("click", () => {
      window.location.assign(`/api/servers/${encodeURIComponent(selectedServer)}/history.csv?limit=${historyLimit()}`);
    });
    byId("threshold-form").addEventListener("submit", saveThresholds);
    byId("server-selector").addEventListener("change", async (event) => {
      selectedServer = event.target.value;
      localStorage.setItem("orbit-server", selectedServer);
      setThresholdFormState();
      try {
        await loadHistory();
        await refresh();
      } catch (error) {
        setConnection(false);
        showToast(`Unable to load server history: ${error.message}`, true);
      }
    });
    document.querySelectorAll(".range-tab").forEach((tab) => {
      tab.addEventListener("click", async () => {
        const selectedRange = Number(tab.dataset.range);
        localStorage.setItem("orbit-history-limit", String(selectedRange));
        updateRangeSelection(tab);
        try {
          await loadHistory();
        } catch (error) {
          showToast(`Unable to load chart history: ${error.message}`, true);
        }
      });
    });

    setThresholdFormState();
    loadServers()
      .then(async () => {
        byId("server-selector").value = selectedServer;
        setThresholdFormState();
        await loadHistory();
        await refresh();
      })
      .catch((error) => {
        setConnection(false);
        showToast(`Unable to initialize dashboard: ${error.message}`, true);
      });
    refreshTimer = window.setInterval(() => {
      if (!paused) refresh();
    }, REFRESH_MS);
  }

  window.addEventListener("DOMContentLoaded", start);
  window.addEventListener("beforeunload", () => window.clearInterval(refreshTimer));
})();
