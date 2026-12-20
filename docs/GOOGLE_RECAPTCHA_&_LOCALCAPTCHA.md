# Google reCAPTCHA v2 Integration

## Provider choice

VAKA uses **Google reCAPTCHA v2 Checkbox** as its primary CAPTCHA provider.
The checkbox is visual and Google may display an image-selection challenge
when its risk analysis requires one. Google does not guarantee that an image
puzzle appears on every attempt.

The self-hosted 4x4 image challenge remains available as a fallback if the
Google script or Siteverify service is unavailable. It is not shown alongside
Google during normal operation. Audio CAPTCHA is not supported.

The local challenge uses only the six VAKA illustrations bundled under
`accounts/captcha_assets/`. They represent five categories: two different
bicycle illustrations, plus one image each for traffic lights, packages,
laptops, and delivery vans. Every tile in the 4x4 grid, including decoys, is
rendered from these local image files; no generated vector/icon categories or
third-party image URLs are used.

| API `kind` | Frontend prompt | Bundled images |
| --- | --- | ---: |
| `bike` | دوچرخه | 2 |
| `light` | چراغ راهنمایی | 1 |
| `package` | بسته | 1 |
| `laptop` | لپ‌تاپ | 1 |
| `van` | ون | 1 |

The frontend should map the returned `kind` to the corresponding prompt and
must not hard-code the previous two-category allowlist.

## Backend environment

Set these variables in the backend environment (never commit the real `.env`):

```dotenv
CAPTCHA_ENABLED=true
CAPTCHA_PROVIDER=google_recaptcha_v2
CAPTCHA_FALLBACK_ENABLED=true
CAPTCHA_PROOF_TTL_SECONDS=300

GOOGLE_RECAPTCHA_SITE_KEY=your_public_site_key
GOOGLE_RECAPTCHA_SECRET_KEY=your_private_secret_key
GOOGLE_RECAPTCHA_ALLOWED_HOSTNAMES=localhost,127.0.0.1,app.example.com
GOOGLE_RECAPTCHA_TIMEOUT_SECONDS=4
GOOGLE_RECAPTCHA_VERIFY_URL=https://www.google.com/recaptcha/api/siteverify
```

Create a reCAPTCHA v2 **"I'm not a robot" Checkbox** registration in the
Google reCAPTCHA administration console. Register every hostname on which
the frontend widget will be rendered. The hostname returned by Google
Siteverify must match `GOOGLE_RECAPTCHA_ALLOWED_HOSTNAMES`.

- `GOOGLE_RECAPTCHA_SITE_KEY` is public and is returned to the frontend.
- The `challenge` value is a short-lived server-side session that binds the
  Google response to the action requested by the client.
- `GOOGLE_RECAPTCHA_SECRET_KEY` is private and is used only by the backend.
- Never put the secret key in frontend environment variables or source code.
- Use Google's documented test keys only in isolated development/test
  environments. Replace them before production deployment.

If Google keys are absent and fallback is enabled, the challenge-config API
returns the local image fallback. If both Google and fallback are unavailable,
the API fails closed with HTTP 503.

## Frontend protocol

### 1. Request provider configuration

```http
POST /api/auth/captcha/
Content-Type: application/json
```

```json
{
  "action": "register"
}
```

Google response:

```json
{
  "provider": "google_recaptcha_v2",
  "action": "register",
  "challenge": "GOOGLE_CAPTCHA_SESSION_ID",
  "site_key": "PUBLIC_SITE_KEY",
  "fallback_available": true
}
```

Render the Google reCAPTCHA v2 Checkbox using the returned `site_key`.
Use the token returned by the Google widget callback / `grecaptcha.getResponse`.

### 2. Verify the Google token through VAKA

```http
POST /api/auth/captcha/verify/
Content-Type: application/json
```

```json
{
  "provider": "google_recaptcha_v2",
  "action": "register",
  "challenge": "GOOGLE_CAPTCHA_SESSION_ID",
  "token": "GOOGLE_G_RECAPTCHA_RESPONSE"
}
```

The backend sends the token and its private secret to Google's Siteverify
endpoint. It checks the provider response and the allowed hostname. The raw
Google token is never stored or logged.

