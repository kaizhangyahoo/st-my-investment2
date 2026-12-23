"""Functional tests for email/password, OAuth (Google/GitHub/Facebook), and Firestore login logging."""

import unittest
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient

from backend.app.core.config import settings
from backend.app.main import app


def _mock_response(status_code: int, payload):
    res = MagicMock()
    res.status_code = status_code
    res.json.return_value = payload
    return res


class TestAuthFlow(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_providers_endpoint_reflects_disable_auth_and_oauth_config(self):
        with patch.object(settings, "DISABLE_AUTH", False), \
             patch.object(settings, "GOOGLE_CLIENT_ID", "gid"), \
             patch.object(settings, "GOOGLE_CLIENT_SECRET", "gsec"), \
             patch.object(settings, "GITHUB_CLIENT_ID", None), \
             patch.object(settings, "GITHUB_CLIENT_SECRET", None), \
             patch.object(settings, "FACEBOOK_CLIENT_ID", "REPLACE_ME"), \
             patch.object(settings, "FACEBOOK_CLIENT_SECRET", "fsec"):
            res = self.client.get("/api/v1/auth/providers")
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.json(), {
                "auth_enabled": True,
                "google": True,
                "github": False,
                "facebook": False,
            })

    def test_me_requires_token_when_auth_enabled(self):
        with patch.object(settings, "DISABLE_AUTH", False):
            res = self.client.get("/api/v1/auth/me")
            self.assertEqual(res.status_code, 401)

        with patch.object(settings, "DISABLE_AUTH", True), \
             patch.object(settings, "ENVIRONMENT", "production"):
            res = self.client.get("/api/v1/auth/me")
            self.assertEqual(res.status_code, 401)
            providers = self.client.get("/api/v1/auth/providers")
            self.assertTrue(providers.json()["auth_enabled"])

        for env in ("development", "internal"):
            with self.subTest(env=env), \
                 patch.object(settings, "DISABLE_AUTH", True), \
                 patch.object(settings, "ENVIRONMENT", env), \
                 self.assertLogs("backend.app.core.security", level="WARNING") as captured:
                providers = self.client.get("/api/v1/auth/providers")
                self.assertFalse(providers.json()["auth_enabled"])
                res = self.client.get("/api/v1/auth/me")
                self.assertEqual(res.status_code, 200)
                self.assertEqual(res.json()["user_id"], "default")
            self.assertTrue(any("Anonymous dev identity granted" in m for m in captured.output))

    def test_email_login_and_signup_record_login_history_and_canonical_uid(self):
        with patch.object(settings, "DISABLE_AUTH", False), \
             patch("backend.app.api.v1.auth.sign_in_with_email_password", return_value={
                 "success": True,
                 "user_id": "fb-local-1",
                 "email": "alice@example.com",
                 "display_name": "Alice",
                 "id_token": "fb-tok",
             }), \
             patch("backend.app.api.v1.auth.resolve_or_create_user", return_value="canon-uid-1") as mock_resolve, \
             patch("backend.app.api.v1.auth.log_login_event", return_value=True) as mock_log:
            res = self.client.post("/api/v1/auth/login", json={"email": "alice@example.com", "password": "secret123"})
            self.assertEqual(res.status_code, 200)
            body = res.json()
            self.assertEqual(body["user_id"], "canon-uid-1")
            mock_resolve.assert_called_once_with(
                email="alice@example.com",
                name="Alice",
                provider="email",
                provider_user_id="fb-local-1",
            )
            mock_log.assert_called_once_with(
                user_email="alice@example.com",
                provider="email",
                user_name="Alice",
                user_id="canon-uid-1",
            )

            me_res = self.client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
            self.assertEqual(me_res.status_code, 200)
            self.assertEqual(me_res.json()["user_id"], "canon-uid-1")
            self.assertEqual(me_res.json()["provider"], "email")

        with patch.object(settings, "DISABLE_AUTH", False), \
             patch("backend.app.api.v1.auth.sign_up_with_email_password", return_value={
                 "success": True,
                 "user_id": "fb-local-2",
                 "email": "bob@example.com",
                 "display_name": "bob",
                 "id_token": "fb-tok-2",
             }), \
             patch("backend.app.api.v1.auth.resolve_or_create_user", return_value="canon-uid-2"), \
             patch("backend.app.api.v1.auth.log_login_event", return_value=True) as mock_log_signup:
            res = self.client.post("/api/v1/auth/signup", json={"email": "bob@example.com", "password": "secret123"})
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.json()["user_id"], "canon-uid-2")
            mock_log_signup.assert_called_once()

    def test_oauth_flow_google_github_facebook(self):
        cases = [
            (
                "google",
                {"GOOGLE_CLIENT_ID": "gid", "GOOGLE_CLIENT_SECRET": "gsec"},
                [_mock_response(200, {"sub": "g-123", "email": "u@gmail.com", "name": "G User"})],
                {"email": "u@gmail.com", "name": "G User", "provider_user_id": "g-123"},
            ),
            (
                "github",
                {"GITHUB_CLIENT_ID": "ghid", "GITHUB_CLIENT_SECRET": "ghsec"},
                [
                    _mock_response(200, {"id": 42, "login": "octo", "email": None}),
                    _mock_response(200, [{"email": "octo@github.com", "primary": True, "verified": True}]),
                ],
                {"email": "octo@github.com", "name": "octo", "provider_user_id": "42"},
            ),
            (
                "facebook",
                {"FACEBOOK_CLIENT_ID": "fbid", "FACEBOOK_CLIENT_SECRET": "fbsec"},
                [_mock_response(200, {"id": "fb-99", "name": "FB User", "email": "fb@meta.com"})],
                {"email": "fb@meta.com", "name": "FB User", "provider_user_id": "fb-99"},
            ),
        ]

        for provider, cfg, get_responses, expected in cases:
            with self.subTest(provider=provider), \
                 patch.multiple(settings, DISABLE_AUTH=False, OAUTH_REDIRECT_BASE_URL="http://localhost:5173", **cfg), \
                 patch("backend.app.services.auth_service.requests.post", return_value=_mock_response(200, {"access_token": "tok"})), \
                 patch("backend.app.services.auth_service.requests.get", side_effect=get_responses), \
                 patch("backend.app.api.v1.auth.resolve_or_create_user", return_value=f"uid-{provider}") as mock_resolve, \
                 patch("backend.app.api.v1.auth.log_login_event", return_value=True) as mock_log:
                login_res = self.client.get(f"/api/v1/auth/oauth/{provider}/login", follow_redirects=False)
                self.assertEqual(login_res.status_code, 302)
                state = parse_qs(urlparse(login_res.headers["location"]).query)["state"][0]

                cb_res = self.client.get(
                    f"/api/v1/auth/oauth/{provider}/callback",
                    params={"code": "auth-code", "state": state},
                    follow_redirects=False,
                )
                self.assertEqual(cb_res.status_code, 302)
                cb_loc = urlparse(cb_res.headers["location"])
                self.assertEqual(cb_loc.path, "/auth/callback")
                jwt_token = parse_qs(cb_loc.query)["token"][0]

                mock_resolve.assert_called_once_with(
                    email=expected["email"],
                    name=expected["name"],
                    provider=provider,
                    provider_user_id=expected["provider_user_id"],
                )
                mock_log.assert_called_once_with(
                    user_email=expected["email"],
                    provider=provider,
                    user_name=expected["name"],
                    user_id=f"uid-{provider}",
                )

                me_res = self.client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {jwt_token}"})
                self.assertEqual(me_res.status_code, 200)
                self.assertEqual(me_res.json()["provider"], provider)
                self.assertEqual(me_res.json()["user_id"], f"uid-{provider}")

    def test_oauth_callback_rejects_invalid_state(self):
        with patch.object(settings, "OAUTH_REDIRECT_BASE_URL", "http://localhost:5173"):
            res = self.client.get(
                "/api/v1/auth/oauth/google/callback",
                params={"code": "abc", "state": "tampered"},
                follow_redirects=False,
            )
            self.assertEqual(res.status_code, 302)
            self.assertIn("error=invalid_oauth_state", res.headers["location"])
