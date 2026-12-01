"""Mail backends for the shared "Enigma Infrastructure" surfaces.

A verification email is a *side effect* of signing in or signing up. When the relay
is unreachable — a laptop with the production SMTP block still active in ``.env``,
or a real mail server having a bad afternoon — the request that triggered the send
must not turn into a 500. That is what happened on 2026-12-01: a login POST raised
``ConnectionRefusedError`` out of ``smtplib`` and the user saw a Django error page
instead of their session.

So the SMTP backend used in this project logs delivery failures loudly and reports
0 delivered messages, the same way Django's own ``fail_silently`` behaves, but with
a stack trace in the log so an actual outage stays visible instead of silent.
"""
from __future__ import annotations

import logging

from django.core.mail.backends.smtp import EmailBackend as SMTPEmailBackend

logger = logging.getLogger(__name__)


class ResilientSMTPBackend(SMTPEmailBackend):
    """SMTP delivery that degrades to a logged failure instead of an exception."""

    def send_messages(self, email_messages) -> int:
        if not email_messages:
            return 0
        try:
            return super().send_messages(email_messages)
        except Exception:  # noqa: BLE001 - any delivery failure is non-fatal here
            logger.exception(
                "Email delivery failed for %d message(s) via %s:%s (TLS=%s). "
                "The originating request continues; check the relay or switch "
                "DJANGO_EMAIL_BACKEND to the console backend for local work.",
                len(email_messages),
                self.host,
                self.port,
                self.use_tls,
            )
            return 0
