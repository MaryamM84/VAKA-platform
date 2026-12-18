"""Image-only CAPTCHA challenge and verification endpoints."""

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
    CaptchaChallengeRequestSerializer,
    CaptchaChallengeResponseSerializer,
    CaptchaVerifyRequestSerializer,
    CaptchaVerifyResponseSerializer,
)


logger = logging.getLogger(__name__)


class CaptchaUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "CAPTCHA service is temporarily unavailable."
    default_code = "captcha_unavailable"


class CaptchaChallengeView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "captcha_generate"

    @extend_schema(
        tags=["Authentication"],
        operation_id="auth_captcha_create",
        summary="Generate an image-only CAPTCHA challenge",
        description=(
            "Creates a short-lived 4x4 image challenge for the requested action. "
            "Only the light and bike image kinds are supported. Audio CAPTCHA "
            "is intentionally disabled."
        ),
        request=CaptchaChallengeRequestSerializer,
        responses={
            200: CaptchaChallengeResponseSerializer,
            400: OpenApiResponse(description="Unsupported action or audio CAPTCHA request."),
            429: OpenApiResponse(description="CAPTCHA generation rate limit exceeded."),
            503: OpenApiResponse(description="CAPTCHA generation is temporarily unavailable."),
        },
    )
    def post(self, request):
        serializer = CaptchaChallengeRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if not getattr(settings, "CAPTCHA_ENABLED", True):
            raise CaptchaUnavailable(
                "CAPTCHA verification is disabled on this server."
            )

        try:
            challenge, media, _answer_for_internal_use = create_captcha_challenge(
                action=serializer.validated_data["action"],
            )
        except Exception as exc:
            capture_unhandled_exception(exc)
            logger.warning("CAPTCHA challenge generation failed.")
            raise CaptchaUnavailable() from None

        response = Response(
            {
                "challenge": str(challenge.challenge_id),
                "kind": challenge.kind,
                "media": media,
            },
            status=status.HTTP_200_OK,
        )
        response["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
        response["Pragma"] = "no-cache"
        return response


class CaptchaVerifyView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "captcha_verify"

    @extend_schema(
        tags=["Authentication"],
        operation_id="auth_captcha_verify",
        summary="Verify an image CAPTCHA answer",
        description=(
            "Accepts sorted, comma-separated row-major cell indexes from 0 to 15. "
            "A successful verification returns an action-bound, single-use proof "
            "for the X-Captcha-Token header."
        ),
        request=CaptchaVerifyRequestSerializer,
        responses={
            200: CaptchaVerifyResponseSerializer,
            400: OpenApiResponse(description="Invalid or expired CAPTCHA challenge."),
            429: OpenApiResponse(description="CAPTCHA verification rate limit exceeded."),
        },
    )
    def post(self, request):
        serializer = CaptchaVerifyRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if not getattr(settings, "CAPTCHA_ENABLED", True):
            raise CaptchaUnavailable(
                "CAPTCHA verification is disabled on this server."
            )

        try:
            token, expires_in = verify_captcha_answer(
                challenge_id=serializer.validated_data["challenge"],
                answer=serializer.validated_data["answer"],
            )
        except ServiceCaptchaExpired:
            raise CaptchaExpired() from None
        except ServiceCaptchaInvalid:
            raise CaptchaInvalid() from None

        response = Response(
            {"token": token, "expires_in": expires_in},
            status=status.HTTP_200_OK,
        )
        response["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
        response["Pragma"] = "no-cache"
        return response
