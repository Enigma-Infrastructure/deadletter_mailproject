"""Where a visitor goes after signing in, when they did not say where they were going.

One login serves several products, and `accounts/theme.py` already resolves which product's palette
the shared door should wear. What it did not decide is the *destination*: `LOGIN_REDIRECT_URL` is a
single Deadletter path, so a login arriving with no `next` landed on the Deadletter desk whatever
product the visitor had been reading -- a typed or bookmarked login URL, or the "Return to sign in"
link on the 429 page, which carries none (D77b).

Allauth's own precedence does the rest: an explicit `next` wins over anything returned here, so this
only decides the case with nothing to honour.
"""

from allauth.account.adapter import DefaultAccountAdapter
from django.urls import reverse

from accounts.theme import DEFAULT_SURFACE, get_surface, resolve_surface


class SurfaceAccountAdapter(DefaultAccountAdapter):
    """Send a visitor back to the product whose door they came in through."""

    def get_login_redirect_url(self, request) -> str:
        surface = resolve_surface(request)
        if surface == DEFAULT_SURFACE:
            # Deadletter's destination is the desk, which `LOGIN_REDIRECT_URL` names and means: the
            # desk is where a writer starts rather than the site's front page. So the default
            # surface keeps the setting, and only another product's visitor is moved.
            return super().get_login_redirect_url(request)
        return reverse(get_surface(surface)["home_url_name"])
