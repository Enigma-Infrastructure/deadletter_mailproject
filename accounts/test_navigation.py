from urllib.parse import unquote

from django.contrib.auth.models import Permission
from django.test import Client, TestCase
from django.urls import reverse
from .models import User

class AccountNavigationTests(TestCase):
    def test_anonymous_home_and_login_offer_registration(self):
        for name in ('home', 'login'):
            with self.subTest(page=name):
                response = self.client.get(reverse(name))
                self.assertContains(response, 'href="' + reverse('account_signup') + '"')
                self.assertNotContains(response, 'href="' + reverse('account_preferences') + '"')
                # A2 (docs/auth-surface.md): there is no second door any more.
                self.assertNotContains(response, 'Legacy registration')
                self.assertNotContains(response, 'href="' + reverse('register') + '"')
        home = self.client.get(reverse('home'))
        self.assertContains(home, 'New accounts start pending organizer approval.')
        self.assertContains(home, 'Participant-only protection is not yet implemented')

    def test_home_to_registration_journey(self):
        self.assertContains(self.client.get(reverse('home')), 'Register')
        response = self.client.get(reverse('register'))
        self.assertRedirects(response, reverse('account_signup'))
        signup = self.client.get(reverse('account_signup'))
        self.assertTemplateUsed(signup, 'account/signup.html')
        self.assertContains(signup, 'Create Account')

    def test_account_navigation_for_all_participation_states(self):
        user = User.objects.create_user(username='participant')
        self.client.force_login(user)
        for status in ('pending', 'approved', 'rejected', 'suspended'):
            User.objects.filter(pk=user.pk).update(participant_status=status)
            with self.subTest(status=status):
                response = self.client.get(reverse('home'))
                for name in ('participant_status', 'account_preferences'):
                    self.assertContains(response, 'href="' + reverse(name) + '"')
                self.assertNotContains(response, 'href="' + reverse('account_signup') + '"')
                self.assertNotContains(response, 'href="' + reverse('admin_hub') + '"')
        self.assertRedirects(self.client.get(reverse('register')), reverse('participant_status'))

    def test_admin_hub_account_links_respect_permissions(self):
        staff = User.objects.create_user(username='staff', is_staff=True)
        self.client.force_login(staff)
        response = self.client.get(reverse('admin_hub'))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Review participants')
        self.assertNotContains(response, 'Registration sources')
        staff.user_permissions.add(Permission.objects.get(content_type__app_label='accounts', codename='change_user'))
        response = self.client.get(reverse('admin_hub'))
        self.assertContains(response, 'Review participants')
        self.assertNotContains(response, 'Registration sources')
        staff.user_permissions.add(Permission.objects.get(content_type__app_label='accounts', codename='view_registrationsource'))
        self.assertContains(self.client.get(reverse('admin_hub')), 'Registration sources')

    def test_superuser_navigation_and_participant_exclusion(self):
        admin = User.objects.create_superuser(username='admin', password='Navigation-79!')
        self.client.force_login(admin)
        self.assertContains(self.client.get(reverse('home')), 'href="' + reverse('admin_hub') + '"')
        response = self.client.get(reverse('admin_hub'))
        self.assertContains(response, 'Review participants')
        self.assertContains(response, 'Registration sources')
        user = User.objects.create_user(username='ordinary', participant_status='approved')
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse('admin_hub')).status_code, 302)

    def test_logout_form_requires_csrf_and_post(self):
        user = User.objects.create_user(username='logout-user')
        client = Client(enforce_csrf_checks=True)
        client.force_login(user)
        response = client.get(reverse('home'))
        self.assertContains(response, 'action="' + reverse('logout') + '"')
        self.assertNotContains(response, 'href="' + reverse('logout') + '"')
        self.assertEqual(client.get(reverse('logout')).status_code, 405)
        self.assertEqual(client.post(reverse('logout')).status_code, 403)
        token = client.cookies['csrftoken'].value
        response = client.post(reverse('logout'), {'csrfmiddlewaretoken': token})
        self.assertIn(response.status_code, (200, 302))
        self.assertNotIn('_auth_user_id', client.session)


class SignInDoorTests(TestCase):
    """The two doors a reader meets (A1-A6, docs/auth-surface.md).

    One registration surface, one Discord door above the form on both pages, and no template
    in the repository still pointing at the retired letters pages.
    """

    def test_the_retired_templates_are_gone(self):
        from django.template import TemplateDoesNotExist
        from django.template.loader import get_template

        for name in ("registration/register.html", "registration/login.html"):
            with self.subTest(template=name):
                with self.assertRaises(TemplateDoesNotExist):
                    get_template(name)

    def test_no_template_reverses_the_retired_path(self):
        from pathlib import Path

        from django.conf import settings

        base = Path(settings.BASE_DIR)
        offenders = []
        for root in (base / "templates", base / "spacemarches" / "templates"):
            for path in root.rglob("*.html"):
                source = path.read_text(encoding="utf-8", errors="ignore")
                if "url 'register'" in source or 'url "register"' in source:
                    offenders.append(str(path.relative_to(base)))
        self.assertEqual(offenders, [])

    def test_the_discord_door_is_a_button_above_the_form_on_both_pages(self):
        for name in ("login", "account_signup"):
            with self.subTest(page=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)
                page = response.content.decode()
                door = page.index('<a class="ei-discord-btn"')
                form = page.index("<form")
                self.assertLess(door, form, "the door sits above the form (A4)")
                self.assertContains(response, "Continue with Discord")
                # The mark is drawn in the page: an <svg> inside the door's own anchor.
                anchor = page[door:page.index("</a>", door)]
                self.assertIn("<svg", anchor)
                self.assertIn("discord", anchor)
                self.assertNotContains(response, "Legacy registration")

    def test_the_discord_door_keeps_the_reader_next(self):
        # A reader sent to sign in from a board goes back to it: `provider_login_url` carries
        # the request's next itself, so the door needs no query string of its own.
        response = self.client.get(reverse("login") + "?next=/spacemarches/hex/7WMGD8/")
        page = response.content.decode()
        door = page.index('<a class="ei-discord-btn"')
        anchor = unquote(page[door:page.index("</a>", door)])
        self.assertIn("spacemarches/hex/7WMGD8", anchor)
