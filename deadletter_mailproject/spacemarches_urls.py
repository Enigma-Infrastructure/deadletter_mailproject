from django.contrib.auth import views as auth_views
from django.contrib import admin
from django.urls import path, include
from oauth2_provider.urls import app_name as oauth2_app_name, base_urlpatterns as oauth2_base_urlpatterns
from spacemarches import views as spacemarches_views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("o/", include((oauth2_base_urlpatterns, oauth2_app_name), namespace="oauth2_provider")),
    path("accounts/", include("accounts.urls")),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="account_logout"),
    path("accounts/", include("allauth.urls")),
    path("accounts/", include("django.contrib.auth.urls")),
    path("", spacemarches_views.portal, name="home"),  # fixes {% url 'home' %} on spacemarches.space
    path("spacemarches/", include("spacemarches.urls")),
    path("", include("spacemarches.urls")),
]