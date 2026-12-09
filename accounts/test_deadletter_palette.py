"""The Deadletter Mail palette, and which pages are expected to wear which part of it.

Split on 2026-12-05, when this branch met `d3f4e40` on `main`. That commit asserted the
whole site chrome -- the palette panel, its contrast controls, the header navigation and the
letters CTA -- on `login` and `register`, which pass on `main` because there the login page
extends `base.html`. This branch serves the eleven auth pages from
`templates/account/_auth_shell.html`, one card by contract (`test_account_layout.py`), and
the merge is where the two designs met.

The decision, taken with the product owner: **the palette engine reaches every Deadletter
page, the site chrome only reaches the pages that have chrome.** So the auth pages load
`data-deadletter-theme`, `css/deadletter-theme.css`, the shared prepaint and
`spacemarches/spacemarches-palette.js` -- all declared once per surface in
`accounts/theme.py`, read by both `base.html` and the auth shell -- and the panel and
navigation stay asserted on the pages that render them. Before this, the login page said
"this page is wearing the Deadletter Mail palette" while loading none of it, which is the
inconsistency the merge exposed rather than caused.
"""

from django.test import TestCase
from django.urls import reverse

from .models import User

# Pages served by `base.html` with the site header around them.
CHROME_PAGES = ('home', 'request_a_letter')

# `home`, `request_a_letter` and the auth pages -- every door into Deadletter Mail.
# `account_signup` is the registration door (A1, docs/auth-surface.md): `/accounts/register/`
# only redirects there, so the palette is asserted on the page that renders.
PALETTE_PAGES = ('home', 'login', 'account_signup', 'request_a_letter')

NAVIGATION = (
    ('/write/request/', 'Get a Letter'),
    ('/letters/write/queue/', 'Write a Letter'),
    ('/letters/carry/', 'Traveling? Take a Letter!'),
    ('/letters/found/', 'I Found a Letter'),
    ('/letters/received/', 'I got a Letter!'),
)


class DeadletterPaletteTests(TestCase):
    def test_the_palette_engine_is_loaded_on_public_and_account_pages(self):
        for name in PALETTE_PAGES:
            with self.subTest(page=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'data-deadletter-theme')
                self.assertContains(response, 'spacemarches/spacemarches-palette.js')
                self.assertContains(response, 'css/deadletter-theme.css')
                # The prepaint, included by `base.html` and by the auth shell so a cached
                # palette is applied before first paint on either.
                self.assertContains(response, 'deadletter-style-cache-v1')
                self.assertNotContains(response, 'href="' + reverse('account_preferences') + '"')

    def test_the_site_chrome_appears_on_the_pages_that_have_it(self):
        for name in CHROME_PAGES:
            with self.subTest(page=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'id="sm-palette-panel"')
                self.assertContains(response, 'data-sm-set-contrast="1"')
                self.assertContains(response, 'id="sm-reduced-motion"')
                for path, label in NAVIGATION:
                    self.assertContains(response, f'href="{path}">{label}</a>')
                self.assertContains(response, 'class="btn btn-gold" href="/letters/received/"')

    def test_the_auth_pages_declare_the_surface_they_wear(self):
        """A page whose copy names a palette must load that palette, and only it.

        The copy is the promise: `account/login.html` and `account/signup.html` tell the
        visitor which palette they are looking at. The panel is chrome and stays on the
        pages that have a header -- pinned here so a later fix for one of these cannot
        quietly drag the whole header onto the shared door.
        """
        claimed = 'This page is wearing the <strong>Deadletter Mail</strong> palette'
        self.assertContains(self.client.get(reverse('login')), claimed)
        self.assertContains(self.client.get(reverse('account_signup')), claimed)
        for name in ('login', 'account_signup'):
            with self.subTest(page=name):
                self.assertNotContains(self.client.get(reverse(name)), 'id="sm-palette-panel"')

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
