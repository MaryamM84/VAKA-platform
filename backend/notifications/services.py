"""Idempotent notification factories for VAKA domain events.

Call these helpers from the existing atomic business services. Notification rows
are written in the same transaction as the event that caused them.
"""

from .models import (
    Notification,
    NotificationEntityType,
    NotificationType,
)


def _recipient_role(*, recipient, task=None, bid=None):
    if task is not None and task.employer_user_id == recipient.pk:
        return "EMPLOYER"
    if bid is not None and bid.executor_profile.user_id == recipient.pk:
        return "EXECUTOR"
    if task is not None:
        from offers.models import Bid, BidStatus
        if Bid.objects.filter(
            task_id=task.pk,
            executor_profile__user_id=recipient.pk,
            status=BidStatus.ACCEPTED,
        ).exists():
            return "EXECUTOR"
    from accounts.models import UserRole
    role_codes = set(
        UserRole.objects.filter(user_id=recipient.pk)
        .values_list("role__code", flat=True)
    )
    if "ARBITER" in role_codes or "ADMIN" in role_codes:
        return "ADMIN"
    if "EXECUTOR" in role_codes:
        return "EXECUTOR"
    if "EMPLOYER" in role_codes:
        return "EMPLOYER"
    return "USER"


def _task_metadata(task, *, recipient, bid=None, **extra):
    metadata = {
        "task_id": str(task.pk),
        "task_title": task.title,
        "recipient_role": _recipient_role(
            recipient=recipient, task=task, bid=bid,
        ),
    }
    metadata.update(extra)
    return metadata


def create_notification(
    *,
    recipient,
    notification_type,
    title,
    message,
    actor=None,
    entity_type=NotificationEntityType.SYSTEM,
    entity_id="",
    metadata=None,
    requires_action=False,
    event_key=None,
    notify_actor=False,
):
    """Create one recipient-scoped notification, idempotently when keyed."""
    if recipient is None or getattr(recipient, "pk", None) is None:
        return None
    if not notify_actor and actor is not None and actor.pk == recipient.pk:
        return None

    defaults = {
        "actor_user": actor,
        "notification_type": notification_type,
        "title": title,
        "message": message,
        "entity_type": entity_type,
        "entity_id": str(entity_id or ""),
        "metadata": metadata or {},
        "requires_action": bool(requires_action),
    }
    if event_key:
        notification, _created = Notification.objects.get_or_create(
            recipient_user=recipient,
            event_key=str(event_key)[:180],
            defaults=defaults,
        )
        return notification

    return Notification.objects.create(
        recipient_user=recipient,
        event_key=None,
        **defaults,
    )


def resolve_action_notifications(
    *, entity_type, entity_id, recipient=None,
):
    """Clear action indicators without changing read/unread state."""
    queryset = Notification.objects.filter(
        entity_type=entity_type,
        entity_id=str(entity_id),
        requires_action=True,
    )
    if recipient is not None:
        queryset = queryset.filter(recipient_user=recipient)
    return queryset.update(requires_action=False)


def notify_bid_received(bid):
    task = bid.task
    executor = bid.executor_profile.user
    return create_notification(
        recipient=task.employer_user,
        actor=executor,
        notification_type=NotificationType.BID_RECEIVED,
        title="پیشنهاد جدید دریافت شد",
        message=f"{executor.full_name or 'یک مجری'} برای کار «{task.title}» پیشنهاد ثبت کرده است.",
        entity_type=NotificationEntityType.BID,
        entity_id=bid.pk,
        event_key=f"bid:{bid.pk}:received",
        requires_action=True,
        metadata=_task_metadata(
            task, recipient=task.employer_user, bid=bid,
            bid_id=str(bid.pk),
            executor_user_id=str(executor.pk),
            proposed_wage_amount=bid.proposed_wage_amount,
            proposed_duration_minutes=bid.proposed_duration_minutes,
        ),
    )


