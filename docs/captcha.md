# CAPTCHA and HTTP 429 handling (FE-05)

Apply `python manage.py migrate` before serving traffic. Deploy the web client and
API together. Older clients that omit the proof will receive HTTP 400. Reverse
proxies must forward `X-Captcha-Token` and preserve `Retry-After` on HTTP 429.

## Protocol

1. POST `/api/auth/captcha/` with JSON `{"action":"register","audio":false}`.
   The response contains an opaque `challenge`, a `kind` (light, bike or audio)
   and a data URL in `media`. Challenges expire after 120 seconds.
2. POST `/api/auth/captcha/verify/` with `challenge` and `answer`. For images,
   submit sorted, comma-separated cell indexes (0–15, row-major from the top
   left). For audio, submit the four group counts as ASCII digits.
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

Each accepted verification attempt consumes the challenge. A protected request
consumes the proof before business validation. On `error.code = captcha_invalid`,
request a fresh challenge. OTP verification itself does not send an SMS and
does not require another proof.

The two CAPTCHA endpoints share a DRF anonymous throttle of 15 requests per
minute. DRF throttles use the deployment's default cache. With multiple workers
use a shared cache and configure client IP forwarding appropriately. Ticket
consumption uses the database independently of that cache. Expired tickets
are removed when a new challenge is requested.

The initial two images and synthesized chimes offer limited automation resistance.
Keep endpoint rate limits in place and monitor abuse. The widget and server
protocol can be retained when expanding the challenge library.

## Rate limits

On HTTP 429 the UI displays a Persian message and translates `Retry-After`
(delta seconds or an HTTP date) into a delay. A missing or malformed value
produces a generic retry message. The client does not automatically retry
throttled submissions. The optional AI consistency check is in the task review
step and never blocks saving or publishing.
