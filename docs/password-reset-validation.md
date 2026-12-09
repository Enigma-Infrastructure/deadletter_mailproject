# Email password reset pass

## Recorded checkpoints
Author-executed on this working tree: `manage.py check` clean; `manage.py makemigrations --check --dry-run` → "No changes detected"; targeted `manage.py test accounts.test_password_reset accounts.test_account_layout accounts.test_email_contact` → 21 tests OK; full `manage.py test` → 579 tests OK (skipped=1). No migration is added by this pass; no schema changed.

Earlier in the same session the login 500 was traced to `ACCOUNT_SIGNUP_FIELDS` dropping the allauth login form's password field, and to a relay outage escaping into the view. Both are fixed and covered by `deadletter_mailproject/test_mail_delivery.py` (see commit 020e826). This pass assumes that fix.

## Scope
Password reset by email is live for any account with an address on file, through the themed django-allauth flow. Owner decision: accounts originally created through Discord may set a password this way too — control of the mailbox is the proof, and a second sign-in path for a Discord-linked player is wanted.

Django's `password_reset*` names fold into the same flow instead of the previous 503 guard: `accounts/urls.py` redirects them to the allauth equivalents. `accounts.contact.recovery_unavailable` and `templates/registration/recovery_unavailable.html` are removed.

`ACCOUNT_EMAIL_VERIFICATION` stays `optional`. Most accounts arrive through Discord or through the retired letters registration view (`accounts.views.register`, which writes no allauth `EmailAddress` row; it has created no accounts since 2026-12-10, when it became a redirect to `/accounts/signup/` — `docs/auth-surface.md`), and allauth's `mandatory` mode gates sign-in on a verified `EmailAddress` row, so switching it on (as the old comment suggested) would lock out every existing account until those rows exist and are verified. The comment in `settings.py` now says this instead of inviting the flip.

## Templates and routes
New or updated: `templates/account/password_reset.html`, `password_reset_done.html`, `password_reset_from_key.html`, `password_reset_from_key_done.html`, `password_reset_help_text.html` (the login form's "Forgot your password?" text), `email/password_reset_key_subject.txt`, `email/password_reset_key_message.txt`, and `429.html`. All extend `account/_auth_shell.html`, so they keep the one-`card`-inside-`<main>` layout contract (`accounts/test_account_layout.py`).

The reset key never travels in a Referer: allauth stores it in the session and redirects to a `...-set-password/` URL.

## Abuse limits
`ACCOUNT_RATE_LIMITS`: `reset_password` 10/h/ip + 3/h/key, `reset_password_from_key` 20/m/ip, `signup` 10/h/ip, `login` 30/m/ip, `login_failed` 10/m/ip + 5/300s/key. `ACCOUNT_EMAIL_UNKNOWN_ACCOUNTS = False`, so probing an address cannot make the site mail a third party; the response was already neutral (allauth's `PREVENT_ENUMERATION`). `/accounts/contact/` POSTs are additionally bounded by `letters.ratelimit` (10/min per account).

These limits are enforced through Django's cache, so a multi-process deployment must share one — production sets `DJANGO_REDIS_URL` (see `PRODUCTION_DEPLOYMENT.md`).

## Validate
```
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test accounts.test_password_reset accounts.test_account_layout accounts.test_email_contact deadletter_mailproject.test_mail_delivery
python manage.py test
```
Browser: request a reset for a real address, follow the link, set a password, sign in with it; confirm the login page's "Forgot your password?" link reaches the request form; confirm an old `/accounts/password_reset/` bookmark redirects into the flow; confirm four rapid requests for one address show the 429 page. With the console email backend the reset message prints to the server log; with the production relay configured it is actually delivered.

## Open, not part of this pass
`api_meshnet_packs` defaults to `include_storyteller=True` when no `?storyteller` parameter is sent, and `visible_design_packs_qs` applies no Storyteller filter for anonymous users. That means Storyteller-only pack payloads are served to anonymous callers unless they explicitly pass `?storyteller=0`. Reproduced, reported to the owner, and deliberately left unchanged here: it changes returned data rather than transport, and the MeshNet bundle may rely on the current default. Tracked with the anti-scraping pass.

## Next
Anti-scraping pass (robots.txt, `X-Robots-Tag`, throttling and caching the ~1MB MeshNet pack payload), account-safety notification mail, and the remaining anonymous-POST limits. Reputation redesign remains deferred under `docs/reputation-backlog.md`.
