from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import RequestFactory, SimpleTestCase, override_settings

from config.sentry import capture_unhandled_exception, scrub_sentry_event


@override_settings(
    SENTRY_DSN="https://public@example.ingest.sentry.io/123",
    ALLOWED_HOSTS=["testserver", "api.example.test"],
)
class SentryRequestContextTests(SimpleTestCase):
    def _mock_scope(self, mock_push_scope):
        scope = MagicMock()
        scope_context = MagicMock()
        scope_context.__enter__.return_value = scope
        scope_context.__exit__.return_value = False
        mock_push_scope.return_value = scope_context
        return scope

    @patch("sentry_sdk.capture_exception", return_value="test-event-id")
    @patch("sentry_sdk.push_scope")
    def test_authenticated_request_adds_only_internal_user_id_and_safe_url(
        self,
        mock_push_scope,
        mock_capture_exception,
    ):
        scope = self._mock_scope(mock_push_scope)
        request = RequestFactory().post(
            "/api/auth/register/?token=must-not-be-sent",
            HTTP_HOST="api.example.test",
        )
        request.user = SimpleNamespace(
            is_authenticated=True,
            pk=42,
            email="private@example.test",
            username="private-user",
            phone="09120000000",
        )
        exception = RuntimeError("Synthetic Sentry context test")

        event_id = capture_unhandled_exception(exception, request=request)

        self.assertEqual(event_id, "test-event-id")
        scope.set_user.assert_called_once_with({"id": "42"})
        scope.add_event_processor.assert_called_once()
        mock_capture_exception.assert_called_once_with(exception)

        processor = scope.add_event_processor.call_args.args[0]
        event = processor({"request": {}}, {})
        cleaned = scrub_sentry_event(event)

        self.assertEqual(
            cleaned["request"]["url"],
            "http://api.example.test/api/auth/register/",
        )
        self.assertEqual(cleaned["request"]["method"], "POST")
        self.assertNotIn("must-not-be-sent", cleaned["request"]["url"])

    @patch("sentry_sdk.capture_exception", return_value="anonymous-event-id")
    @patch("sentry_sdk.push_scope")
    def test_anonymous_request_does_not_add_user_context(
        self,
        mock_push_scope,
        mock_capture_exception,
    ):
        scope = self._mock_scope(mock_push_scope)
        request = RequestFactory().get("/api/health/")
        request.user = SimpleNamespace(is_authenticated=False)
        exception = RuntimeError("Synthetic anonymous Sentry test")

        event_id = capture_unhandled_exception(exception, request=request)

        self.assertEqual(event_id, "anonymous-event-id")
        scope.set_user.assert_not_called()
        scope.add_event_processor.assert_called_once()
        mock_capture_exception.assert_called_once_with(exception)

    def test_scrubber_keeps_only_user_id_and_removes_url_query_and_fragment(self):
        event = {
            "user": {
                "id": 42,
                "email": "private@example.test",
                "username": "private-user",
                "ip_address": "192.0.2.1",
            },
            "request": {
                "url": "https://user:pass@api.example.test/api/tasks/?token=secret#fragment",
            },
        }

        cleaned = scrub_sentry_event(event)

        self.assertEqual(cleaned["user"], {"id": "42"})
        self.assertEqual(
            cleaned["request"]["url"],
            "https://api.example.test/api/tasks/",
        )
