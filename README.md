# Cloud-Based Real-Time Server Health Monitoring System

A Flask dashboard that collects live CPU, memory, disk, network, uptime, host, and operating-system metrics from the machine running the backend. Metrics are collected with `psutil`; the browser refreshes every two seconds.

## Requirements

- Python 3.9 or newer
- Windows or Linux
- Network access to the Chart.js CDN for the interactive graphs

## Run locally

### Windows PowerShell

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

### Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). By default, the development server binds to loopback only. To change it, set `HOST` and `PORT` before starting the process.

## API

- `GET /api/metrics` — current CPU, RAM, disk, network rates and totals, uptime, health, and threshold alerts.
- `GET /api/system` — hostname, OS, architecture, Python version, boot time, and monitored disk path.
- `GET /api/health` — online flag, health status, check time, and active alerts.
- `GET /api/history` — measurements collected by `/api/metrics` during this process (up to 60 by default).

## Configuration

Thresholds and history size can be changed with environment variables:

| Variable | Default | Description |
| --- | ---: | --- |
| `CPU_ALERT_THRESHOLD` | `80` | CPU alert threshold in percent |
| `MEMORY_ALERT_THRESHOLD` | `85` | RAM alert threshold in percent |
| `DISK_ALERT_THRESHOLD` | `90` | Disk alert threshold in percent |
| `HISTORY_LIMIT` | `60` | Number of in-memory chart samples to retain |
| `HOST` | `127.0.0.1` | Flask development-server bind address |
| `PORT` | `5000` | Flask development-server port |

The disk is selected from the partition containing the backend working directory, with a root-filesystem fallback. Network totals and rates reflect the host's aggregate network counters. Metrics are local to the backend machine; they are not generated or simulated.

## Tests

```bash
python -m unittest discover -s tests -v
```

## AWS EC2 preparation (Amazon Linux 2023)

Deployment templates are in `deployment/`. They are examples for a future EC2 installation; no AWS resources are provisioned by this project.

1. Install Python, `httpd`, and the required system packages on the EC2 instance.
2. Place the application at `/opt/server-monitoring`; create its virtual environment there and install `requirements.txt`.
3. Review `deployment/server-monitoring.service`, adjust its user and paths if needed, then install it as `/etc/systemd/system/server-monitoring.service`. Use `/etc/sysconfig/server-monitoring` for environment overrides.
4. Configure Apache modules for proxying, update `ServerName` in `deployment/apache-server-monitoring.conf`, and install it under `/etc/httpd/conf.d/`.
5. Enable and start `httpd` and `server-monitoring` with systemd. Gunicorn listens only on `127.0.0.1:8000`; Apache proxies public HTTP traffic to it.
6. Configure TLS and restrict inbound security-group traffic to the required ports before exposing the service publicly.

The dashboard currently has no authentication. Restrict access with a private network, VPN, or an authenticated reverse proxy before public deployment.
