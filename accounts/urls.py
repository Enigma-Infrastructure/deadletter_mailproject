from django.shortcuts import redirect
from django.urls import path
from . import contact, oauth, views


def _fold_into_reset_flow(view_name):
    """Send an old ``django.contrib.auth`` reset URL to its allauth equivalent.

    This app is included before ``allauth.urls`` and ``django.contrib.auth.urls``, so these
    entries win: old links and bookmarks keep working instead of hitting a dead end. Any
    URL arguments (Django's ``uidb64``/``token``, which allauth does not use) are dropped —
    the visitor lands on the request form and gets a fresh link.
    """

    def legacy_reset_redirect(request, **kwargs):
        return redirect(view_name)

    legacy_reset_redirect.__name__ = f"legacy_{view_name}_redirect"
    return legacy_reset_redirect


urlpatterns = [
    path('register/', views.register, name='register'),
    path('status/', views.participant_status, name='participant_status'),
    path('preferences/', views.preferences, name='account_preferences'),
    path('contact/', contact.contact, name='account_contact'),
    path('oauth/userinfo/', oauth.userinfo, name='oauth_userinfo'),

    # django.contrib.auth's password-reset names, folded into the django-allauth
    # flow: one implementation, themed like the rest of the shared auth surface.
    path('password_reset/', _fold_into_reset_flow('account_reset_password'), name='password_reset'),
    path('password_reset/done/', _fold_into_reset_flow('account_reset_password_done'), name='password_reset_done'),
    path('reset/done/', _fold_into_reset_flow('account_reset_password_from_key_done'), name='password_reset_complete'),
    path('reset/<uidb64>/<token>/', _fold_into_reset_flow('account_reset_password'), name='password_reset_confirm'),

    # The same applies to django.contrib.auth's change-password names: they render
    # the admin's own template when left alone, which is the wrong surface for a
    # player. allauth has no separate "done" page (it redirects after the change),
    # so both names land on the themed form.
    path('password_change/', _fold_into_reset_flow('account_change_password'), name='password_change'),
    path('password_change/done/', _fold_into_reset_flow('account_change_password'), name='password_change_done'),
]
