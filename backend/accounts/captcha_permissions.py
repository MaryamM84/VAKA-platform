"""CAPTCHA proof enforcement for sensitive POST endpoints."""

from rest_framework.exceptions import APIException
from rest_framework.permissions import BasePermission

from django.conf import settings

from .captcha import CaptchaExpired as ServiceCaptchaExpired
from .captcha import CaptchaInvalid as ServiceCaptchaInvalid
from .captcha import consume_captcha_proof


class CaptchaRequired(APIException):
    status_code = 400
    default_detail = "CAPTCHA verification is required."
    default_code = "captcha_required"


class CaptchaInvalid(APIException):
    status_code = 400
    default_detail = "CAPTCHA proof is invalid. Please solve a new challenge."
    default_code = "captcha_invalid"


class CaptchaExpired(APIException):
    status_code = 400
    default_detail = "CAPTCHA proof has expired. Please solve a new challenge."
    default_code = "captcha_expired"


class CaptchaProofPermission(BasePermission):
    """Require and consume a one-time proof for a view's configured action."""

    message = "CAPTCHA verification is required."

    def has_permission(self, request, view):
        if not getattr(settings, "CAPTCHA_ENABLED", True):
            return True

        # BidSubmissionView also serves GET /api/offers/bids/; only POST is protected.
        if request.method != "POST":
            return True

        action = getattr(view, "captcha_action", None)
        if not action:
            return True

        token = request.headers.get("X-Captcha-Token", "").strip()
        if not token:
            raise CaptchaRequired()

        try:
            consume_captcha_proof(token, expected_action=action)
        except ServiceCaptchaExpired:
            raise CaptchaExpired() from None
        except ServiceCaptchaInvalid:
            raise CaptchaInvalid() from None

        return True
