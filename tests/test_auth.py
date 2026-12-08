import os
import re
import tempfile
import unittest

from app import create_app


class TestDashboardAuthentication(unittest.TestCase):
    def setUp(self):
        self.database_directory = tempfile.TemporaryDirectory()

        class AuthConfig:
            TESTING = True
            SECRET_KEY = "test-session-secret"
            CPU_ALERT_THRESHOLD = 80
            MEMORY_ALERT_THRESHOLD = 85
            DISK_ALERT_THRESHOLD = 90
            HISTORY_LIMIT = 10
            MONITORING_DB_PATH = os.path.join(
                self.database_directory.name, "auth.sqlite3"
            )

        self.config = AuthConfig
        self.app = create_app(self.config)
        self.client = self.app.test_client()

    def tearDown(self):
        self.database_directory.cleanup()

    def _create_and_sign_in(self):
        setup = self.client.get("/setup")
        token = re.search(rb'name="csrf_token" value="([^"]+)"', setup.data).group(1).decode()
        created = self.client.post(
            "/setup",
            data={
                "csrf_token": token,
                "username": "operator",
                "password": "a-long-and-secure-password",
            },
        )
        self.assertEqual(created.status_code, 302)

        login = self.client.get("/login")
        token = re.search(rb'name="csrf_token" value="([^"]+)"', login.data).group(1).decode()
        signed_in = self.client.post(
            "/login",
            data={
                "csrf_token": token,
                "username": "operator",
                "password": "a-long-and-secure-password",
            },
        )
        self.assertEqual(signed_in.status_code, 302)

    def test_dashboard_and_api_require_login_until_first_admin_is_created(self):
        self.assertEqual(self.client.get("/").status_code, 302)
        self.assertEqual(self.client.get("/api/metrics").status_code, 401)
        self._create_and_sign_in()
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/api/metrics").status_code, 200)

    def test_thresholds_require_csrf_and_persist_across_app_restart(self):
        self._create_and_sign_in()
        dashboard = self.client.get("/")
        token = re.search(
            rb'<meta name="csrf-token" content="([^"]+)"', dashboard.data
        ).group(1).decode()
        values = {"cpu": 70, "memory": 75, "disk": 88}

        rejected = self.client.post("/api/settings/thresholds", json=values)
        self.assertEqual(rejected.status_code, 403)
        saved = self.client.post(
            "/api/settings/thresholds",
            json=values,
            headers={"X-CSRF-Token": token},
        )
        self.assertEqual(saved.status_code, 200)

        restarted_app = create_app(self.config)
        self.assertEqual(
            restarted_app.extensions["server_monitor"].thresholds,
            {"cpu": 70.0, "memory": 75.0, "disk": 88.0},
        )

    def test_setup_rejects_short_password(self):
        response = self.client.get("/setup")
        token = re.search(rb'name="csrf_token" value="([^"]+)"', response.data).group(1).decode()
        response = self.client.post(
            "/setup",
            data={"csrf_token": token, "username": "operator", "password": "too-short"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"at least 12 characters", response.data)

    def test_api_token_grants_api_access_but_not_dashboard_access(self):
        class TokenConfig:
            SECRET_KEY = "test-session-secret"
            CPU_ALERT_THRESHOLD = 80
            MEMORY_ALERT_THRESHOLD = 85
            DISK_ALERT_THRESHOLD = 90
            HISTORY_LIMIT = 10
            MONITOR_API_TOKEN = "this-is-a-test-api-token-at-least-32-characters"
            MONITORING_DB_PATH = os.path.join(
                self.database_directory.name, "token.sqlite3"
            )

        with create_app(TokenConfig).test_client() as client:
            api_response = client.get(
                "/api/metrics",
                headers={"Authorization": f"Bearer {TokenConfig.MONITOR_API_TOKEN}"},
            )
            page_response = client.get(
                "/",
                headers={"Authorization": f"Bearer {TokenConfig.MONITOR_API_TOKEN}"},
            )
        self.assertEqual(api_response.status_code, 200)
        self.assertEqual(page_response.status_code, 302)


if __name__ == "__main__":
    unittest.main()