On success, VAKA returns its own short-lived, action-bound, single-use proof:

```json
{
  "token": "VAKA_SINGLE_USE_PROOF",
  "expires_in": 300,
  "provider": "google_recaptcha_v2"
}
```

Send this VAKA proof in `X-Captcha-Token` to the matching protected POST
endpoint. Do not send the Google token directly to registration, login, OTP,
or bid endpoints.

### 3. Fallback when Google is unavailable

If the Google script cannot load, or the verify endpoint returns HTTP 503
with `error.code = captcha_provider_unavailable`, request the local fallback:

```http
POST /api/auth/captcha/
Content-Type: application/json
```

```json
{
  "action": "register",
  "provider": "vaka_image"
}
```

The response contains `provider`, `challenge`, `kind`, and `media`. `kind` is
one of the five categories listed above. `media` is an optimized JPEG data URI
(the SVG data URI is used only if raster rendering fails). The user selects
all matching cells in the 4x4 image. Verify it using:

```json
{
  "provider": "vaka_image",
  "action": "register",
  "challenge": "CHALLENGE_UUID",
  "answer": "1,4,7,12"
}
```

The response uses the same VAKA proof format. The proof is still action-bound,
expires, and can be consumed only once.

A rejected Google token returns `captcha_invalid`; the frontend should reset
the Google widget and request a new Google token. Use the local fallback for
provider/network unavailability, not as a way to bypass an invalid answer.

## Protected actions

| Action | Protected endpoint |
| --- | --- |
| `register` | `POST /api/auth/register/` |
| `password` | `POST /api/auth/login/password/` |
| `otp` | `POST /api/auth/login/otp/send/` |
| `resend` | `POST /api/auth/otp/resend/` |
| `bid` | `POST /api/offers/bids/` |

The generic OTP resend endpoint also accepts the `PASSWORD_RESET` purpose and
is protected by the `resend` CAPTCHA action. This backend archive does not
contain a separate password-reset request/confirm endpoint. When that flow is
introduced as a dedicated endpoint, it must receive its own CAPTCHA action
and server-side proof enforcement.

## Error handling

| HTTP | `error.code` | Frontend behavior |
| --- | --- | --- |
| 400 | `captcha_required` | Request CAPTCHA configuration and solve it |
| 400 | `captcha_invalid` | Reset Google widget or retry the local challenge |
| 400 | `captcha_expired` | Request a fresh challenge/token |
| 429 | `throttled` | Respect `Retry-After`; do not auto-retry |
| 503 | `captcha_provider_unavailable` | Request `provider=vaka_image` if fallback is enabled |

The frontend should keep both Google and VAKA proof tokens in memory only,
never in local storage, and must not log them.

## Security and operations

- Google verification is server-side; the secret key is never sent to clients.
- Verification uses a bounded HTTP timeout.
- The backend checks the returned hostname against an allowlist.
- VAKA issues its own action-bound proof and stores only a keyed digest.
- VAKA proofs expire and are atomically consumed once.
- Google tokens, secret keys, and VAKA proofs must not appear in logs or Sentry.
- The local fallback remains image-only; audio CAPTCHA is intentionally absent.
- The local challenge randomly selects among the five image categories. All 16
  tiles (targets and decoys) use only the six bundled VAKA images; the two
  bicycle images are randomized variants of the same `bike` category.
- The six bundled images are served as part of the generated challenge data;
  the browser does not fetch them from a third-party image host. The raster
  grid is encoded as optimized JPEG to keep response payloads compact; SVG is
  retained as the dependency-light renderer fallback.


# CAPTCHA, rate limiting and Sentry

## CAPTCHA protocol (FE-05)

VAKA uses a self-hosted, image-only 4x4 CAPTCHA. No external CAPTCHA provider
or audio challenge is required for this implementation. The local image
challenge remains available without a third-party provider outage.

### 1. Generate a challenge

`POST /api/auth/captcha/`

```json
{
  "action": "register",
  "audio": false
}
```

Allowed actions:

