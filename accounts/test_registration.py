"""Registration through the one surface (A1, docs/auth-surface.md).

The letters registration page at ``/accounts/register/`` was retired on 2026-12-10: the path
still resolves, but only as a redirect to allauth's ``/accounts/signup/``, and that is where
every account is created now. What the old page promised and the new one must keep -- pending
first, no privilege field accepted, signed in and shown where you stand -- is pinned here
against the new page. The losses that came with the move (the QR ``?source=`` attribution, the
view-level rate limit, the two visibility defaults) are recorded in ``docs/auth-surface.md``
section 4, and each of them is pinned as *gone*, not silently ignored.
"""

from django.conf import settings
from django.test import Client, TestCase
from django.urls import reverse

from .models import RegistrationSource, User


class RegistrationTests(TestCase):
    def payload(self, **overrides):
        data = dict(
            username="newperson",
            email="newperson@example.org",
            password1="Long-random-Register-79!",
        )
        data.update(overrides)
        return data

    def test_the_retired_path_sends_readers_to_the_one_signup_page(self):
        # A1: GET and POST both land on /accounts/signup/; the URL and its name stay, so
        # bookmarks and QR links keep resolving. A signed-in reader keeps getting their own
        # status page, which is what the old view already did.
        self.assertRedirects(self.client.get(reverse("register")), reverse("account_signup"))
        self.assertRedirects(self.client.post(reverse("register"), {"x": "1"}), reverse("account_signup"))
        user = User.objects.create_user(username="existing")
        self.client.force_login(user)
        self.assertRedirects(self.client.get(reverse("register")), reverse("participant_status"))

    def test_registration_is_pending_and_ignores_privilege_fields(self):
        response = self.client.post(
            reverse("account_signup"),
            self.payload(
                participant_status="approved",
                is_staff="1",
                is_superuser="1",
                is_collaborator="1",
                participant_reviewed_by="1",
            ),
        )
        # A3: a new account lands on its own status page -- the promise the old page made.
        self.assertRedirects(response, "/accounts/status/")
        user = User.objects.get(username="newperson")
        self.assertEqual(user.participant_status, "pending")
        self.assertFalse(user.is_staff or user.is_superuser or user.is_collaborator)
        self.assertIsNone(user.participant_reviewed_by_id)
        self.assertIsNone(user.participant_reviewed_at)
        self.assertEqual(str(user.pk), self.client.session["_auth_user_id"])

    def test_the_visibility_defaults_are_the_model_defaults(self):
        # A1's recorded loss: the old form let a signer pick two defaults, allauth's does not.
        # The model's defaults are what a new account gets, and Preferences still changes them.
        self.client.post(reverse("account_signup"), self.payload())
        user = User.objects.get(username="newperson")
        field = User._meta.get_field("default_body_visibility")
        self.assertEqual(user.default_body_visibility, field.default)
        self.assertEqual(user.default_request_visibility, User._meta.get_field("default_request_visibility").default)

    def test_the_qr_source_is_dropped_not_carried(self):
        # A1's recorded loss: allauth's form has no `source` field. The query string must still
        # be *accepted* -- a QR link that 500s or bounces is a broken sign -- and it now does
        # nothing at all. The record of what it used to do is docs/auth-surface.md section 5.
        RegistrationSource.objects.create(code="qr", label="QR")
        url = reverse("account_signup") + "?source=qr"
        self.assertEqual(self.client.get(url).status_code, 200)
        response = self.client.post(url, self.payload(source="qr"))
        self.assertRedirects(response, "/accounts/status/")
        user = User.objects.get(username="newperson")
        self.assertIsNone(user.registration_source_id)
        self.assertEqual(user.participant_status, "pending")

    def test_the_signup_budget_is_the_rate_limit_that_replaced_the_old_one(self):
        # The retired view limited signups to 10 per minute per IP; allauth's own budget is now
        # the one that runs (10 per hour per IP), configured in settings, not in a view.
        self.assertEqual(settings.ACCOUNT_RATE_LIMITS["signup"], "10/h/ip")
        self.assertEqual(settings.ACCOUNT_SIGNUP_REDIRECT_URL, "/accounts/status/")
        self.assertNotIn("registration", settings.ACCOUNT_RATE_LIMITS)

    def test_the_form_accepts_only_the_fields_it_advertises(self):
        form = self.client.get(reverse("account_signup")).context["form"]
        self.assertEqual(
            sorted(name for name in form.fields),
            sorted(["username", "email", "password1"]),
        )
        self.assertNotIn("source", form.fields)

    def test_csrf_is_still_required_and_an_existing_username_is_refused(self):
        payload = self.payload()
        self.assertEqual(
            Client(enforce_csrf_checks=True).post(reverse("account_signup"), payload).status_code,
            403,
        )
        User.objects.create_user(username="newperson")
        response = self.client.post(reverse("account_signup"), payload)
        self.assertEqual(response.status_code, 200)
        self.assertIn("username", response.context["form"].errors)
        self.assertFalse(User.objects.filter(username="newperson", email="newperson@example.org").count() > 1)