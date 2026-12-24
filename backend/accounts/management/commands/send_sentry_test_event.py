
import sentry_sdk

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Send a synthetic exception to verify Sentry integration."

    def handle(self, *args, **options):

        dsn = getattr(settings, "SENTRY_DSN", "")
        environment = getattr(
            settings,
            "SENTRY_ENVIRONMENT",
            "development",
        )

        if not dsn:
            raise CommandError(
                "SENTRY_DSN is not configured."
            )

        if environment.lower() in ("production", "prod"):
            raise CommandError(
                "Test events are disabled in production."
            )

        try:
            raise RuntimeError(
                "VAKA Sentry integration verification event"
            )

        except RuntimeError as exc:
            event_id = sentry_sdk.capture_exception(exc)

        sentry_sdk.flush(timeout=10)

        if not event_id:
            raise CommandError(
                "Sentry did not return an event ID. "
                "Check SDK initialization and DSN."
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Sentry test event sent. Event ID: {event_id}"
            )
        )
