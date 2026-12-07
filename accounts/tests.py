import re
from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import User


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
@override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        },
    }
)
class PasswordResetTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="employee1",
            email="employee1@example.com",
            password="Original-password-123!",
        )
        self.url = reverse("accounts:password_reset")

    def request_code(self, identifier="employee1"):
        return self.client.post(
            self.url,
            {"action": "request", "identifier": identifier},
            follow=True,
        )

    def get_security_code(self):
        match = re.search(r"is (\d{6})", mail.outbox[-1].body)
        self.assertIsNotNone(match)
        return match.group(1)

    def verify_code(self, code, password="New-password-987!Secure"):
        return self.client.post(
            self.url,
            {
                "action": "verify",
                "security_code": code,
                "new_password1": password,
                "new_password2": password,
            },
        )

    def test_request_by_username_sends_code_and_shows_verification_form(self):
        response = self.request_code()

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "If an active account matches")
        self.assertContains(response, "6-digit security code")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.user.email])
        self.assertEqual(len(self.get_security_code()), 6)
        self.assertNotIn(
            self.get_security_code(),
            str(self.client.session["password_reset"]["code_hash"]),
        )

    def test_request_by_email_sends_code(self):
        self.request_code("employee1@example.com")

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.user.email])

    def test_unknown_identifier_has_same_response_without_sending_email(self):
        response = self.request_code("not-a-user")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "If an active account matches")
        self.assertEqual(len(mail.outbox), 0)

    def test_valid_code_changes_password_and_redirects_to_login(self):
        self.request_code()
        code = self.get_security_code()

        response = self.verify_code(code)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("accounts:login"))
        login_response = self.client.get(reverse("accounts:login"))
        self.assertContains(login_response, "Your password was updated successfully")
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("New-password-987!Secure"))

    def test_incorrect_code_does_not_change_password(self):
        self.request_code()
        valid_code = self.get_security_code()
        incorrect_code = "000000" if valid_code != "000000" else "000001"

        response = self.verify_code(incorrect_code)

        self.assertContains(response, "security code is incorrect")
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Original-password-123!"))

    def test_password_mismatch_keeps_reset_flow_open(self):
        self.request_code()
        code = self.get_security_code()
        response = self.client.post(
            self.url,
            {
                "action": "verify",
                "security_code": code,
                "new_password1": "New-password-987!Secure",
                "new_password2": "Different-password-321!",
            },
        )

        self.assertContains(response, "passwords do not match")
        self.assertIn("password_reset", self.client.session)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Original-password-123!"))

    def test_expired_code_is_rejected(self):
        self.request_code()
        code = self.get_security_code()
        expired_at = timezone.now() + timedelta(minutes=11)

        with patch("accounts.views.timezone.now", return_value=expired_at):
            response = self.verify_code(code)

        self.assertContains(response, "code is invalid or expired")
        self.assertNotIn("password_reset", self.client.session)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Original-password-123!"))

    def test_security_code_is_invalidated_after_five_attempts(self):
        self.request_code()
        valid_code = self.get_security_code()
        incorrect_code = "000000" if valid_code != "000000" else "000001"

        for _ in range(5):
            response = self.verify_code(incorrect_code)

        self.assertContains(response, "Too many attempts")
        self.assertNotIn("password_reset", self.client.session)