def notify_bid_updated(bid, *, actor):
    task = bid.task
    executor = bid.executor_profile.user
    updated_at = bid.updated_at.isoformat() if bid.updated_at else str(bid.pk)
    return create_notification(
        recipient=task.employer_user,
        actor=actor,
        notification_type=NotificationType.BID_UPDATED,
        title="پیشنهاد ویرایش شد",
        message=f"مجری پیشنهاد خود را برای کار «{task.title}» ویرایش کرده است.",
        entity_type=NotificationEntityType.BID,
        entity_id=bid.pk,
        event_key=f"bid:{bid.pk}:updated:{updated_at}",
        requires_action=True,
        metadata=_task_metadata(
            task, recipient=task.employer_user, bid=bid,
            bid_id=str(bid.pk),
            proposed_wage_amount=bid.proposed_wage_amount,
            proposed_duration_minutes=bid.proposed_duration_minutes,
        ),
    )


def notify_bid_withdrawn(bid):
    task = bid.task
    executor = bid.executor_profile.user
    resolve_action_notifications(
        entity_type=NotificationEntityType.BID,
        entity_id=bid.pk,
        recipient=task.employer_user,
    )
    return create_notification(
        recipient=task.employer_user,
        actor=executor,
        notification_type=NotificationType.BID_WITHDRAWN,
        title="پیشنهاد پس گرفته شد",
        message=f"پیشنهاد ثبت‌شده برای کار «{task.title}» پس گرفته شد.",
        entity_type=NotificationEntityType.BID,
        entity_id=bid.pk,
        event_key=f"bid:{bid.pk}:withdrawn",
        metadata=_task_metadata(
            task, recipient=task.employer_user, bid=bid,
            bid_id=str(bid.pk),
        ),
    )


def notify_bid_rejected(bid, *, actor=None):
    task = bid.task
    executor = bid.executor_profile.user
    resolve_action_notifications(
        entity_type=NotificationEntityType.BID,
        entity_id=bid.pk,
        recipient=task.employer_user,
    )
    return create_notification(
        recipient=executor,
        actor=actor or task.employer_user,
        notification_type=NotificationType.BID_REJECTED,
        title="پیشنهاد شما رد شد",
        message=f"پیشنهاد شما برای کار «{task.title}» توسط کارفرما رد شد.",
        entity_type=NotificationEntityType.BID,
        entity_id=bid.pk,
        event_key=f"bid:{bid.pk}:rejected",
        metadata=_task_metadata(
            task, recipient=executor, bid=bid,
            bid_id=str(bid.pk),
        ),
    )


def notify_bid_accepted(bid, *, actor=None):
    task = bid.task
    executor = bid.executor_profile.user
    resolve_action_notifications(
        entity_type=NotificationEntityType.BID,
        entity_id=bid.pk,
        recipient=task.employer_user,
    )
    return create_notification(
        recipient=executor,
        actor=actor or task.employer_user,
        notification_type=NotificationType.BID_ACCEPTED,
        title="پیشنهاد شما پذیرفته شد",
        message=f"پیشنهاد شما برای کار «{task.title}» پذیرفته شد و کار به شما واگذار شد.",
        entity_type=NotificationEntityType.TASK,
        entity_id=task.pk,
        event_key=f"task:{task.pk}:bid:{bid.pk}:accepted",
        metadata=_task_metadata(
            task, recipient=executor, bid=bid,
            bid_id=str(bid.pk),
        ),
    )


def notify_bid_not_selected(bid, *, actor=None):
    task = bid.task
    executor = bid.executor_profile.user
    resolve_action_notifications(
        entity_type=NotificationEntityType.BID,
        entity_id=bid.pk,
        recipient=task.employer_user,
    )
    return create_notification(
        recipient=executor,
        actor=actor or task.employer_user,
        notification_type=NotificationType.BID_NOT_SELECTED,
        title="پیشنهاد شما انتخاب نشد",
        message=f"برای کار «{task.title}» مجری دیگری انتخاب شد.",
        entity_type=NotificationEntityType.BID,
        entity_id=bid.pk,
        event_key=f"bid:{bid.pk}:not-selected",
        metadata=_task_metadata(
            task, recipient=executor, bid=bid,
            bid_id=str(bid.pk),
        ),
    )


def notify_task_started(task, *, actor):
    return create_notification(
        recipient=task.employer_user,
        actor=actor,
        notification_type=NotificationType.TASK_STARTED,
        title="اجرای کار شروع شد",
        message=f"مجری اجرای کار «{task.title}» را شروع کرده است.",
        entity_type=NotificationEntityType.TASK,
        entity_id=task.pk,
        event_key=f"task:{task.pk}:started",
        metadata=_task_metadata(task, recipient=task.employer_user),
    )


