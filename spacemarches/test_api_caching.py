"""The MeshNet JSON endpoints must be cheap to re-read and cheap to move.

The pack payload is about a megabyte and the client asks for it on every page load, so the
server hands out an ETag (a repeat visit answers 304 with no body) and Cache-Control keeps the
copy in the browser rather than an intermediary. Compression does the rest.
"""
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from spacemarches.models import DesignPack

LONG_DESCRIPTION = "Storyteller reference material. " * 40


class MeshnetPackCachingTests(TestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse("spacemarches:api_meshnet_packs")
        self.pack = DesignPack.objects.create(
            slug="cache-probe",
            name="Cache Probe",
            description=LONG_DESCRIPTION,
            is_public=True,
        )

    def test_payload_advertises_a_validator_and_private_cache(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertIn("ETag", response.headers)
        # Private, even for anonymous callers: no intermediary should hold a copy of
        # material that may later be restricted.
        self.assertEqual(response["Cache-Control"], "private, max-age=300")

    def test_a_repeat_request_is_answered_without_a_body(self):
        first = self.client.get(self.url)
        etag = first["ETag"]
        repeat = self.client.get(self.url, HTTP_IF_NONE_MATCH=etag)
        self.assertEqual(repeat.status_code, 304)
        self.assertEqual(repeat.content, b"")

    def test_the_validator_changes_when_the_data_changes(self):
        first = self.client.get(self.url)
        self.pack.name = "Cache Probe Renamed"
        self.pack.save(update_fields=["name", "updated_at"])
        second = self.client.get(self.url)
        self.assertNotEqual(first["ETag"], second["ETag"])
        stale = self.client.get(self.url, HTTP_IF_NONE_MATCH=first["ETag"])
        self.assertEqual(stale.status_code, 200)

    def test_the_payload_is_compressed_on_request(self):
        response = self.client.get(self.url, HTTP_ACCEPT_ENCODING="gzip")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("Content-Encoding"), "gzip")

    def test_api_paths_are_marked_noindex(self):
        response = self.client.get(self.url)
        self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow, noarchive")


class Ep2ListCachingTests(TestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse("spacemarches:api_ep2_data")

    def test_ep2_list_also_validates(self):
        first = self.client.get(self.url)
        self.assertEqual(first.status_code, 200)
        self.assertIn("ETag", first.headers)
        repeat = self.client.get(self.url, HTTP_IF_NONE_MATCH=first["ETag"])
        self.assertEqual(repeat.status_code, 304)


class ThrottleExemptionTests(TestCase):
    """A Storyteller's own browsing must not be throttled."""

    def setUp(self):
        cache.clear()
        self.url = reverse("spacemarches:api_meshnet_packs")
        from django.contrib.auth import get_user_model

        self.st = get_user_model().objects.create_user(
            username="throttle-st", password="pw-throttle-12345", is_st=True
        )

    def test_storytellers_are_exempt(self):
        self.client.force_login(self.st)
        with override_settings(API_THROTTLE_MAX_REQUESTS=1, API_THROTTLE_WINDOW_SECONDS=60):
            for _ in range(3):
                self.assertEqual(self.client.get(self.url).status_code, 200)
