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


def _safe_url_without_credentials_or_query(url):
    """Keep the request destination while removing credentials and query data."""
    if not isinstance(url, str):
        return url

    try:
        parts = urlsplit(url)
        hostname = parts.hostname or ""
        if ":" in hostname and not hostname.startswith("["):
            hostname = f"[{hostname}]"

        try:
            port = parts.port
        except ValueError:
            port = None

        netloc = hostname
        if port is not None:
            netloc = f"{netloc}:{port}"

        return urlunsplit((parts.scheme, netloc, parts.path, "", ""))
    except (TypeError, ValueError):
        # Do not fail error reporting because a malformed URL was supplied.
        return url.split("?", 1)[0].split("#", 1)[0]


def _safe_request_url(request):
    """Build an absolute URL from the path only; never include query values."""
    if request is None:
        return None

    path = getattr(request, "path", None) or "/"
    build_absolute_uri = getattr(request, "build_absolute_uri", None)

    try:
        raw_url = (
            build_absolute_uri(path)
            if callable(build_absolute_uri)
            else path
        )
    except Exception:
        raw_url = path

    return _safe_url_without_credentials_or_query(str(raw_url))


def _request_event_processor(request):
    """Attach only safe request URL/method data to this one Sentry event."""
    safe_url = _safe_request_url(request)
    method = getattr(request, "method", None)

    def add_safe_request_context(event, hint):
        if not isinstance(event, dict):
            return event

        request_context = event.get("request")
        if not isinstance(request_context, dict):
            request_context = {}

        if safe_url:
            request_context["url"] = safe_url
        if method:
            request_context["method"] = str(method).upper()

        event["request"] = request_context
        return event

    return add_safe_request_context


def scrub_sentry_event(event, hint=None):
    """Remove request payloads and secrets, retaining only an internal user ID."""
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
        request.pop("remote_addr", None)
        request.pop("fragment", None)
        headers = request.get("headers")
        if isinstance(headers, dict):
            # Keep only the non-sensitive content type. Sensitive headers are
            # retained as filtered markers for useful diagnostics; all other
            # headers (including forwarded IP and user-agent values) are dropped.
            request["headers"] = {
                key: _scrub_value(value, key)
                for key, value in headers.items()
                if str(key).lower() == "content-type"
                or _SENSITIVE_KEY.search(str(key))
            }
        url = request.get("url")
        if isinstance(url, str):
            request["url"] = _safe_url_without_credentials_or_query(url)

    # Keep only the opaque internal ID required for debugging. Do not send
    # email, username, IP address, phone number, or other user profile fields.
    user = event.get("user")
    if isinstance(user, dict) and user.get("id") is not None:
        event["user"] = {"id": str(user["id"])}
    else:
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
        # User identity collection is enabled only so the internal user ID can
        # be attached. scrub_sentry_event strips every other user field.
        # Request bodies, cookies, headers and query parameters are disabled.
        data_collection={
            "user_info": True,
            "http_bodies": [],
            "cookies": {"mode": "off"},
            "http_headers": {"request": {"mode": "off"}},
            "url_query_params": {"mode": "off"},
            "gen_ai": {"inputs": False, "outputs": False},
            "graphql": {"document": False, "variables": False},
            "database_query_data": False,
            "queues": False,
            "stack_frame_variables": False,
        },
        include_local_variables=False,
        attach_stacktrace=True,
        max_breadcrumbs=50,
        traces_sample_rate=traces_sample_rate,
        before_send=scrub_sentry_event,
        before_send_transaction=scrub_sentry_event,
    )


def capture_unhandled_exception(exception, request=None):
    """Capture an exception with safe user and request context, when available."""
    from django.conf import settings

    if not getattr(settings, "SENTRY_DSN", ""):
        return None

    try:
        import sentry_sdk

        with sentry_sdk.push_scope() as scope:
            user = getattr(request, "user", None) if request is not None else None
            if getattr(user, "is_authenticated", False):
                user_id = getattr(user, "pk", None)
                if user_id is not None:
                    scope.set_user({"id": str(user_id)})

            if request is not None:
                scope.add_event_processor(_request_event_processor(request))

            return sentry_sdk.capture_exception(exception)
    except Exception:
        # Error reporting must never replace or mask the original API failure.
        return None