def notify_progress_report(report):
    task = report.task
    executor = report.executor_profile.user
    return create_notification(
        recipient=task.employer_user,
        actor=executor,
        notification_type=NotificationType.TASK_PROGRESS,
        title="گزارش پیشرفت جدید",
        message=f"مجری پیشرفت کار «{task.title}» را به {report.progress_percent}٪ رسانده است.",
        entity_type=NotificationEntityType.TASK,
        entity_id=task.pk,
        event_key=f"progress-report:{report.pk}:created",
        metadata=_task_metadata(
            task, recipient=task.employer_user,
            report_id=str(report.pk),
            progress_percent=report.progress_percent,
        ),
    )


def notify_delivery_submitted(delivery):
    task = delivery.task
    executor = delivery.executor_profile.user
    return create_notification(
        recipient=task.employer_user,
        actor=executor,
        notification_type=NotificationType.TASK_SUBMITTED,
        title="کار برای بررسی تحویل داده شد",
        message=f"مجری کار «{task.title}» را برای بررسی نهایی تحویل داده است.",
        entity_type=NotificationEntityType.TASK,
        entity_id=task.pk,
        event_key=f"delivery:{delivery.pk}:submitted",
        requires_action=True,
        metadata=_task_metadata(
            task, recipient=task.employer_user,
            delivery_id=str(delivery.pk),
        ),
    )


def notify_cancellation_requested(task, *, actor):
    from offers.models import Bid, BidStatus

    bid = Bid.objects.select_related("executor_profile__user").filter(
        task=task, status=BidStatus.ACCEPTED,
    ).first()
    if bid is None:
        return None
    executor = bid.executor_profile.user
    return create_notification(
        recipient=executor,
        actor=actor,
        notification_type=NotificationType.TASK_CANCELLATION_REQUESTED,
        title="درخواست لغو کار ثبت شد",
        message=f"کارفرما درخواست لغو کار «{task.title}» را ثبت کرده است.",
        entity_type=NotificationEntityType.TASK,
        entity_id=task.pk,
        event_key=f"task:{task.pk}:cancellation-requested",
        requires_action=True,
        metadata=_task_metadata(
            task, recipient=executor, bid=bid,
            bid_id=str(bid.pk),
        ),
    )


def notify_task_cancelled_to_bidder(bid, *, actor=None):
    task = bid.task
    executor = bid.executor_profile.user
    resolve_action_notifications(
        entity_type=NotificationEntityType.BID,
        entity_id=bid.pk,
        recipient=task.employer_user,
    )
    return create_notification(
        recipient=executor,
        actor=actor or task.employer_user,
        notification_type=NotificationType.TASK_CANCELLED,
        title="کار لغو شد",
        message=f"کار «{task.title}» توسط کارفرما لغو شد.",
        entity_type=NotificationEntityType.TASK,
        entity_id=task.pk,
        event_key=f"task:{task.pk}:cancelled:bid:{bid.pk}",
        metadata=_task_metadata(
            task, recipient=executor, bid=bid,
            bid_id=str(bid.pk),
        ),
    )


def notify_task_expired(task, bids):
    create_notification(
        recipient=task.employer_user,
        notification_type=NotificationType.TASK_EXPIRED,
        title="مهلت ثبت پیشنهاد تمام شد",
        message=f"مهلت ثبت پیشنهاد برای کار «{task.title}» به پایان رسید.",
        entity_type=NotificationEntityType.TASK,
        entity_id=task.pk,
        event_key=f"task:{task.pk}:expired:employer",
        metadata=_task_metadata(task, recipient=task.employer_user),
    )
    for bid in bids:
        executor = bid.executor_profile.user
        resolve_action_notifications(
            entity_type=NotificationEntityType.BID,
            entity_id=bid.pk,
            recipient=task.employer_user,
        )
        create_notification(
            recipient=executor,
            notification_type=NotificationType.TASK_EXPIRED,
            title="مهلت ثبت پیشنهاد به پایان رسید",
            message=f"مهلت ثبت پیشنهاد برای کار «{task.title}» به پایان رسید.",
            entity_type=NotificationEntityType.TASK,
            entity_id=task.pk,
            event_key=f"task:{task.pk}:expired:bid:{bid.pk}",
            metadata=_task_metadata(
                task, recipient=executor, bid=bid,
                bid_id=str(bid.pk),
            ),
        )


