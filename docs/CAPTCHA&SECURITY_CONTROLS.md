# CAPTCHA and HTTP 429 handling (FE-05)

This document describes the API expected by the frontend. The backend team
provides the CAPTCHA service separately. Deploy the client only after the
endpoints below are available. For cross-origin requests, allow the
`X-Captcha-Token` request header and expose the `Retry-After` response header.

## Protocol

1. POST `/api/auth/captcha/` with JSON `{"action":"register"}`.
   The response contains an opaque `challenge`, a `kind` (light or bike)
   and a data URL in `media`.
2. POST `/api/auth/captcha/verify/` with `challenge` and `answer`. Submit
   sorted, comma-separated cell indexes (0–15, row-major from the top
   left).
3. Send the returned `token` in the `X-Captcha-Token` header for the matching
   POST operation within `expires_in` seconds. Keep tokens out of logs and
   persistent browser storage.

| Action | Protected POST |
| --- | --- |
| register | /api/auth/register/ |
| password | /api/auth/login/password/ |
| otp | /api/auth/login/otp/send/ |
| resend | /api/auth/otp/resend/ |
| bid | /api/offers/bids/ |

The client treats proofs as single-use. It requests a fresh challenge for
`captcha_invalid`, `captcha_expired`, or `captcha_required` in `error.code`.
OTP verification itself does not require another proof.

## Rate limits

On HTTP 429 the UI displays a Persian message and translates `Retry-After`
(delta seconds or an HTTP date) into a delay. A missing or malformed value
produces a generic retry message. The client does not automatically retry
throttled submissions. The optional AI consistency check is in the task review
step and never blocks saving or publishing.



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
