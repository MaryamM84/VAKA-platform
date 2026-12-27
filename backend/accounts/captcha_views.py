"""Google reCAPTCHA v2 API with a self-hosted image fallback."""

import logging

from django.conf import settings
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from config.sentry import capture_unhandled_exception

from .captcha import (
    CaptchaExpired as ServiceCaptchaExpired,
    CaptchaInvalid as ServiceCaptchaInvalid,
    create_captcha_challenge,
    verify_captcha_answer,
)
from .captcha_permissions import CaptchaExpired, CaptchaInvalid
from .captcha_serializers import (
    GOOGLE_PROVIDER,
    LOCAL_PROVIDER,
    CaptchaChallengeRequestSerializer,
    CaptchaChallengeResponseSerializer,
    CaptchaVerifyRequestSerializer,
    CaptchaVerifyResponseSerializer,
)
from .google_captcha import (
    CaptchaProviderUnavailable,
    create_google_captcha_session,
    google_recaptcha_is_configured,
    verify_google_captcha_session,
)


logger = logging.getLogger(__name__)


class CaptchaUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = (
        "Google CAPTCHA is temporarily unavailable. "
        "Request the VAKA image fallback and try again."
    )
    default_code = "captcha_provider_unavailable"


def _no_cache(response):
    response["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
    response["Pragma"] = "no-cache"
    return response


def _local_challenge_payload(action):
    challenge, media, _answer_for_internal_use = create_captcha_challenge(
        action=action,
    )
    return {
        "provider": LOCAL_PROVIDER,
        "action": action,
        "challenge": str(challenge.challenge_id),
        "kind": challenge.kind,
        "media": media,
        "fallback_available": False,
    }


class CaptchaChallengeView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "captcha_generate"

    @extend_schema(
        tags=["Authentication"],
        operation_id="auth_captcha_create",
        summary="Get Google reCAPTCHA configuration or local image fallback",
        description=(
            "Returns the public Google reCAPTCHA v2 Checkbox site key for the "
            "requested action. If Google is not configured or the frontend "
            "requests provider=vaka_image, returns a local 4x4 image challenge. "
            "The local image challenge is the fallback when Google Siteverify "
            "is unavailable. Audio CAPTCHA is not supported."
        ),
        request=CaptchaChallengeRequestSerializer,
        responses={
            200: CaptchaChallengeResponseSerializer,
            400: OpenApiResponse(description="Unsupported action or provider."),
            429: OpenApiResponse(description="CAPTCHA configuration rate limit exceeded."),
            503: OpenApiResponse(description="No CAPTCHA provider is available."),
        },
    )
    def post(self, request):
        serializer = CaptchaChallengeRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if not getattr(settings, "CAPTCHA_ENABLED", True):
            raise CaptchaUnavailable(
                "CAPTCHA verification is disabled on this server."
            )

        action = serializer.validated_data["action"]
        requested_provider = serializer.validated_data.get("provider")
        configured_provider = getattr(
            settings, "CAPTCHA_PROVIDER", GOOGLE_PROVIDER
        )
        provider = requested_provider or configured_provider

        if provider == GOOGLE_PROVIDER:
            if google_recaptcha_is_configured():
                try:
                    google_session = create_google_captcha_session(action)
                except Exception as exc:
                    capture_unhandled_exception(exc, request=request)
                    logger.warning("Google CAPTCHA session creation failed.")
                    raise CaptchaUnavailable() from None
                response_data = {
                    "provider": GOOGLE_PROVIDER,
                    "action": action,
                    "challenge": str(google_session.session_id),
                    "site_key": settings.GOOGLE_RECAPTCHA_SITE_KEY,
                    "fallback_available": bool(
                        getattr(settings, "CAPTCHA_FALLBACK_ENABLED", True)
                    ),
                }
            elif getattr(settings, "CAPTCHA_FALLBACK_ENABLED", True):
                try:
                    response_data = _local_challenge_payload(action)
                except Exception as exc:
                    capture_unhandled_exception(exc, request=request)
                    logger.warning("CAPTCHA fallback challenge generation failed.")
                    raise CaptchaUnavailable() from None
            else:
                raise CaptchaUnavailable(
                    "Google CAPTCHA is not configured and fallback is disabled."
                )
        elif provider == LOCAL_PROVIDER:
            fallback_enabled = getattr(
                settings, "CAPTCHA_FALLBACK_ENABLED", True
            )
            local_is_primary = configured_provider == LOCAL_PROVIDER
            if not fallback_enabled and not local_is_primary:
                raise CaptchaUnavailable("The local CAPTCHA fallback is disabled.")
            try:
                response_data = _local_challenge_payload(action)
            except Exception as exc:
                capture_unhandled_exception(exc, request=request)
                logger.warning("CAPTCHA fallback challenge generation failed.")
                raise CaptchaUnavailable() from None
        else:
            # The serializer should make this branch unreachable.
            raise CaptchaUnavailable("Unsupported CAPTCHA provider.")

        return _no_cache(Response(response_data, status=status.HTTP_200_OK))


class CaptchaVerifyView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "captcha_verify"

    @extend_schema(
        tags=["Authentication"],
        operation_id="auth_captcha_verify",
        summary="Verify Google reCAPTCHA or the local image fallback",
        description=(
            "For Google reCAPTCHA v2, send provider=google_recaptcha_v2, action, "
            "the challenge session id returned by the config endpoint, and the "
            "browser's g-recaptcha-response token. The backend verifies "
            "it with Google's Siteverify API and returns an action-bound, "
            "single-use VAKA proof. If Siteverify is unavailable, the endpoint "
            "returns 503 with error.code=captcha_provider_unavailable; the "
            "frontend can request provider=vaka_image from POST /api/auth/captcha/ "
            "and verify that local challenge here. The resulting VAKA proof is "
            "sent in X-Captcha-Token to the protected authentication POST endpoint."
        ),
        request=CaptchaVerifyRequestSerializer,
        responses={
            200: CaptchaVerifyResponseSerializer,
            400: OpenApiResponse(description="Invalid or expired CAPTCHA token/challenge."),
            429: OpenApiResponse(description="CAPTCHA verification rate limit exceeded."),
            503: OpenApiResponse(description="Google Siteverify is unavailable; use local fallback."),
        },
    )
    def post(self, request):
        serializer = CaptchaVerifyRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if not getattr(settings, "CAPTCHA_ENABLED", True):
            raise CaptchaUnavailable(
                "CAPTCHA verification is disabled on this server."
            )

        data = serializer.validated_data
        provider = data["provider"]
        action = data["action"]

        try:
            if provider == GOOGLE_PROVIDER:
                token, expires_in = verify_google_captcha_session(
                    session_id=data["challenge"],
                    action=action,
                    token=data["token"],
                )
            else:
                fallback_enabled = getattr(
                    settings, "CAPTCHA_FALLBACK_ENABLED", True
                )
                local_is_primary = getattr(
                    settings, "CAPTCHA_PROVIDER", GOOGLE_PROVIDER
                ) == LOCAL_PROVIDER
                if not fallback_enabled and not local_is_primary:
                    raise CaptchaProviderUnavailable(
                        "The local CAPTCHA fallback is disabled."
                    )
                token, expires_in = verify_captcha_answer(
                    challenge_id=data["challenge"],
                    answer=data["answer"],
                    expected_action=action,
                )
        except CaptchaProviderUnavailable:
            raise CaptchaUnavailable() from None
        except ServiceCaptchaExpired:
            raise CaptchaExpired() from None
        except ServiceCaptchaInvalid:
            raise CaptchaInvalid() from None
        except Exception as exc:
            capture_unhandled_exception(exc, request=request)
            logger.warning("CAPTCHA verification failed unexpectedly.")
            raise CaptchaUnavailable() from None

        response = Response(
            {
                "token": token,
                "expires_in": expires_in,
                "provider": provider,
            },
            status=status.HTTP_200_OK,
        )
        return _no_cache(response)
