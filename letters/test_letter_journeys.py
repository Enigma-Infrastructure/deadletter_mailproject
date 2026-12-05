from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from .models import LetterHop, LetterInstance, Stamp, StampUpdate


class LetterJourneyTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.letter = LetterInstance.objects.create(is_public=True, status="traveling")
        self.stamp = Stamp.objects.create(letter=self.letter)
        self.scan_url = reverse("scan_stamp", kwargs={"number": self.stamp.number})

    def test_homepage_links_to_all_journeys(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, "social place")
        self.assertContains(response, "not a home address")
        for route in ("request_a_letter", "letter_write_queue", "carry_list", "letter_found", "letter_received"):
            self.assertContains(response, reverse(route))

    def test_found_and_received_are_distinct_and_explain_public_updates(self):
        found = self.client.get(reverse("letter_found"))
        received = self.client.get(reverse("letter_received"))
        self.assertContains(found, "I found a letter")
        self.assertContains(received, "I received a letter")
        for response in (found, received):
            self.assertContains(response, reverse("scan_home"))
            self.assertContains(response, "visible to anyone online")
        self.assertContains(received, "Delivered it")
        self.assertContains(received, "how many hands you think it passed through")
        self.assertContains(received, "not a private survey")
        self.assertContains(received, "no readable stamp number")

    def test_stamp_entry_redirects_to_existing_guarded_flow(self):
        response = self.client.post(reverse("scan_home"), {"number": self.stamp.number.lower()})
        self.assertRedirects(response, self.scan_url)
        page = self.client.get(self.scan_url)
        self.assertContains(page, "Delivered it")
        self.assertContains(page, "Public update")

    def test_recipient_can_record_delivery_without_optional_details(self):
        response = self.client.post(self.scan_url, {"kind": "delivered"})
        self.assertRedirects(response, self.scan_url)
        self.letter.refresh_from_db()
        self.assertEqual(self.letter.status, "delivered")
        update = StampUpdate.objects.get(stamp=self.stamp)
        self.assertEqual(update.kind, "delivered")
        self.assertEqual(update.note, "")
        self.assertIsNone(update.place_id)
        self.assertIsNone(update.media_id)
        self.assertEqual(LetterHop.objects.get(letter=self.letter).status, "delivered")

    def test_invalid_update_does_not_change_letter_and_keeps_choice_selector(self):
        response = self.client.post(self.scan_url, {"kind": "not-a-kind"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("kind", response.context["form"].errors)
        self.assertContains(response, 'name="kind"')
        self.assertContains(response, "Delivered it")
        self.assertContains(response, "Public update")
        self.letter.refresh_from_db()
        self.assertEqual(self.letter.status, "traveling")
        self.assertFalse(StampUpdate.objects.exists())
        self.assertFalse(LetterHop.objects.exists())

    def test_private_and_inactive_stamps_stay_inaccessible(self):
        for attrs in ({"is_public": False}, {"is_public": True}):
            letter = LetterInstance.objects.create(**attrs)
            stamp = Stamp.objects.create(letter=letter, is_active=False if attrs["is_public"] else True)
            url = reverse("scan_stamp", kwargs={"number": stamp.number})
            self.assertEqual(self.client.get(url).status_code, 404)
            self.assertEqual(self.client.post(url, {"kind": "delivered"}).status_code, 404)
            self.assertFalse(StampUpdate.objects.filter(stamp=stamp).exists())
