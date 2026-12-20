from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from offers.models import Bid, BidStatus
from tasks.choices import TaskStatus
from tasks.models import Task
from notifications.services import notify_task_reminder


class Command(BaseCommand):
    help = (
        "Create one idempotent reminder for both parties when an assigned "
        "task is due to start within the next 24 hours."
    )

    def handle(self, *args, **options):
        now = timezone.now()
        window_end = now + timedelta(hours=24)
        task_ids = Task.objects.filter(
            status=TaskStatus.ASSIGNED,
            deleted_at__isnull=True,
            execution_window_start_at__gt=now,
            execution_window_start_at__lte=window_end,
        ).values_list("pk", flat=True)

        processed = 0
        for task_id in task_ids.iterator():
            with transaction.atomic():
                task = Task.objects.select_for_update().filter(
                    pk=task_id,
                    status=TaskStatus.ASSIGNED,
                    deleted_at__isnull=True,
                    execution_window_start_at__gt=timezone.now(),
                    execution_window_start_at__lte=timezone.now() + timedelta(hours=24),
                ).select_related("employer_user").first()
                if task is None:
                    continue

                bid = Bid.objects.select_related(
                    "executor_profile", "executor_profile__user",
                ).filter(task=task, status=BidStatus.ACCEPTED).first()
                if bid is None:
                    continue

                notify_task_reminder(task, bid)
                processed += 1

        self.stdout.write(self.style.SUCCESS(
            f"Processed {processed} assigned task(s) for 24-hour reminders."
        ))