def notify_task_completed(task, bid, *, actor=None):
    executor = bid.executor_profile.user
    resolve_action_notifications(
        entity_type=NotificationEntityType.TASK,
        entity_id=task.pk,
    )
    notices = []
    for recipient in (task.employer_user, executor):
        notices.append(create_notification(
            recipient=recipient,
            actor=actor,
            notification_type=NotificationType.TASK_COMPLETED,
            title="کار با موفقیت تکمیل شد",
            message=f"کار «{task.title}» تکمیل و تسویه آن ثبت شد.",
            entity_type=NotificationEntityType.TASK,
            entity_id=task.pk,
            event_key=f"task:{task.pk}:completed:recipient:{recipient.pk}",
            metadata=_task_metadata(
                task, recipient=recipient, bid=bid,
                bid_id=str(bid.pk),
                task_status="COMPLETED",
            ),
        ))
    return notices


def notify_task_reminder(task, bid):
    """Send one 24-hour reminder to both task parties."""
    executor = bid.executor_profile.user
    recipients = (task.employer_user, executor)
    created = []
    for recipient in recipients:
        role = _recipient_role(recipient=recipient, task=task, bid=bid)
        created.append(create_notification(
            recipient=recipient,
            notification_type=NotificationType.TASK_REMINDER,
            title="یادآوری زمان اجرای کار",
            message=f"زمان شروع اجرای کار «{task.title}» در ۲۴ ساعت آینده است.",
            entity_type=NotificationEntityType.TASK,
            entity_id=task.pk,
            event_key=(
                f"task:{task.pk}:reminder:24h:"
                f"{task.execution_window_start_at.isoformat()}:recipient:{recipient.pk}"
            ),
            metadata=_task_metadata(
                task, recipient=recipient, bid=bid,
                bid_id=str(bid.pk),
                reminder_window="24_HOURS",
                recipient_role=role,
                execution_window_start_at=task.execution_window_start_at.isoformat(),
            ),
        ))
    return created


def notify_task_cancellation_resolved(task, bid, *, actor, cancelled):
    resolve_action_notifications(
        entity_type=NotificationEntityType.TASK,
        entity_id=task.pk,
    )
    executor = bid.executor_profile.user
    notification_type = (
        NotificationType.TASK_CANCELLED
        if cancelled else NotificationType.TASK_CANCELLATION_RESOLVED
    )
    title = "کار لغو شد" if cancelled else "درخواست لغو کار رد شد"
    message = (
        f"کار «{task.title}» پس از بررسی لغو شد."
        if cancelled
        else f"درخواست لغو کار «{task.title}» رد شد و کار ادامه پیدا می‌کند."
    )
    notices = []
    for recipient in (task.employer_user, executor):
        notices.append(create_notification(
            recipient=recipient,
            actor=actor,
            notification_type=notification_type,
            title=title,
            message=message,
            entity_type=NotificationEntityType.TASK,
            entity_id=task.pk,
            event_key=f"task:{task.pk}:cancellation-resolved:{recipient.pk}",
            metadata=_task_metadata(
                task, recipient=recipient, bid=bid,
                bid_id=str(bid.pk),
                cancelled=cancelled,
            ),
        ))
    return notices


def notify_expense_claim_submitted(claim, *, actor):
    task = claim.task
    employer = task.employer_user
    return create_notification(
        recipient=employer,
        actor=actor,
        notification_type=NotificationType.EXPENSE_CLAIM_SUBMITTED,
        title="درخواست هزینه جدید",
        message=f"مجری برای کار «{task.title}» درخواست بازپرداخت هزینه ثبت کرده است.",
        entity_type=NotificationEntityType.EXPENSE_CLAIM,
        entity_id=claim.pk,
        event_key=f"expense-claim:{claim.pk}:submitted",
        requires_action=True,
        metadata=_task_metadata(
            task, recipient=employer,
            claim_id=str(claim.pk),
            amount=claim.amount_irr,
            currency_code=claim.currency_code,
        ),
    )