| Action | Protected POST |
|---|---|
| `register` | `/api/auth/register/` |
| `password` | `/api/auth/login/password/` |
| `otp` | `/api/auth/login/otp/send/` |
| `resend` | `/api/auth/otp/resend/` |
| `bid` | `/api/offers/bids/` |

`audio` is optional and defaults to `false`. Sending `true` is rejected.
The response contains an opaque `challenge` UUID, a `kind` (`light` or `bike`)
and an image data URL in `media` (PNG normally, self-contained SVG if raster rendering fails).

The frontend should render the image with a keyboard-accessible 4x4 selection
control. `kind=light` means select every traffic-light cell; `kind=bike` means
select every bicycle cell. Cell indexes are row-major from 0 to 15, starting
at the top-left cell.

### 2. Verify the answer

`POST /api/auth/captcha/verify/`

```json
{
  "challenge": "challenge-uuid",
  "answer": "1,4,7,12"
}
```

Indexes must be unique, sorted and comma-separated ASCII digits. A successful
response returns an opaque proof token and `expires_in`.

### 3. Use the proof

Send the proof in the `X-Captcha-Token` header for the matching protected POST.
Proofs are bound to their action, expire after five minutes by default, and
are single-use. A proof is consumed when its protected POST reaches the server,
even if later form/business validation fails; request a fresh challenge before
every retry. The server stores only keyed digests of answers and proofs. Do not
log proofs or store them in persistent browser storage.

OTP verification and JWT refresh/verification do not require a second proof.
The current backend does not expose a forgot-password endpoint; when that
workflow is added, it must receive its own CAPTCHA action and protected route.

Error codes that require a fresh challenge:

- `captcha_required`
- `captcha_invalid`
- `captcha_expired`

CAPTCHA generation and verification are rate-limited independently.

## Rate limits

The configured write/auth/CAPTCHA scopes use DRF `ScopedRateThrottle`; the
existing AI endpoints use dedicated DRF per-user throttle classes. All return
the standard VAKA error envelope. DRF also returns `Retry-After`; CORS exposes this header.

| Scope | Protected operations | Default limit |
|---|---|---:|
| `register` | Registration | 10/hour |
| `login_password` | Password login | 10/hour |
| `otp_send` | OTP send and resend | 12/hour |
| `otp_verify` | OTP verification | 30/hour |
| `captcha_generate` | CAPTCHA challenge generation | 30/hour |
| `captcha_verify` | CAPTCHA answer verification | 20/hour |
| `task_create` | Create task | 30/hour |
| `task_publish` | Publish task | 20/hour |
| `bid_submit` | Submit bid | 20/hour |
| `bid_manage` | Update/withdraw/reject bid | 30/hour |
| `dispute_create` | Open dispute | 5/hour |
| `file_upload` | Avatar, verification, expense receipt and dispute evidence uploads | 20/hour |
| `wallet_write` | Wallet deposit, expense decisions, bid assignment, dispute settlement and delivery settlement | 10/hour |

The existing AI endpoints retain their dedicated DRF per-user throttles:
task consistency preview, price suggestion and task recommendations are each
limited to 20 requests/hour.

## Sentry

Set these environment variables in the deployment secret store:

```dotenv
SENTRY_DSN=https://<project-key>@<sentry-host>/<project-id>
SENTRY_ENVIRONMENT=production
SENTRY_TRACES_SAMPLE_RATE=0.0
```

Sentry is disabled when `SENTRY_DSN` is empty. The backend initializes the
Django integration when a DSN is configured. `send_default_pii` is disabled,
local variables are not attached, request bodies/query strings/cookies are
removed, and sensitive headers and values are scrubbed before events are sent.

VAKA's custom DRF error handler catches unexpected API exceptions and therefore
explicitly forwards those exceptions to Sentry. Expected 4xx responses are not
reported as unhandled errors.

After deploying with a valid DSN, send a controlled smoke event from the backend:

```powershell
python manage.py shell -c "import sentry_sdk; sentry_sdk.capture_message('VAKA Sentry integration smoke test', level='info'); sentry_sdk.flush(timeout=5)"
```

Then confirm the event appears in the configured Sentry project and capture
the requested evidence screenshot. Do not trigger a real exception on a live
user-facing endpoint merely to test Sentry.
