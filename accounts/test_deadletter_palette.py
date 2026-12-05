from django.test import TestCase
from django.urls import reverse

from .models import User


class DeadletterPaletteTests(TestCase):
    def test_theme_and_navigation_appear_on_public_and_account_pages(self):
        actions = (
            ('/write/request/', 'Get a Letter'),
            ('/letters/write/queue/', 'Write a Letter'),
            ('/letters/carry/', 'Traveling? Take a Letter!'),
            ('/letters/found/', 'I Found a Letter'),
            ('/letters/received/', 'I got a Letter!'),
        )
        for name in ('home', 'login', 'register', 'request_a_letter'):
            with self.subTest(page=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'data-deadletter-theme')
                self.assertContains(response, 'spacemarches/spacemarches-palette.js')
                self.assertContains(response, 'css/deadletter-theme.css')
                self.assertContains(response, 'id="sm-palette-panel"')
                self.assertContains(response, 'data-sm-set-contrast="1"')
                self.assertContains(response, 'id="sm-reduced-motion"')
                for path, label in actions:
                    self.assertContains(response, f'href="{path}">{label}</a>')
                self.assertContains(response, 'class="btn btn-gold" href="/letters/received/"')
                self.assertNotContains(response, 'href="' + reverse('account_preferences') + '"')

    def test_account_menu_respects_authentication_and_staff(self):
        user = User.objects.create_user(username='palette-user', password='test-pass')
        self.client.force_login(user)
        response = self.client.get(reverse('home'))
        self.assertContains(response, 'href="' + reverse('account_preferences') + '"')
        self.assertContains(response, 'action="' + reverse('logout') + '"')
        self.assertNotContains(response, 'href="' + reverse('admin_hub') + '"')
        user.is_staff = True
        user.save(update_fields=['is_staff'])
        self.assertContains(self.client.get(reverse('home')), 'href="' + reverse('admin_hub') + '"')
