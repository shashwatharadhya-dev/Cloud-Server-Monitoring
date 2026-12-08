# Cloud-Based Real-Time Server Health Monitoring System

A Flask dashboard for live CPU, memory, disk, network, uptime, host, and operating-system metrics. It includes a first-run administrator account, configurable alerts, history charts, CSV export, light/dark themes, and optional monitoring of other HTTPS-enabled instances. Metrics are collected with `psutil`; the browser refreshes every two seconds.

## Requirements

- Python 3.9 or newer
- Windows or Linux
- Network access to the Tailwind CSS and Chart.js CDNs, plus Google Fonts for dashboard styling, icons, and interactive graphs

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
On first visit, create an administrator account. The password is stored as a salted PBKDF2 hash in `instance/monitoring.sqlite3`. Threshold settings and a generated session-signing key are also stored in this database. The selected theme, chart range, and server are saved in the browser.

## API

- `GET /api/servers` — local and configured remote monitoring targets.
- `GET /api/servers/<id>/snapshot` — current metrics and system information for a target.
- `GET /api/servers/<id>/history?limit=300` — recent chart samples for a target.
- `GET /api/servers/<id>/history.csv?limit=300` — download target history as CSV.
- `GET /api/metrics` — current CPU, RAM, disk, network rates and totals, uptime, health, and threshold alerts.
- `GET /api/system` — hostname, OS, architecture, Python version, boot time, and monitored disk path.
- `GET /api/health` — online flag, health status, check time, and active alerts.
- `GET /api/history` — measurements collected by `/api/metrics` during this process.
- `GET /api/history.csv` — download this instance's measurements as CSV.

API endpoints require an authenticated dashboard session or a configured bearer token. Threshold changes require an authenticated session and CSRF token.

## Configuration

The initial alert thresholds and in-memory history size can be configured with environment variables:

| Variable | Default | Description |
| --- | ---: | --- |
| `CPU_ALERT_THRESHOLD` | `80` | CPU alert threshold in percent |
| `MEMORY_ALERT_THRESHOLD` | `85` | RAM alert threshold in percent |
| `DISK_ALERT_THRESHOLD` | `90` | Disk alert threshold in percent |
| `HISTORY_LIMIT` | `1800` | Number of in-memory chart samples to retain (up to one hour at a 2-second interval) |
| `HOST` | `127.0.0.1` | Flask development-server bind address |
| `PORT` | `5000` | Flask development-server port |
| `SECRET_KEY` | generated and saved to the database | Set a strong, private session-signing key for production |
| `ADMIN_USERNAME` | first-run setup | Optionally provision the initial administrator from the environment |
| `ADMIN_PASSWORD` | first-run setup | Initial administrator password; use with `ADMIN_USERNAME` |
| `MONITOR_API_TOKEN` | unset | Protect this instance's API for use as a remote monitoring target |
| `MONITORED_SERVERS` | `[]` | JSON array of remote server objects with `id`, `name`, HTTPS `url`, and `token` |
| `SESSION_COOKIE_SECURE` | `false` | Set to `true` when serving the dashboard over HTTPS |

To monitor remote instances, set `MONITOR_API_TOKEN` on each target, make its API reachable over HTTPS, and configure the dashboard instance with a JSON list, for example in Windows PowerShell:

```powershell
$env:MONITOR_API_TOKEN = "replace-this-with-a-random-token-of-32-or-more-characters"
$env:MONITORED_SERVERS = '[{"id":"production","name":"Production","url":"https://monitor.example.com","token":"replace-this-with-a-random-token-of-32-or-more-characters"}]'
python app.py
```

Treat these values as secrets and do not commit them. Remote server configuration is read from the environment at startup; only the local server's alert thresholds are editable in the dashboard. Chart history is kept in memory per instance and is collected while the dashboard polls that instance. The 2-minute, 10-minute, and 1-hour ranges depend on the configured history limit and available samples.

The disk is selected from the partition containing the backend working directory, with a root-filesystem fallback. Network totals and rates reflect the host's aggregate network counters. Metrics are collected from monitored machines; they are not generated or simulated.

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
6. Configure `SECRET_KEY`, `SESSION_COOKIE_SECURE=true`, an administrator password, TLS, and restrict inbound security-group traffic before exposing the service publicly.

The first-run setup page is available until an administrator account exists. Restrict access during initial setup and use HTTPS for any network-accessible deployment. Remote API tokens are sent only to configured HTTPS URLs.
