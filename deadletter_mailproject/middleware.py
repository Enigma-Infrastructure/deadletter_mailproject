"""Traffic hardening for the machine-facing and session-bound surfaces.

Two jobs, both cheap enough to run on every request:

``NoIndexMiddleware``
    Non-public paths (accounts, admin, the JSON APIs, the letter desk) are not content.
    Indexing them costs bandwidth and can put a player's private view into a search
    result. The public pages stay indexable on purpose.

``ApiThrottleMiddleware``
    A per-caller ceiling on the JSON endpoints. Without it one anonymous caller can pull
    the ~1MB MeshNet pack payload as fast as the box can serialise it. Staff and
    Storytellers are exempt so internal tooling and the MeshNet dev workflow are never
    throttled by their own browsing.

Neither is a substitute for authorisation: requests that pass through here still meet the
view's own permission checks.
"""
from __future__ import annotations

import logging

from django.conf import settings
from django.http import HttpResponse

logger = logging.getLogger(__name__)

DEFAULT_NOINDEX_PREFIXES = (
    "/accounts/",
    "/admin/",
    "/o/",
    "/write/",
    "/letters/",
    "/scan/",
    "/spacemarches/api/",
    "/api/",
)

# Only the bulk JSON endpoints are worth throttling this way; the page views are
# already served from templates and the static bundle comes from the web server.
DEFAULT_THROTTLE_PREFIXES = (
    "/spacemarches/api/",
)


class NoIndexMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.prefixes = tuple(
            getattr(settings, "NOINDEX_PATH_PREFIXES", DEFAULT_NOINDEX_PREFIXES)
        )

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith(self.prefixes):
            response.headers["X-Robots-Tag"] = "noindex, nofollow, noarchive"
        return response


class ApiThrottleMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.prefixes = tuple(
            getattr(settings, "API_THROTTLE_PATH_PREFIXES", DEFAULT_THROTTLE_PREFIXES)
        )
        self.max_requests = getattr(settings, "API_THROTTLE_MAX_REQUESTS", 120)
        self.window_seconds = getattr(settings, "API_THROTTLE_WINDOW_SECONDS", 60)
        self.sustained_requests = getattr(settings, "API_THROTTLE_SUSTAINED_REQUESTS", 1200)
        self.sustained_window_seconds = getattr(
            settings, "API_THROTTLE_SUSTAINED_WINDOW_SECONDS", 3600
        )

    def __call__(self, request):
        if request.path.startswith(self.prefixes) and not self._exempt(request):
            from letters.ratelimit import check_rate_limit, rate_limit_response

            # A burst ceiling alone is easy to sit just under, so pair it with a
            # longer window: normal browsing never notices, a scraper runs out.
            within_burst = check_rate_limit(
                request, "api_burst", max_requests=self.max_requests, window_seconds=self.window_seconds
            )
            within_sustained = within_burst and check_rate_limit(
                request,
                "api_sustained",
                max_requests=self.sustained_requests,
                window_seconds=self.sustained_window_seconds,
            )
            if not (within_burst and within_sustained):
                logger.warning("Throttled %s %s", request.method, request.path)
                return rate_limit_response(retry_after=self.window_seconds, request=request)
        return self.get_response(request)

    @staticmethod
    def _exempt(request) -> bool:
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return False
        return bool(getattr(user, "is_staff", False) or getattr(user, "is_st", False))


def robots_txt(request) -> HttpResponse:
    """Serve robots.txt from a template so the disallow list lives with the code.

    robots.txt is a request, not an enforcement: crawlers that ignore it still meet
    ``ApiThrottleMiddleware`` and the ``X-Robots-Tag`` header.
    """
    from django.template.loader import render_to_string

    return HttpResponse(
        render_to_string("robots.txt", request=request).strip() + "\n",
        content_type="text/plain; charset=utf-8",
    )
