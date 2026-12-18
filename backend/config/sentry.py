"""Sentry initialization and defensive event scrubbing for VAKA."""

import re
from urllib.parse import urlsplit, urlunsplit


_SENSITIVE_KEY = re.compile(
    r"(authorization|cookie|captcha|token|password|secret|api[_-]?key|"
    r"national[_-]?code|iban|otp|phone|mobile|email|ip[_-]?address|dsn)",
    re.IGNORECASE,
)
_BEARER = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/\-=]+")
_SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(password|secret|token|api[_-]?key|authorization)\s*[:=]\s*([^\s,;]+)"
)


def _scrub_value(value, key=""):
    if key and _SENSITIVE_KEY.search(str(key)):
        return "[Filtered]"

    if isinstance(value, dict):
        return {
            item_key: _scrub_value(item_value, item_key)
            for item_key, item_value in value.items()
        }

    if isinstance(value, list):
        return [_scrub_value(item) for item in value]

    if isinstance(value, tuple):
        return tuple(_scrub_value(item) for item in value)

    if isinstance(value, str):
        value = _BEARER.sub("Bearer [Filtered]", value)
        return _SECRET_ASSIGNMENT.sub(r"\1=[Filtered]", value)

    return value


def scrub_sentry_event(event, hint=None):
    """Remove request payloads, credentials and direct personal identifiers."""
    if not isinstance(event, dict):
        return event

    request = event.get("request")
    if isinstance(request, dict):
        # Do not send request bodies or query strings: they may contain passwords,
        # OTPs, CAPTCHA proofs, identity data or private search terms.
        request.pop("data", None)
        request.pop("query_string", None)
        request.pop("cookies", None)
        request.pop("env", None)
        headers = request.get("headers")
        if isinstance(headers, dict):
            request["headers"] = _scrub_value(headers)
        url = request.get("url")
        if isinstance(url, str):
            parts = urlsplit(url)
            request["url"] = urlunsplit(
                (parts.scheme, parts.netloc, parts.path, "", "")
            )

    # VAKA error tracking does not need user profiles or raw identifiers.
    event.pop("user", None)

    for section in (
        "extra", "contexts", "tags", "breadcrumbs", "exception",
        "logentry", "message", "transaction",
    ):
        if section in event:
            event[section] = _scrub_value(event[section])

    return event


def configure_sentry(*, dsn, environment, traces_sample_rate=0.0):
    """Initialize Sentry only when an explicit DSN is configured."""
    if not dsn:
        return

    import sentry_sdk
    from sentry_sdk.integrations.django import DjangoIntegration

    sentry_sdk.init(
        dsn=dsn,
        integrations=[DjangoIntegration()],
        environment=environment or "development",
        send_default_pii=False,
        include_local_variables=False,
        attach_stacktrace=True,
        max_breadcrumbs=50,
        traces_sample_rate=traces_sample_rate,
        before_send=scrub_sentry_event,
        before_send_transaction=scrub_sentry_event,
    )


def capture_unhandled_exception(exception):
    """Capture exceptions handled by VAKA's custom API error envelope."""
    from django.conf import settings

    if not getattr(settings, "SENTRY_DSN", ""):
        return

    try:
        import sentry_sdk

        sentry_sdk.capture_exception(exception)
    except Exception:
        # Error reporting must never replace or mask the original API failure.
        return
