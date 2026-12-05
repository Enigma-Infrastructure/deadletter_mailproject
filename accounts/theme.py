"""Shared "Enigma Infrastructure" auth theming.

One login serves several surfaces (Deadletter Mail, Spacemarches, and later the
forums), but a player arriving from Spacemarches should not land on a page that
looks like a different product. So the auth pages inherit the palette of the
*source* they came from.

The registry below is the single source of truth: each surface maps to a set of
``--ei-*`` CSS custom properties. Spacemarches deliberately points its tokens at
the live ``--sm-*`` MeshNet Material palette (``spacemarches-theme.css`` plus the
cached preset in ``localStorage``), so the shared login page picks up whatever
palette the visitor already had inside the app. Deadletter Mail has no Material
palette yet, so it carries literal values matching ``static/css/base.css`` — when
that app is wired to the MeshNet palette implementation, only this file changes.

Resolution order for the surface: ``?src=`` / ``?surface=`` -> session memory ->
referer -> ``next`` target -> default.

A surface also declares the head of the page it wears (``html_attrs``, ``stylesheet``,
``palette_script``, ``prepaint_template``), which is how the shared auth pages load the
same palette implementation the product's own layout does -- one registry, so a surface
cannot wear two different versions of its own theme depending on which door a visitor
came through.
"""
from __future__ import annotations

from typing import Any

SESSION_KEY = "ei_auth_surface"
QUERY_KEYS = ("src", "surface")
DEFAULT_SURFACE = "deadletter"


def _sm(token: str, fallback: str) -> str:
    """Reference a live Spacemarches Material token, with a pre-paint fallback."""
    return f"var({token}, {fallback})"


# --- Surface registry -------------------------------------------------------

SURFACES: dict[str, dict[str, Any]] = {
    "deadletter": {
        "key": "deadletter",
        "label": "Deadletter Mail",
        "tagline": "The pirate post — write, carry, and find letters.",
        "home_url_name": "home",
        "home_label": "Back to Deadletter Mail",
        "html_class": "",
        "html_attrs": "data-deadletter-theme",
        "stylesheet": "css/deadletter-theme.css",
        # Deadletter Mail was wired to the shared MeshNet palette engine on 2026-12-05: the
        # auth pages were the last surface still claiming a palette they did not load (see
        # `_auth_shell.html`). The prepaint and the engine are what `base.html` runs, so an
        # auth page and a letters page now apply the same cached prefs the same way.
        "palette_script": "spacemarches/spacemarches-palette.js",
        "prepaint_template": "_deadletter_palette_prepaint.html",
        "tokens": {
            "--ei-bg": "#f5f5f7",
            "--ei-surface": "#ffffff",
            "--ei-surface-alt": "#fafafb",
            "--ei-text": "#1a1a1a",
            "--ei-muted": "#666a75",
            "--ei-border": "#e0e0e6",
            "--ei-primary": "#4a6fa5",
            "--ei-on-primary": "#ffffff",
            "--ei-accent": "#7a5c3e",
            "--ei-error": "#b3261e",
            "--ei-on-error": "#ffffff",
            "--ei-radius": "10px",
            "--ei-font": 'system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
        },
    },
    "spacemarches": {
        "key": "spacemarches",
        "label": "Spacemarches",
        "tagline": "Eclipse Phase dossiers, character tools, and archives.",
        "home_url_name": "spacemarches:portal",
        "home_label": "Back to Spacemarches",
        "html_class": "ep",
        # Spacemarches wears the same engine, but its head theme template already applies
        # the cached MeshNet preset pre-paint and its stylesheet carries the --sm-* layer,
        # so it declares no extra attribute or script. Stated rather than omitted: an
        # absent key and an empty one are not the same thing to the next reader.
        "html_attrs": "",
        "stylesheet": "spacemarches/spacemarches-theme.css",
        "palette_script": "",
        "prepaint_template": "spacemarches/_spacemarches_head_theme.html",
        "tokens": {
            "--ei-bg": _sm("--sm-background", "#111318"),
            "--ei-surface": _sm("--sm-surface-container", "#191c20"),
            "--ei-surface-alt": _sm("--sm-surface-container-high", "#23262c"),
            "--ei-text": _sm("--sm-on-surface", "#e2e2e9"),
            "--ei-muted": _sm("--sm-on-surface-variant", "#c5c6cf"),
            "--ei-border": _sm("--sm-outline-variant", "#43474e"),
            "--ei-primary": _sm("--sm-primary", "#b1c6fa"),
            "--ei-on-primary": _sm("--sm-on-primary", "#122854"),
            "--ei-accent": _sm("--sm-tertiary", "#debcdd"),
            "--ei-error": _sm("--sm-error", "#ffb4ab"),
            "--ei-on-error": _sm("--sm-on-error", "#690005"),
            "--ei-radius": "12px",
            "--ei-font": '"Saira", system-ui, -apple-system, "Segoe UI", sans-serif',
        },
    },
}