def notify_expense_claim_approved(claim, *, actor):
    task = claim.task
    executor = claim.executor_profile.user
    resolve_action_notifications(
        entity_type=NotificationEntityType.EXPENSE_CLAIM,
        entity_id=claim.pk,
        recipient=task.employer_user,
    )
    common = {
        "claim_id": str(claim.pk),
        "amount": claim.amount_irr,
        "currency_code": claim.currency_code,
        "status": "APPROVED",
    }
    worker_notice = create_notification(
        recipient=executor,
        actor=actor,
        notification_type=NotificationType.EXPENSE_CLAIM_APPROVED,
        title="درخواست هزینه تأیید شد",
        message=f"درخواست هزینه شما برای کار «{task.title}» تأیید و به کیف پولتان واریز شد.",
        entity_type=NotificationEntityType.EXPENSE_CLAIM,
        entity_id=claim.pk,
        event_key=f"expense-claim:{claim.pk}:approved:executor",
        metadata=_task_metadata(task, recipient=executor, **common),
    )
    employer_notice = create_notification(
        recipient=task.employer_user,
        notification_type=NotificationType.EXPENSE_CLAIM_APPROVED,
        title="هزینه کار تأیید و پرداخت شد",
        message=f"درخواست هزینه مربوط به کار «{task.title}» تأیید شد.",
        entity_type=NotificationEntityType.EXPENSE_CLAIM,
        entity_id=claim.pk,
        event_key=f"expense-claim:{claim.pk}:approved:employer",
        metadata=_task_metadata(task, recipient=task.employer_user, **common),
    )
    return worker_notice, employer_notice


def notify_expense_claim_rejected(claim, *, actor):
    task = claim.task
    executor = claim.executor_profile.user
    resolve_action_notifications(
        entity_type=NotificationEntityType.EXPENSE_CLAIM,
        entity_id=claim.pk,
        recipient=task.employer_user,
    )
    return create_notification(
        recipient=executor,
        actor=actor,
        notification_type=NotificationType.EXPENSE_CLAIM_REJECTED,
        title="درخواست هزینه رد شد",
        message=f"درخواست هزینه شما برای کار «{task.title}» رد شد.",
        entity_type=NotificationEntityType.EXPENSE_CLAIM,
        entity_id=claim.pk,
        event_key=f"expense-claim:{claim.pk}:rejected",
        metadata=_task_metadata(
            task, recipient=executor,
            claim_id=str(claim.pk),
            amount=claim.amount_irr,
            currency_code=claim.currency_code,
            reason=(claim.rejection_reason or "")[:300],
        ),
    )


def _active_role_users(role_code):
    from accounts.models import User, UserRole

    # User.is_active is a Python property, not a database field.
    # Filter by the underlying columns that define that property instead.
    user_ids = UserRole.objects.filter(
        role__code=role_code,
    ).values_list("user_id", flat=True).distinct()
    return User.objects.filter(
        pk__in=user_ids,
        account_status=User.AccountStatus.ACTIVE,
        phone_verified_at__isnull=False,
    )


def notify_dispute_opened(dispute, *, bid, actor):
    task = dispute.task
    if actor.pk == task.employer_user_id:
        recipient = bid.executor_profile.user
    else:
        recipient = task.employer_user
    # Opening a dispute moves the pending delivery decision into the dispute flow.
    resolve_action_notifications(
        entity_type=NotificationEntityType.TASK,
        entity_id=task.pk,
    )
    party_notice = create_notification(
        recipient=recipient,
        actor=actor,
        notification_type=NotificationType.DISPUTE_OPENED,
        title="اختلاف جدید ثبت شد",
        message=f"برای کار «{task.title}» یک پرونده اختلاف ثبت شده است.",
        entity_type=NotificationEntityType.DISPUTE,
        entity_id=dispute.pk,
        event_key=f"dispute:{dispute.pk}:opened:recipient:{recipient.pk}",
        requires_action=True,
        metadata=_task_metadata(
            task, recipient=recipient, bid=bid,
            dispute_id=str(dispute.pk),
            opened_by_user_id=str(actor.pk),
            reason_code=dispute.reason_code,
        ),
    )
    for arbiter in _active_role_users("ARBITER"):
        create_notification(
            recipient=arbiter,
            actor=actor,
            notification_type=NotificationType.DISPUTE_OPENED,
            title="پرونده اختلاف جدید برای بررسی",
            message=f"برای کار «{task.title}» یک پرونده اختلاف ثبت شده است.",
            entity_type=NotificationEntityType.DISPUTE,
            entity_id=dispute.pk,
            event_key=f"dispute:{dispute.pk}:opened:arbiter:{arbiter.pk}",
            requires_action=True,
            metadata=_task_metadata(
                task, recipient=arbiter, bid=bid,
                dispute_id=str(dispute.pk),
                opened_by_user_id=str(actor.pk),
                reason_code=dispute.reason_code,
                recipient_role="ADMIN",
                arbiter_role="ARBITER",
            ),
        )
    return party_notice


