
"""Central DRF exception handling and server-side diagnostics."""

import logging
import traceback

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler, set_rollback

from .api_errors import error_payload
from .sentry import capture_unhandled_exception


logger = logging.getLogger("vaka.api_errors")


def _safe_route(context):
    request = context.get("request")
    match = getattr(request, "resolver_match", None)

    # Use URL name, not raw URLs with IDs or private data.
    return getattr(match, "url_name", None) or "unresolved"


def log_unhandled_api_exception(exc, context):
    # Record the call path without formatting exception text, source or locals.
    frames = [
        f"{frame.f_globals.get('__name__', 'unknown')}.{frame.f_code.co_name}:{lineno}"
        for frame, lineno in traceback.walk_tb(exc.__traceback__)
    ]
    logger.error(
        "API exception type=%s route=%s stack=%s",
        type(exc).__name__,
        _safe_route(context),
        " -> ".join(frames) or "unknown",
    )


def custom_exception_handler(exc, context):
    """Handle DRF exceptions using the shared error contract.

    The middleware added in the next step will normalize
    the final HTTP response body.
    """

    if isinstance(exc, DjangoValidationError):
        if hasattr(exc, "message_dict"):
            exc = ValidationError(exc.message_dict)
        else:
            exc = ValidationError(exc.messages)

    response = drf_exception_handler(exc, context)

    if response is not None:
        response._api_error_payload = error_payload(
            response.status_code,
            response.data,
            exception=exc,
        )
        if response.status_code >= 500:
            log_unhandled_api_exception(exc, context)
            response._api_exception_logged = True
        return response

    # Unexpected exception: capture safely, log without payloads, and return a generic response.
    capture_unhandled_exception(
        exc,
        request=context.get("request"),
    )
    log_unhandled_api_exception(exc, context)

    set_rollback()

    response = Response(
        {"detail": "An unexpected server error occurred."},
        status=500,
    )

    response._api_error_payload = error_payload(500)
    response._api_exception_logged = True

    return response
