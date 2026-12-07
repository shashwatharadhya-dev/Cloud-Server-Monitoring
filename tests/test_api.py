import unittest

from app import create_app


class TestMonitoringApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        class TestConfig:
            TESTING = True
            CPU_ALERT_THRESHOLD = 80
            MEMORY_ALERT_THRESHOLD = 85
            DISK_ALERT_THRESHOLD = 90
            HISTORY_LIMIT = 5

        cls.app = create_app(TestConfig)

    def setUp(self):
        self.client = self.app.test_client()

    def test_dashboard_renders(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Server overview", response.data)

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

    def test_zero_thresholds_raise_all_metric_alerts(self):
        class AlertConfig:
            TESTING = True
            CPU_ALERT_THRESHOLD = 0
            MEMORY_ALERT_THRESHOLD = 0
            DISK_ALERT_THRESHOLD = 0
            HISTORY_LIMIT = 5

        with create_app(AlertConfig).test_client() as client:
            metrics = client.get("/api/metrics").get_json()

        self.assertEqual(metrics["health"]["status"], "degraded")
        self.assertEqual(
            {alert["metric"] for alert in metrics["health"]["alerts"]},
            {"CPU", "RAM", "Disk"},
        )


if __name__ == "__main__":
    unittest.main()