def notify_dispute_decided(dispute, *, bid, actor):
    task = dispute.task
    parties = (task.employer_user, bid.executor_profile.user)
    resolve_action_notifications(
        entity_type=NotificationEntityType.DISPUTE,
        entity_id=dispute.pk,
    )
    for recipient in parties:
        create_notification(
            recipient=recipient,
            actor=actor,
            notification_type=NotificationType.DISPUTE_DECIDED,
            title="رأی اختلاف ثبت شد",
            message=f"رأی نهایی پرونده اختلاف مربوط به کار «{task.title}» ثبت شد.",
            entity_type=NotificationEntityType.DISPUTE,
            entity_id=dispute.pk,
            event_key=f"dispute:{dispute.pk}:decided:recipient:{recipient.pk}",
            metadata=_task_metadata(
                task, recipient=recipient, bid=bid,
                dispute_id=str(dispute.pk),
                decision=dispute.decision,
                release_amount=dispute.release_amount,
                refund_amount=dispute.refund_amount,
                currency_code=dispute.currency_code,
                task_status=task.status,
            ),
        )


def notify_worker_verification_submitted(profile, *, actor):
    resolve_action_notifications(
        entity_type=NotificationEntityType.PROFILE,
        entity_id=profile.pk,
    )
    applicant_notice = create_notification(
        recipient=profile.user,
        actor=None,
        notification_type=NotificationType.WORKER_VERIFICATION_SUBMITTED,
        title="درخواست احراز هویت ثبت شد",
        message="درخواست احراز هویت شما برای بررسی ارسال شد.",
        entity_type=NotificationEntityType.PROFILE,
        entity_id=profile.pk,
        event_key=(
            f"worker-verification:{profile.pk}:submitted:"
            f"{profile.application_submitted_at.isoformat()}:applicant"
        ),
        metadata={
            "executor_profile_id": str(profile.pk),
            "verification_status": "PENDING",
            "recipient_role": "EXECUTOR",
        },
    )
    for admin_user in _active_role_users("ADMIN"):
        create_notification(
            recipient=admin_user,
            actor=actor,
            notification_type=NotificationType.WORKER_VERIFICATION_SUBMITTED,
            title="درخواست احراز هویت جدید",
            message=f"درخواست احراز هویت {profile.user.full_name or 'مجری'} برای بررسی ثبت شد.",
            entity_type=NotificationEntityType.PROFILE,
            entity_id=profile.pk,
            event_key=(
                f"worker-verification:{profile.pk}:submitted:"
                f"{profile.application_submitted_at.isoformat()}:admin:{admin_user.pk}"
            ),
            requires_action=True,
            metadata={
                "executor_profile_id": str(profile.pk),
                "verification_status": "PENDING",
                "applicant_user_id": str(profile.user_id),
                "recipient_role": "ADMIN",
            },
        )
    return applicant_notice


def notify_worker_verification_approved(profile, *, actor):
    resolve_action_notifications(
        entity_type=NotificationEntityType.PROFILE,
        entity_id=profile.pk,
    )
    return create_notification(
        recipient=profile.user,
        actor=actor,
        notification_type=NotificationType.WORKER_VERIFICATION_APPROVED,
        title="احراز هویت شما تأیید شد",
        message="پروفایل مجری شما تأیید شده و می‌توانید از امکانات مجری استفاده کنید.",
        entity_type=NotificationEntityType.PROFILE,
        entity_id=profile.pk,
        event_key=(
            f"worker-verification:{profile.pk}:approved:"
            f"{profile.reviewed_at.isoformat()}"
        ),
        metadata={
            "executor_profile_id": str(profile.pk),
            "verification_status": "APPROVED",
            "recipient_role": "EXECUTOR",
        },
    )


