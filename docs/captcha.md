# CAPTCHA and HTTP 429 handling (FE-05)

This document describes the API expected by the frontend. The backend team
provides the CAPTCHA service separately. Deploy the client only after the
endpoints below are available. For cross-origin requests, allow the
`X-Captcha-Token` request header and expose the `Retry-After` response header.

## Protocol

1. POST `/api/auth/captcha/` with JSON `{"action":"register","audio":false}`.
   The response contains an opaque `challenge`, a `kind` (light, bike or audio)
   and a data URL in `media`.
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

The client treats proofs as single-use. It requests a fresh challenge for
`captcha_invalid`, `captcha_expired`, or `captcha_required` in `error.code`.
OTP verification itself does not require another proof.

## Rate limits

On HTTP 429 the UI displays a Persian message and translates `Retry-After`
(delta seconds or an HTTP date) into a delay. A missing or malformed value
produces a generic retry message. The client does not automatically retry
throttled submissions. The optional AI consistency check is in the task review
step and never blocks saving or publishing.
