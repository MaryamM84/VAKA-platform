"""Opt-in, read-only pricing history from the requesting employer's own work."""

from datetime import timedelta

from django.db import transaction
from django.db.models import Exists, F, OuterRef
from django.utils import timezone

from .historical_pricing import PricingQuery, WageSample
from .synthetic_pricing import PriceSourceMode, get_price_source_mode

HISTORY_DAYS = 90
MAX_CANDIDATES = 200


def load_historical_wages(query: PricingQuery, *, employer_id) -> tuple[WageSample, ...]:
    """Never query payments unless the server explicitly selects historical.

    Use ordinary completed employer-approved settlements, gross labor only.
    Restrict history to the authenticated employer, first stop, matching city,
    category and currency. No task texts, addresses or user IDs leave this layer.
    """
    if get_price_source_mode() is not PriceSourceMode.HISTORICAL:
        return ()
    # Lazy imports keep the synthetic path independent of payment ORM models.
    from offers.models import BidStatus
    from payments.lifecycle import EscrowStatus
    from payments.models import EscrowSettlement
    from tasks.choices import TaskStatus
    from tasks.models import TaskLocation, TaskRequiredSkill

    first_stop = TaskLocation.objects.filter(
        task_id=OuterRef("task_id"), stop_order=1, city__iexact=query.city.strip(),
    )
    with transaction.atomic():
        rows = list(
            EscrowSettlement.objects.filter(
                strategy=EscrowSettlement.Strategy.EMPLOYER_APPROVAL,
                created_at__gte=timezone.now() - timedelta(days=HISTORY_DAYS),
                currency_code="IRR", reservation__currency_code="IRR",
                task__currency_code="IRR", task__employer_user_id=employer_id,
                task__category_id=query.category_id, task__status=TaskStatus.COMPLETED,
                task__deleted_at__isnull=True,
                reservation__task_id=F("task_id"),
                reservation__bid__task_id=F("task_id"),
                reservation__bid__status=BidStatus.ACCEPTED,
                reservation__settled_at__isnull=False,
                reservation__status=EscrowStatus.RELEASED.value,
                reservation__wallet__user_id=employer_id,
                reservation__labor_amount__gt=0,
                reservation__bid__proposed_duration_minutes__gte=max(1, (query.duration_minutes + 1) // 2),
                reservation__bid__proposed_duration_minutes__lte=min(300, query.duration_minutes * 2),
            ).filter(Exists(first_stop))
            .order_by("-created_at", "-settlement_id")
            .values("task_id", "task__urgency", "reservation__labor_amount",
                    "reservation__bid__proposed_duration_minutes")[:MAX_CANDIDATES]
        )
        # At most one sample per task, even if legacy rows contain duplicates.
        unique = {}
        for row in rows:
            unique.setdefault(row["task_id"], row)
        skills = {}
        if unique:
            for task_id, skill_id in TaskRequiredSkill.objects.filter(
                task_id__in=unique,
            ).values_list("task_id", "skill_id"):
                skills.setdefault(task_id, set()).add(str(skill_id))
    return tuple(
        WageSample(
            category_id=query.category_id, city=query.city,
            duration_minutes=row["reservation__bid__proposed_duration_minutes"],
            wage_amount=row["reservation__labor_amount"], urgency=row["task__urgency"],
            skill_ids=frozenset(skills.get(task_id, ())),
        ) for task_id, row in unique.items()
    )
