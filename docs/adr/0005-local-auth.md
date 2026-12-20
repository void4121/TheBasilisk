# 0005 - Local accounts and cookie sessions

Date: 2026-12-20 · Status: accepted

## Context
Until now the API was protected only by binding to 127.0.0.1. Any local process or a malicious web page
(via the browser) could call it, and it could not be exposed to a LAN. Single user, no external IdP.

## Decision
- `users` (username, scrypt hash) and `sessions` (SHA-256 of the token, expiry) tables (migration 0002).
- Passwords: stdlib `hashlib.scrypt` (N=2^14, r=8, p=1, 16-byte salt), min 10 chars. No new dependencies.
- Sessions: random 32-byte token in cookie `osint_session` (HttpOnly, SameSite=Strict, Secure if
  `OSINT_COOKIE_SECURE=1`), valid `OSINT_SESSION_DAYS` (14). Changing a password ends all that user's sessions.
- A middleware protects every `/api/` route except health, auth status, setup and login. The SPA is public
  and shows setup/login. SSE streams are covered (EventSource sends the cookie).
- First run: `POST /auth/setup` creates the first account; refused once any account exists.
- CSRF: SameSite=Strict, plus unsafe methods with an `Origin` header that is not this host get 403.
- Brute force: 10 failed logins per username+client per 15 minutes -> 429 (in memory).
- Lost password: `make reset-password u=<name>` (shell access = authorisation).
- `OSINT_AUTH_DISABLED=1` turns auth off; used by tests. Never set it on an exposed instance.

## Consequences
- Still bind to 127.0.0.1 by default. To use from another machine, put it behind HTTPS (e.g. a reverse proxy)
  and set `OSINT_COOKIE_SECURE=1`. There are no roles: every account can do everything.
