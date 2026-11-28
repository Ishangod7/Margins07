import os
import sys
import types
import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402
from app import auth as auth_mod  # noqa: E402
from app.main import app  # noqa: E402
from app.routers import auth_routes  # noqa: E402


class EmailVerificationTests(unittest.TestCase):
    def setUp(self):
        auth_routes._SIGNUP_ATTEMPTS.clear()
        auth_routes._RESEND_IP_ATTEMPTS.clear()
        auth_routes._EMAIL_RESEND_LAST.clear()
        auth_mod._TOKEN_CACHE.clear()
        auth_mod._VERIFIED_CACHE.clear()
        self.client = TestClient(app)

    def _mock_valid_invite(self, mock_admin, class_id="class-div-a"):
        table_mock = MagicMock()
        mock_admin.table.return_value = table_mock
        table_mock.select.return_value = table_mock
        table_mock.eq.return_value = table_mock
        table_mock.maybe_single.return_value = table_mock
        table_mock.execute.return_value = types.SimpleNamespace(data={"id": class_id})
        return table_mock

    @patch("app.routers.auth_routes.trigger_supabase_signup_resend")
    @patch("app.routers.auth_routes.has_custom_mailer", return_value=False)
    @patch("app.routers.auth_routes.supabase_admin")
    def test_signup_creates_unconfirmed_user_and_triggers_verification(
        self, mock_admin, _mock_custom, mock_resend
    ):
        self._mock_valid_invite(mock_admin)
        mock_admin.auth.admin.create_user.return_value = types.SimpleNamespace(
            user=types.SimpleNamespace(id="user-123", email_confirmed_at=None)
        )

        res = self.client.post(
            "/auth/signup",
            json={
                "email": "student.any@gmail.com",
                "password": "password123",
                "display_name": "Rohan Varma",
                "invite_code": "DIVA2026",
                "consent_privacy": True,
                "consent_terms": True,
            },
            headers={"origin": "http://localhost:3000"},
        )

        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assertTrue(data["ok"])
        self.assertTrue(data["requires_verification"])
        self.assertEqual(data["email"], "student.any@gmail.com")

        create_args = mock_admin.auth.admin.create_user.call_args[0][0]
        self.assertFalse(create_args["email_confirm"])
        self.assertEqual(create_args["app_metadata"], {"class_id": "class-div-a"})
        mock_resend.assert_called_once_with(
            "student.any@gmail.com", "http://localhost:3000/auth/callback"
        )

    @patch("app.routers.auth_routes.send_custom_verification_email")
    @patch("app.routers.auth_routes.has_custom_mailer", return_value=True)
    @patch("app.routers.auth_routes.supabase_admin")
    def test_signup_custom_mailer_generates_link_and_rolls_back_on_send_failure(
        self, mock_admin, _mock_custom, mock_send
    ):
        self._mock_valid_invite(mock_admin)
        mock_admin.auth.admin.generate_link.return_value = types.SimpleNamespace(
            user=types.SimpleNamespace(id="user-456"),
            properties=types.SimpleNamespace(
                hashed_token="hash_abc",
                email_otp="123456",
            ),
        )
        from fastapi import HTTPException
        mock_send.side_effect = HTTPException(502, "SMTP down")

        res = self.client.post(
            "/auth/signup",
            json={
                "email": "priya.aids@tcetmumbai.in",
                "password": "password123",
                "display_name": "Priya Nair",
                "invite_code": "DIVA2026",
                "consent_privacy": True,
                "consent_terms": True,
            },
        )

        self.assertEqual(res.status_code, 502)
        mock_admin.auth.admin.delete_user.assert_called_once_with("user-456")

    @patch("app.routers.auth_routes.trigger_supabase_signup_resend")
    @patch("app.routers.auth_routes.has_custom_mailer", return_value=False)
    @patch("app.routers.auth_routes.supabase_admin")
    def test_resend_verification_enforces_cooldown_and_hides_missing_users(
        self, mock_admin, _mock_custom, mock_resend
    ):
        unconfirmed = types.SimpleNamespace(
            id="u-1",
            email="pending.user@outlook.com",
            email_confirmed_at=None,
            app_metadata={"class_id": "class-div-a"},
            user_metadata={"display_name": "Pending Student"},
        )
        mock_admin.auth.admin.list_users.return_value = [unconfirmed]

        res1 = self.client.post(
            "/auth/resend-verification",
            json={"email": "pending.user@outlook.com"},
            headers={"origin": "https://frontend-nine-kohl-79.vercel.app"},
        )
        self.assertEqual(res1.status_code, 200, res1.text)
        mock_resend.assert_called_once_with(
            "pending.user@outlook.com", "https://frontend-nine-kohl-79.vercel.app/auth/callback"
        )

        res2 = self.client.post(
            "/auth/resend-verification",
            json={"email": "pending.user@outlook.com"},
        )
        self.assertEqual(res2.status_code, 429)
        self.assertIn("wait", res2.text.lower())

        # Non-existent email returns generic 200 without revealing account existence
        res3 = self.client.post(
            "/auth/resend-verification",
            json={"email": "nobody@tcetmumbai.in"},
        )
        self.assertEqual(res3.status_code, 200)
        self.assertNotIn("already_verified", res3.json())

    @patch("app.auth.supabase_admin")
    @patch("app.auth.jwt.decode")
    def test_get_current_user_blocks_unconfirmed_and_provisions_confirmed(
        self, mock_jwt_decode, mock_admin
    ):
        mock_jwt_decode.return_value = {"sub": "u-unconfirmed", "email": "u@tcetmumbai.in"}
        mock_admin.auth.admin.get_user_by_id.return_value = types.SimpleNamespace(
            user=types.SimpleNamespace(
                id="u-unconfirmed",
                email="u@tcetmumbai.in",
                email_confirmed_at=None,
                app_metadata={"class_id": "class-div-a"},
                user_metadata={"display_name": "Unconfirmed"},
            )
        )

        with self.assertRaises(Exception) as ctx:
            auth_mod.get_current_user("Bearer fake-jwt")
        self.assertEqual(ctx.exception.status_code, 403)
        self.assertIn("verification required", ctx.exception.detail.lower())

        # Now confirm user and verify lazy provisioning creates profile & membership
        mock_jwt_decode.return_value = {"sub": "u-confirmed", "email": "v@tcetmumbai.in"}
        mock_admin.auth.admin.get_user_by_id.return_value = types.SimpleNamespace(
            user=types.SimpleNamespace(
                id="u-confirmed",
                email="v@tcetmumbai.in",
                email_confirmed_at=datetime.now(timezone.utc),
                app_metadata={"class_id": "class-div-a"},
                user_metadata={"display_name": "Verified Student"},
            )
        )
        table_mock = MagicMock()
        mock_admin.table.return_value = table_mock
        table_mock.select.return_value = table_mock
        table_mock.eq.return_value = table_mock
        table_mock.maybe_single.return_value = table_mock
        table_mock.insert.return_value = table_mock
        table_mock.execute.side_effect = [
            types.SimpleNamespace(data=None),  # profiles check -> none yet
            types.SimpleNamespace(data=[{"id": "u-confirmed"}]),  # profiles insert
            types.SimpleNamespace(data=[{"id": "m-1"}]),  # membership insert
        ]

        user = auth_mod.get_current_user("Bearer fake-jwt-2")
        self.assertEqual(user.user_id, "u-confirmed")
        self.assertEqual(table_mock.insert.call_count, 2)


if __name__ == "__main__":
    unittest.main()
