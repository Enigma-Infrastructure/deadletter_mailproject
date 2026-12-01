# Traffic and account-safety hardening pass

## Recorded checkpoints
Author-executed on this working tree: `manage.py check` clean; targeted `manage.py test spacemarches.test_api_caching accounts.test_hardening accounts.test_password_reset` → 34 tests OK; full `manage.py test` → 595 tests OK (skipped=1), with one throttle log line, from the test that expects it. No migration; no schema change.

## Scope
Four things, all requested by the owner:

1. **Abuse limits on the auth endpoints** (shipped with the password-reset pass, repeated here for the record): `ACCOUNT_RATE_LIMITS` tightens `reset_password` to 10/h/ip + 3/h/key and `signup` to 10/h/ip, `login_failed` is explicit at 10/m/ip + 5/300s/key, and `ACCOUNT_EMAIL_UNKNOWN_ACCOUNTS = False` so probing an address cannot make the site mail a third party.
2. **Anti-scraping for the heavy endpoints.** `robots.txt` (served by `deadletter_mailproject.middleware.robots_txt`, template `templates/robots.txt`) disallows the session-bound and machine-facing paths and allows the public ones. `NoIndexMiddleware` adds `X-Robots-Tag: noindex, nofollow, noarchive` to those same paths, because robots.txt is a request rather than enforcement. `GZipMiddleware` compresses responses. `ApiThrottleMiddleware` meters `/spacemarches/api/` per caller with a burst (120/min) and a sustained (1200/h) window, staff and Storytellers exempt. `spacemarches/http.py:json_response_with_etag` gives the ~1MB pack payload and the Ep2 list an `ETag` plus `Cache-Control: private, max-age=300`, so the repeat fetch the MeshNet client used to make on every page load now answers `304` with no body. Cache-Control stays `private` even for anonymous callers: the browser may keep its copy, no intermediary may, so a pack that later turns private cannot linger in a shared cache.
3. **Account-safety notifications.** `ACCOUNT_EMAIL_NOTIFICATIONS = True` sends mail on password change, password set, password reset, address change and address removal, with IP, browser and timestamp in the body (`templates/account/email/*_message.txt` plus `_notification_footer.txt`). Recipients fall back to `User.email`, so participant accounts are covered without an allauth `EmailAddress` row.
4. **Signup and contact abuse limits.** `/accounts/contact/` POSTs are bounded at 10/min, `/accounts/preferences/` POSTs at 20/min, both through `letters.ratelimit`. allauth's own signup page is bounded by its `signup` rate limit; the participant register view already had 10/min. `rate_limit_response(request=...)` now renders the themed `429.html`, so allauth limits and project limits look the same.

## Operational note
Every limit above is enforced through Django's cache. A multi-process deployment must share one cache or the limits only apply per worker: set `DJANGO_REDIS_URL` (see `PRODUCTION_DEPLOYMENT.md`). The throttle windows are also env-tunable (`DJANGO_API_THROTTLE_MAX_REQUESTS`, `DJANGO_API_THROTTLE_WINDOW_SECONDS`).

## Open item, NOT fixed here
`api_meshnet_packs` defaults to `include_storyteller=True` when the caller sends no `?storyteller` parameter, and `visible_design_packs_qs` applies no Storyteller filter for anonymous users — so Storyteller-only pack payloads are served to anonymous callers unless they explicitly pass `?storyteller=0`. `api_ep2_entries` passes `include_storyteller=True` for single-entry reads as well. `spacemarches/test_ep2_data.py::test_api_meshnet_packs_gates_storyteller_and_private_packs` currently pins the `?storyteller=1` behaviour, so this is either an intended "ST-authored but publishable" tag or a leak; changing it alters returned data and may affect the MeshNet bundle, so it was reported to the owner and left alone. Private (non-public) packs are correctly excluded from anonymous responses.

## Validate
```
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test spacemarches.test_api_caching accounts.test_hardening accounts.test_password_reset
python manage.py test
```
Browser: confirm `/robots.txt` lists the disallow entries; confirm the MeshNet page still loads packs and that a reload shows a `304` for `api/meshnet/packs/` in devtools; confirm a password change arrives as a notification email (console backend prints it); confirm a fourth rapid reset request for one address shows the 429 page.

## Next
Decide the Storyteller-inclusion default for the pack payload; then the remaining backlog (reputation redesign under `docs/reputation-backlog.md`).