# Path prefixes that imply "the visitor is inside this product".
PATH_SURFACES: tuple[tuple[str, str], ...] = (
    ("/spacemarches/", "spacemarches"),
    ("/letters/", "deadletter"),
    ("/write/", "deadletter"),
    ("/people/", "deadletter"),
    ("/desk/", "deadletter"),
    ("/scan/", "deadletter"),
    ("/topics/", "deadletter"),
)

# Auth pages themselves must never set the memory (they are the shared door).
AUTH_PATH_PREFIXES = ("/accounts/", "/admin/")


def get_surface(key: str | None) -> dict[str, Any]:
    """Return a surface definition, falling back to the default for unknown keys."""
    return SURFACES.get((key or "").strip().lower(), SURFACES[DEFAULT_SURFACE])


def surface_for_path(path: str) -> str | None:
    for prefix, key in PATH_SURFACES:
        if path.startswith(prefix):
            return key
    return None


def _surface_from_url(value: str) -> str | None:
    """Match a URL (referer or ?next=) against the path registry."""
    if not value:
        return None
    candidate = value
    if "://" in candidate:
        from urllib.parse import urlsplit

        candidate = urlsplit(candidate).path or "/"
    return surface_for_path(candidate)


def resolve_surface(request) -> str:
    """Which product's palette should this auth page wear?"""
    if request is None:
        return DEFAULT_SURFACE

    get = getattr(request, "GET", None)
    if get is not None:
        for key in QUERY_KEYS:
            value = (get.get(key) or "").strip().lower()
            if value in SURFACES:
                return value

    session = getattr(request, "session", None)
    if session is not None:
        remembered = (session.get(SESSION_KEY) or "").strip().lower()
        if remembered in SURFACES:
            return remembered

    meta = getattr(request, "META", None) or {}
    from_referer = _surface_from_url(meta.get("HTTP_REFERER", ""))
    if from_referer:
        return from_referer

    if get is not None:
        from_next = _surface_from_url(get.get("next") or "")
        if from_next:
            return from_next

    return DEFAULT_SURFACE


def remember_surface(request, key: str) -> None:
    """Persist the visitor's product context so a later auth page keeps its palette."""
    if request is None or key not in SURFACES:
        return
    session = getattr(request, "session", None)
    if session is None:
        return
    if session.get(SESSION_KEY) != key:
        session[SESSION_KEY] = key
        session.modified = True


class SurfaceMemoryMiddleware:
    """Remember which product a visitor is browsing so the shared login matches it."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            path = request.path or ""
            if not path.startswith(AUTH_PATH_PREFIXES):
                key = surface_for_path(path)
                if key:
                    remember_surface(request, key)
        except Exception:  # never let theming break a request
            pass
        return self.get_response(request)


def auth_theme(request) -> dict[str, Any]:
    """Context processor: expose the resolved surface + registry entry to templates."""
    key = resolve_surface(request)
    surface = get_surface(key)
    return {
        "auth_surface": surface["key"],
        "auth_surface_key": surface["key"],
        "auth_theme": surface,
        "auth_surfaces": SURFACES,
    }
