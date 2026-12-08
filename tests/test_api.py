import os
import re
import tempfile
import unittest
from unittest.mock import patch

from app import create_app


class TestMonitoringApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._database_directory = tempfile.TemporaryDirectory()

        class TestConfig:
            TESTING = True
            AUTH_DISABLED = True
            CPU_ALERT_THRESHOLD = 80
            MEMORY_ALERT_THRESHOLD = 85
            DISK_ALERT_THRESHOLD = 90
            HISTORY_LIMIT = 5
            MONITORING_DB_PATH = os.path.join(cls._database_directory.name, "test.sqlite3")

        cls.app = create_app(TestConfig)

    @classmethod
    def tearDownClass(cls):
        cls._database_directory.cleanup()

    def setUp(self):
        self.client = self.app.test_client()

    def test_dashboard_renders(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Infrastructure Overview", response.data)

    def test_metrics_have_real_system_measurements(self):
        response = self.client.get("/api/metrics")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertGreater(data["memory"]["total_bytes"], 0)
        self.assertGreaterEqual(data["memory"]["available_bytes"], 0)
        self.assertGreater(data["disk"]["total_bytes"], 0)
        self.assertIn("bytes_sent", data["network"])
        self.assertIn(data["health"]["status"], {"healthy", "degraded"})

    def test_system_and_health_endpoints(self):
        system = self.client.get("/api/system").get_json()
        health = self.client.get("/api/health").get_json()
        self.assertTrue(system["hostname"])
        self.assertTrue(system["operating_system"])
        self.assertTrue(health["online"])
        self.assertIn(health["status"], {"healthy", "degraded"})

    def test_history_is_populated_by_metrics_collection(self):
        self.client.get("/api/metrics")
        history = self.client.get("/api/history").get_json()["history"]
        self.assertGreaterEqual(len(history), 1)
        self.assertIn("cpu_percent", history[-1])

    def test_history_limit_and_csv_export(self):
        self.client.get("/api/metrics")
        self.client.get("/api/metrics")
        history = self.client.get("/api/history?limit=1").get_json()["history"]
        self.assertEqual(len(history), 1)

        response = self.client.get("/api/servers/local/history.csv?limit=1")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response.content_type)
        self.assertEqual(len(response.data.decode().strip().splitlines()), 2)

    def test_zero_thresholds_raise_all_metric_alerts(self):
        class AlertConfig:
            TESTING = True
            AUTH_DISABLED = True
            CPU_ALERT_THRESHOLD = 0
            MEMORY_ALERT_THRESHOLD = 0
            DISK_ALERT_THRESHOLD = 0
            HISTORY_LIMIT = 5
            MONITORING_DB_PATH = os.path.join(
                self._database_directory.name, "alert.sqlite3"
            )

        with create_app(AlertConfig).test_client() as client:
            metrics = client.get("/api/metrics").get_json()

        self.assertEqual(metrics["health"]["status"], "degraded")
        self.assertEqual(
            {alert["metric"] for alert in metrics["health"]["alerts"]},
            {"CPU", "RAM", "Disk"},
        )

    def test_remote_server_list_does_not_expose_api_token(self):
        class RemoteConfig:
            TESTING = True
            AUTH_DISABLED = True
            CPU_ALERT_THRESHOLD = 80
            MEMORY_ALERT_THRESHOLD = 85
            DISK_ALERT_THRESHOLD = 90
            HISTORY_LIMIT = 5
            MONITORED_SERVERS = [
                {
                    "id": "staging",
                    "name": "Staging",
                    "url": "https://monitor.example",
                    "token": "private-token-that-is-at-least-thirty-two-characters",
                }
            ]
            MONITORING_DB_PATH = os.path.join(
                self._database_directory.name, "remote.sqlite3"
            )

        with create_app(RemoteConfig).test_client() as client:
            response = client.get("/api/servers")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json()["servers"],
            [{"id": "local", "name": "This server"}, {"id": "staging", "name": "Staging"}],
        )
        self.assertNotIn(b"private-token", response.data)

    def test_remote_snapshot_and_history_are_returned_for_configured_target(self):
        class RemoteConfig:
            TESTING = True
            AUTH_DISABLED = True
            CPU_ALERT_THRESHOLD = 80
            MEMORY_ALERT_THRESHOLD = 85
            DISK_ALERT_THRESHOLD = 90
            HISTORY_LIMIT = 5
            MONITORED_SERVERS = [
                {
                    "id": "staging",
                    "name": "Staging",
                    "url": "https://monitor.example",
                    "token": "private-token-that-is-at-least-thirty-two-characters",
                }
            ]
            MONITORING_DB_PATH = os.path.join(
                self._database_directory.name, "remote-data.sqlite3"
            )

        sample = {
            "timestamp": "2026-01-01T00:00:00+00:00",
            "cpu_percent": 12.5,
            "memory_percent": 42.0,
            "upload_bytes_per_sec": 12,
            "download_bytes_per_sec": 34,
        }
        with create_app(RemoteConfig).test_client() as client:
            with patch(
                "routes.api._fetch_remote_json",
                side_effect=[
                    {"cpu": {"percent": 12.5}},
                    {"hostname": "staging-host"},
                    {"history": [sample]},
                    {"history": [sample]},
                ],
            ) as fetch:
                snapshot = client.get("/api/servers/staging/snapshot")
                history = client.get("/api/servers/staging/history?limit=1")
                exported = client.get("/api/servers/staging/history.csv?limit=1")
        self.assertEqual(snapshot.get_json()["system"]["hostname"], "staging-host")
        self.assertEqual(history.get_json()["history"], [sample])
        self.assertIn(b"cpu_percent", exported.data)
        self.assertEqual(fetch.call_count, 4)


if __name__ == "__main__":
    unittest.main()