def notify_worker_verification_rejected(profile, *, actor):
    resolve_action_notifications(
        entity_type=NotificationEntityType.PROFILE,
        entity_id=profile.pk,
    )
    reason = (profile.rejection_reason or "").strip()
    return create_notification(
        recipient=profile.user,
        actor=actor,
        notification_type=NotificationType.WORKER_VERIFICATION_REJECTED,
        title="درخواست احراز هویت تأیید نشد",
        message=(
            f"درخواست احراز هویت شما تأیید نشد. دلیل: {reason[:300]}"
            if reason else "درخواست احراز هویت شما تأیید نشد. برای اطلاعات بیشتر وضعیت پروفایل را بررسی کنید."
        ),
        entity_type=NotificationEntityType.PROFILE,
        entity_id=profile.pk,
        event_key=(
            f"worker-verification:{profile.pk}:rejected:"
            f"{profile.reviewed_at.isoformat()}"
        ),
        requires_action=True,
        metadata={
            "executor_profile_id": str(profile.pk),
            "verification_status": "REJECTED",
            "reason": reason[:300],
            "recipient_role": "EXECUTOR",
        },
    )


def notify_rating_received(*, recipient, reviewer, rating):
    task = rating.task
    comment = (rating.comment or "").strip()
    return create_notification(
        recipient=recipient,
        actor=reviewer,
        notification_type=NotificationType.RATING_RECEIVED,
        title="امتیاز و نظر جدید دریافت کردید",
        message=f"برای همکاری در «{task.title}» امتیاز جدیدی ثبت شده است.",
        entity_type=NotificationEntityType.RATING,
        entity_id=rating.pk,
        event_key=f"rating:{rating.pk}:received",
        metadata=_task_metadata(
            task, recipient=recipient,
            rating_id=str(rating.pk),
            score=rating.score,
            comment=comment[:500],
            reviewer_role=rating.reviewer_role,
        ),
    )


def notify_wallet_transaction(transaction, *, actor=None):
    """Notify the wallet owner about one immutable, posted ledger entry."""
    wallet = transaction.wallet
    recipient = wallet.user
    task = getattr(transaction, "task", None) if transaction.task_id else None
    kind = str(transaction.transaction_type)
    titles = {
        "DEPOSIT": "کیف پول شما شارژ شد",
        "ESCROW_RESERVATION": "وجه کار به امانت گذاشته شد",
        "ESCROW_RELEASE": "وجه از امانت آزاد شد",
        "ESCROW_REFUND": "وجه به کیف پول شما بازگشت",
        "TASK_EARNINGS": "درآمد کار به کیف پول شما واریز شد",
        "PLATFORM_FEE": "کارمزد کار ثبت شد",
        "EXPENSE_REIMBURSEMENT": "تراکنش بازپرداخت هزینه ثبت شد",
        "ARBITRATION_RELEASE": "وجه پس از داوری آزاد شد",
        "ARBITRATION_AWARD": "مبلغ رأی داوری به کیف پول شما واریز شد",
        "ARBITRATION_REFUND": "وجه پس از داوری بازگشت",
    }
    title = titles.get(kind, "تراکنش جدید کیف پول")
    amount_text = f"{transaction.amount:,} {transaction.currency_code}"
    message = f"تراکنش {amount_text} در کیف پول شما ثبت شد."
    metadata = {
        "transaction_id": str(transaction.pk),
        "transaction_type": kind,
        "direction": transaction.direction,
        "amount": transaction.amount,
        "currency_code": transaction.currency_code,
        "available_balance_delta": transaction.available_balance_delta,
        "reserved_balance_delta": transaction.reserved_balance_delta,
        "escrow_reservation_id": (
            str(transaction.escrow_reservation_id)
            if transaction.escrow_reservation_id else None
        ),
        "recipient_role": _recipient_role(
            recipient=recipient, task=task,
        ) if task else _recipient_role(recipient=recipient),
    }
    if task is not None:
        metadata.update({
            "task_id": str(task.pk),
            "task_title": task.title,
        })
    return create_notification(
        recipient=recipient,
        actor=actor,
        notification_type=NotificationType.WALLET_TRANSACTION,
        title=title,
        message=message,
        entity_type=NotificationEntityType.WALLET_TRANSACTION,
        entity_id=transaction.pk,
        event_key=f"wallet-transaction:{transaction.pk}",
        metadata=metadata,
        notify_actor=True,
    )
