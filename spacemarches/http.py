"""Response helpers for the machine-facing JSON endpoints.

``json_response_with_etag`` lets a caller revalidate instead of re-downloading. The MeshNet
pack payload is about a megabyte and the client asks for it on every page load, so without
a validator each navigation re-transfers the whole thing. A caller that sends
``If-None-Match`` and is already up to date gets ``304 Not Modified`` with no body.

Cache-Control stays ``private`` even for anonymous callers: the browser may keep its copy,
but no intermediary should, so a pack that is later made private cannot linger in a shared
cache. Authorization is unchanged — this only decides whether the body is re-sent.
"""
from __future__ import annotations

import hashlib

from django.http import HttpResponse, JsonResponse

DEFAULT_MAX_AGE = 300


def _etag_for(value: bytes) -> str:
    return f'"{hashlib.sha1(value).hexdigest()}"'


def json_response_with_etag(request, data, *, max_age: int = DEFAULT_MAX_AGE) -> HttpResponse:
    response = JsonResponse(data)
    etag = _etag_for(response.content)
    cache_control = f"private, max-age={max_age}"

    if request.headers.get("If-None-Match") == etag:
        not_modified = HttpResponse(status=304)
        not_modified.headers["ETag"] = etag
        not_modified.headers["Cache-Control"] = cache_control
        return not_modified

    response.headers["ETag"] = etag
    response.headers["Cache-Control"] = cache_control
    return response
