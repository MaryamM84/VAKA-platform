"""Google reCAPTCHA v2 server-side verification.

The browser receives only the public site key. The secret key is used here,
never returned to the client or written to logs.
"""

import requests
from datetime import timedelta
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .captcha import (
    CaptchaExpired,
    CaptchaInvalid,
    issue_external_captcha_proof,
)
from .models import GoogleCaptchaSession


class CaptchaProviderUnavailable(Exception):
    """The Google verification service or its configuration is unavailable."""


GOOGLE_SITEVERIFY_URL = "https://www.google.com/recaptcha/api/siteverify"


def google_recaptcha_is_configured():
    """Return whether Google can be used safely in the current environment."""
    has_keys = bool(
        getattr(settings, "GOOGLE_RECAPTCHA_SITE_KEY", "").strip()
        and getattr(settings, "GOOGLE_RECAPTCHA_SECRET_KEY", "").strip()
    )
    if not has_keys:
        return False

    allowed_hostnames = getattr(
        settings, "GOOGLE_RECAPTCHA_ALLOWED_HOSTNAMES", ()
    )
    # A production deployment must not advertise Google as available when it
    # cannot validate the hostname returned by Siteverify.
    return bool(allowed_hostnames) or bool(settings.DEBUG)


def verify_google_recaptcha(token):
    """Verify a reCAPTCHA v2 response token with Google's Siteverify API."""
    if not isinstance(token, str) or not token.strip() or len(token) > 4096:
        raise CaptchaInvalid("Google CAPTCHA token is invalid.")

    secret = getattr(settings, "GOOGLE_RECAPTCHA_SECRET_KEY", "").strip()
    if not secret:
        raise CaptchaProviderUnavailable("Google CAPTCHA is not configured.")

    verify_url = getattr(
        settings,
        "GOOGLE_RECAPTCHA_VERIFY_URL",
        GOOGLE_SITEVERIFY_URL,
    )
    timeout = getattr(settings, "GOOGLE_RECAPTCHA_TIMEOUT_SECONDS", 4.0)

    try:
        response = requests.post(
            verify_url,
            data={
                "secret": secret,
                "response": token.strip(),
            },
            timeout=timeout,
        )
        response.raise_for_status()
        result = response.json()
    except (requests.RequestException, ValueError):
        # Do not log the request body: it contains the secret and user token.
        raise CaptchaProviderUnavailable(
            "Google CAPTCHA verification is temporarily unavailable."
        ) from None

    if not isinstance(result, dict):
        raise CaptchaProviderUnavailable(
            "Google CAPTCHA returned an invalid response."
        )

    if result.get("success") is not True:
        error_codes = set(result.get("error-codes") or [])
        if error_codes.intersection(
            {"missing-input-secret", "invalid-input-secret", "bad-request"}
        ):
            raise CaptchaProviderUnavailable(
                "Google CAPTCHA verification is misconfigured."
            )
        raise CaptchaInvalid("Google CAPTCHA verification failed.")

    allowed_hostnames = {
        hostname.strip().lower()
        for hostname in getattr(
            settings, "GOOGLE_RECAPTCHA_ALLOWED_HOSTNAMES", ()
        )
        if hostname and hostname.strip()
    }
    hostname = str(result.get("hostname") or "").strip().lower()

    # Production deployments must explicitly allow the frontend hostnames
    # registered with Google. In DEBUG, an empty list is useful for local tests.
    if not allowed_hostnames and not settings.DEBUG:
        raise CaptchaProviderUnavailable(
            "Google CAPTCHA allowed hostnames are not configured."
        )

    if allowed_hostnames and hostname not in allowed_hostnames:
        raise CaptchaInvalid("Google CAPTCHA hostname is not allowed.")

    if not hostname:
        raise CaptchaInvalid("Google CAPTCHA response did not include a hostname.")

    return {"hostname": hostname}


def create_google_captcha_session(action):
    """Create an expiring action-bound session before rendering the Google widget."""
    now = timezone.now()
    GoogleCaptchaSession.objects.filter(
        expires_at__lt=now - timedelta(days=1)
    ).delete()
    return GoogleCaptchaSession.objects.create(
        action=action,
        expires_at=now + timedelta(
            seconds=getattr(settings, "CAPTCHA_CHALLENGE_TTL_SECONDS", 180)
        ),
    )


def verify_google_captcha_session(session_id, action, token):
    """Verify Google token, consume the action-bound session and issue VAKA proof."""
    try:
        session_uuid = UUID(str(session_id))
    except (TypeError, ValueError, AttributeError):
        raise CaptchaInvalid("Google CAPTCHA session is invalid.") from None

    now = timezone.now()
    session = GoogleCaptchaSession.objects.filter(pk=session_uuid).first()
    if session is None:
        raise CaptchaInvalid("Google CAPTCHA session is invalid.")
    if session.expires_at <= now:
        raise CaptchaExpired("Google CAPTCHA session has expired.")
    if session.consumed_at is not None:
        raise CaptchaInvalid("Google CAPTCHA session has already been used.")
    if session.action != action:
        raise CaptchaInvalid("Google CAPTCHA session is not valid for this action.")

    verify_google_recaptcha(token)

    # Re-check under a row lock after the network call. The same session cannot
    # issue more than one VAKA proof even if two requests race.
    with transaction.atomic():
        session = (
            GoogleCaptchaSession.objects.select_for_update()
            .filter(pk=session_uuid)
            .first()
        )
        now = timezone.now()
        if session is None:
            raise CaptchaInvalid("Google CAPTCHA session is invalid.")
        if session.expires_at <= now:
            raise CaptchaExpired("Google CAPTCHA session has expired.")
        if session.consumed_at is not None:
            raise CaptchaInvalid("Google CAPTCHA session has already been used.")
        if session.action != action:
            raise CaptchaInvalid("Google CAPTCHA session is not valid for this action.")

        session.consumed_at = now
        session.save(update_fields=["consumed_at"])
        return issue_external_captcha_proof(
            action=action,
            provider="google_recaptcha_v2",
        )
