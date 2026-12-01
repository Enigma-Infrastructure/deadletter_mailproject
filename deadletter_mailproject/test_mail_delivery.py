"""Signing in must not depend on the mail relay.

Investigated 2026-12-01: ``POST /accounts/login/`` returned 500 with
``ConnectionRefusedError`` out of ``smtplib``. Three defects stacked up:

1. ``ACCOUNT_SIGNUP_FIELDS`` had no ``password1`` entry. allauth derives the
   *login* form's password field from that list
   (``LoginForm._setup_password_field``), so the login form was passwordless and
   every sign-in fell through to allauth's "email me a login code" flow.
2. That flow sends mail, and the local ``.env`` had the production SMTP block
   active (``127.0.0.1:587``) with no relay listening.
3. Django's plain SMTP backend raises the connection error into the view, so the
   player saw a 500 instead of a login.

Fixes under test here: the login form is password-based again (so sign-in never
touches the relay), relay variables actually reach the dev settings, and
``deadletter_mailproject.mail_backends.ResilientSMTPBackend`` logs a delivery
failure instead of raising it into whatever request triggered the send.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.mail.backends.smtp import EmailBackend as SMTPEmailBackend
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from allauth.account.forms import LoginForm
from allauth.account.models import EmailAddress

from deadletter_mailproject.mail_backends import ResilientSMTPBackend

User = get_user_model()

BASE_DIR = Path(__file__).resolve().parent.parent

# Port 1 is reserved and refuses immediately, so these fail fast without
# depending on a particular kind of relay absence.
DEAD_RELAY = {
    "EMAIL_HOST": "127.0.0.1",
    "EMAIL_PORT": 1,
    "EMAIL_TIMEOUT": 2,
    "EMAIL_USE_TLS": False,
    "EMAIL_USE_SSL": False,
}
STRICT_SMTP = "django.core.mail.backends.smtp.EmailBackend"
RESILIENT = "deadletter_mailproject.mail_backends.ResilientSMTPBackend"


class ResilientBackendTests(SimpleTestCase):
    def test_a_refused_connection_returns_zero_instead_of_raising(self):
        backend = ResilientSMTPBackend(host="127.0.0.1", port=1, timeout=2)
        message = mail.EmailMessage("Subject", "Body", "from@example.com", ["to@example.com"])
        with self.assertLogs("deadletter_mailproject.mail_backends", level="ERROR") as captured:
            self.assertEqual(backend.send_messages([message]), 0)
        self.assertIn("Email delivery failed", captured.output[0])

    def test_the_plain_django_backend_still_raises_so_the_wrapper_matters(self):
        backend = SMTPEmailBackend(host="127.0.0.1", port=1, timeout=2)
        message = mail.EmailMessage("Subject", "Body", "from@example.com", ["to@example.com"])
        with self.assertRaises(OSError):
            backend.send_messages([message])

    def test_no_messages_is_not_an_error(self):
        backend = ResilientSMTPBackend(host="127.0.0.1", port=1, timeout=2)
        self.assertEqual(backend.send_messages([]), 0)


class SettingsEnvironmentTests(SimpleTestCase):
    """The relay variables must actually reach the settings module."""

    def read_settings(self, **overrides):
        environment = {
            key: value for key, value in os.environ.items() if not key.startswith("DJANGO_")
        }
        environment["DJANGO_SKIP_DOTENV"] = "1"
        environment["DJANGO_SETTINGS_MODULE"] = "deadletter_mailproject.settings"
        environment.update(overrides)
        script = (
            "import json; from django.conf import settings as s; "
            "print(json.dumps({'backend': s.EMAIL_BACKEND, 'host': s.EMAIL_HOST, "
            "'port': s.EMAIL_PORT, 'tls': s.EMAIL_USE_TLS, 'ssl': s.EMAIL_USE_SSL, "
            "'timeout': s.EMAIL_TIMEOUT, 'user': s.EMAIL_HOST_USER}))"
        )
        result = subprocess.run(
            [sys.executable, "-c", script],
            env=environment,
            cwd=BASE_DIR,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout.strip().splitlines()[-1])

    def test_relay_variables_are_honoured(self):
        values = self.read_settings(
            DJANGO_EMAIL_BACKEND=STRICT_SMTP,
            DJANGO_EMAIL_HOST="relay.example.com",
            DJANGO_EMAIL_PORT="2525",
            DJANGO_EMAIL_USE_TLS="true",
            DJANGO_EMAIL_TIMEOUT="3",
            DJANGO_EMAIL_HOST_USER="noreply@enigmainfrastructure.com",
        )
        self.assertEqual(values["backend"], RESILIENT)
        self.assertEqual(values["host"], "relay.example.com")
        self.assertEqual(values["port"], 2525)
        self.assertTrue(values["tls"])
        self.assertEqual(values["timeout"], 3)
        self.assertEqual(values["user"], "noreply@enigmainfrastructure.com")

    def test_defaults_stay_local_and_console_based(self):
        values = self.read_settings()
        self.assertEqual(values["backend"], "django.core.mail.backends.console.EmailBackend")
        self.assertEqual(values["host"], "localhost")
        self.assertEqual(values["port"], 25)
        self.assertFalse(values["tls"])


class LoginFormShapeTests(SimpleTestCase):
    def test_the_login_form_asks_for_a_password(self):
        """Guards the allauth trap: no ``password1`` in SIGNUP_FIELDS deletes it."""
        fields = LoginForm().fields
        self.assertIn("password", fields)
        self.assertTrue(fields["password"].required)


@override_settings(EMAIL_BACKEND=STRICT_SMTP, **DEAD_RELAY)
class LoginNeverTouchesTheRelayTests(TestCase):
    """The reported failure: sign in while the relay is unreachable.

    The strict SMTP backend is installed on purpose — if signing in attempted to
    send anything at all, these tests would raise instead of passing.
    """

    def setUp(self):
        self.password = "pw-mail-12345"
        self.user = User.objects.create_user(
            username="relay-victim", password=self.password, email="relay-victim@example.com"
        )
        EmailAddress.objects.create(
            user=self.user, email=self.user.email, verified=False, primary=True
        )

    def test_login_by_username_succeeds(self):
        response = self.client.post(
            reverse("account_login"), {"login": "relay-victim", "password": self.password}
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)

    def test_login_by_email_succeeds(self):
        client = self.client_class()
        response = client.post(
            reverse("account_login"),
            {"login": "relay-victim@example.com", "password": self.password},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(int(client.session["_auth_user_id"]), self.user.pk)

    def test_no_mail_is_attempted_for_a_sign_in(self):
        with patch.object(SMTPEmailBackend, "send_messages", side_effect=AssertionError("mail sent")):
            response = self.client.post(
                reverse("account_login"), {"login": "relay-victim", "password": self.password}
            )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)


@override_settings(EMAIL_BACKEND=RESILIENT, **DEAD_RELAY)
class MailFailuresDoNotBreakRequestsTests(TestCase):
    """Flows that legitimately send mail must survive a dead relay."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="relay-victim", password="pw-mail-12345", email="relay-victim@example.com"
        )
        EmailAddress.objects.create(
            user=self.user, email=self.user.email, verified=False, primary=True
        )

    def test_signup_with_optional_verification_still_completes(self):
        with self.assertLogs("deadletter_mailproject.mail_backends", level="ERROR"):
            response = self.client.post(
                reverse("account_signup"),
                {
                    "username": "fresh-recruit",
                    "email": "fresh-recruit@example.com",
                    "password1": "pw-signup-12345",
                },
            )
        self.assertNotEqual(response.status_code, 500)
        self.assertTrue(User.objects.filter(username="fresh-recruit").exists())

    def test_password_reset_request_still_redirects(self):
        with self.assertLogs("deadletter_mailproject.mail_backends", level="ERROR"):
            response = self.client.post(
                reverse("account_reset_password"), {"email": self.user.email}
            )
        self.assertNotEqual(response.status_code, 500)
        self.assertEqual(response.status_code, 302)

    @override_settings(EMAIL_BACKEND=STRICT_SMTP)
    def test_the_unprotected_backend_reproduces_the_original_500(self):
        with self.assertRaises(OSError):
            self.client.post(
                reverse("account_signup"),
                {
                    "username": "boom-recruit",
                    "email": "boom-recruit@example.com",
                    "password1": "pw-signup-12345",
                },
            )


class ConsoleBackendStillDeliversTests(TestCase):
    """The default local setup must keep working with no mail server at all."""

    def test_default_backend_writes_to_the_console_outbox(self):
        mail.send_mail("Local check", "Body", "noreply@example.com", ["player@example.com"])
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].subject, "Local check")
