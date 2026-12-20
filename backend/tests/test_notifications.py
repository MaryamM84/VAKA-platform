from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

from django.core.management import call_command
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import ExecutorProfile, Role, User, UserRole
from notifications.models import Notification, NotificationEntityType, NotificationType
from notifications.services import (
    create_notification,
    notify_dispute_opened,
    notify_worker_verification_submitted,
)
from offers.models import Bid, BidStatus
from offers.services import submit_bid
from tasks.choices import TaskStatus
from tasks.models import Task, TaskCategory


class NotificationAPITests(APITestCase):
    password = "Notification-Test-Password-123!"

    def setUp(self):
        now = timezone.now()
        self.recipient = User.objects.create_user(
            phone="09120000991",
            full_name="Notification Recipient",
            password=self.password,
            phone_verified_at=now,
        )
        self.actor = User.objects.create_user(
            phone="09120000992",
            full_name="Notification Actor",
            password=self.password,
            phone_verified_at=now,
        )
        self.other_user = User.objects.create_user(
            phone="09120000993",
            full_name="Other User",
            password=self.password,
            phone_verified_at=now,
        )
        self.notification = Notification.objects.create(
            recipient_user=self.recipient,
            actor_user=self.actor,
            notification_type=NotificationType.TASK_SUBMITTED,
            title="در انتظار تأیید",
            message="گزارش پایان مأموریت ثبت شد.",
            requires_action=True,
            entity_type=NotificationEntityType.TASK,
            entity_id="task-1",
            metadata={
                "task_id": "task-1",
                "task_title": "ارسال بسته",
                "recipient_role": "EMPLOYER",
            },
            event_key="delivery:task-1:submitted",
        )
        self.client.force_authenticate(user=self.recipient)

    def test_list_matches_frontend_contract_and_counts_unread_independently(self):
        Notification.objects.create(
            recipient_user=self.recipient,
            notification_type=NotificationType.SYSTEM,
            title="Read notice",
            message="Already read.",
            is_read=True,
            read_at=timezone.now(),
            entity_type=NotificationEntityType.SYSTEM,
        )
        Notification.objects.create(
            recipient_user=self.recipient,
            notification_type=NotificationType.BID_RECEIVED,
            title="Another bid",
            message="A bid arrived.",
            entity_type=NotificationEntityType.BID,
            entity_id="bid-1",
        )
        response = self.client.get(
            "/api/notifications/?page=1&page_size=1&is_read=false&type=TASK_SUBMITTED",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["unread_count"], 2)
        self.assertEqual(len(response.data["results"]), 1)

        item = response.data["results"][0]
        self.assertEqual(item["notification_id"], str(self.notification.pk))
        self.assertEqual(item["type"], NotificationType.TASK_SUBMITTED)
        self.assertTrue(item["requires_action"])
        self.assertEqual(item["entity_type"], "TASK")
        self.assertEqual(item["entity_id"], "task-1")
        self.assertEqual(item["metadata"]["recipient_role"], "EMPLOYER")
        self.assertIn("created_at", item)
        self.assertIsNone(item["read_at"])

    def test_list_without_is_read_returns_both_read_states(self):
        Notification.objects.create(
            recipient_user=self.recipient,
            notification_type=NotificationType.SYSTEM,
            title="Read",
            message="Read notice.",
            is_read=True,
            read_at=timezone.now(),
        )
        response = self.client.get("/api/notifications/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 2)

    def test_invalid_is_read_and_type_filters_are_rejected(self):
        invalid_read = self.client.get("/api/notifications/?is_read=sometimes")
        invalid_type = self.client.get("/api/notifications/?type=UNKNOWN")
        self.assertEqual(invalid_read.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(invalid_type.status_code, status.HTTP_400_BAD_REQUEST)

    def test_unread_count_is_scoped_to_authenticated_user(self):
        Notification.objects.create(
            recipient_user=self.other_user,
            notification_type=NotificationType.SYSTEM,
            title="Private",
            message="Other user notification.",
        )
        response = self.client.get("/api/notifications/unread-count/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, {"unread_count": 1})

    def test_mark_one_notification_read_is_idempotent_and_preserves_action(self):
        url = f"/api/notifications/{self.notification.pk}/read/"
        first = self.client.patch(url, {}, format="json")
        self.assertEqual(first.status_code, status.HTTP_200_OK, first.data)
        self.assertTrue(first.data["is_read"])
        self.assertEqual(first.data["unread_count"], 0)

        self.notification.refresh_from_db()
        first_read_at = self.notification.read_at
        self.assertIsNotNone(first_read_at)
        self.assertTrue(self.notification.requires_action)

        second = self.client.patch(url, {}, format="json")
        self.assertEqual(second.status_code, status.HTTP_200_OK)
        self.notification.refresh_from_db()
        self.assertEqual(self.notification.read_at, first_read_at)
        self.assertTrue(self.notification.requires_action)

    def test_user_cannot_read_another_users_notification(self):
        self.client.force_authenticate(user=self.other_user)
        response = self.client.patch(
            f"/api/notifications/{self.notification.pk}/read/",
            {},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_read_all_updates_every_unread_notification_and_returns_zero_count(self):
        Notification.objects.create(
            recipient_user=self.recipient,
            notification_type=NotificationType.SYSTEM,
            title="Second",
            message="Second unread notice.",
        )
        Notification.objects.create(
            recipient_user=self.other_user,
            notification_type=NotificationType.SYSTEM,
            title="Private",
            message="Must not be changed.",
        )
        response = self.client.post("/api/notifications/read-all/", {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["updated_count"], 2)
        self.assertEqual(response.data["unread_count"], 0)
        self.assertEqual(
            Notification.objects.filter(
                recipient_user=self.recipient, is_read=False,
            ).count(),
            0,
        )
        self.assertEqual(
            Notification.objects.filter(
                recipient_user=self.other_user, is_read=False,
            ).count(),
            1,
        )

    def test_unauthenticated_requests_are_rejected(self):
        self.client.force_authenticate(user=None)
        for method, url in (
            ("get", "/api/notifications/"),
            ("get", "/api/notifications/unread-count/"),
            ("patch", f"/api/notifications/{self.notification.pk}/read/"),
            ("post", "/api/notifications/read-all/"),
        ):
            response = getattr(self.client, method)(url, {}, format="json") if method != "get" else self.client.get(url)
            self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_resolving_business_action_does_not_mark_notification_as_read(self):
        from notifications.services import resolve_action_notifications

        updated = resolve_action_notifications(
            entity_type=NotificationEntityType.TASK,
            entity_id="task-1",
            recipient=self.recipient,
        )
        self.assertEqual(updated, 1)
        self.notification.refresh_from_db()
        self.assertFalse(self.notification.requires_action)
        self.assertFalse(self.notification.is_read)
        self.assertIsNone(self.notification.read_at)

    def test_event_key_prevents_duplicate_notifications_per_recipient(self):
        first = create_notification(
            recipient=self.recipient,
            notification_type=NotificationType.SYSTEM,
            title="System",
            message="One business event.",
            event_key="system:stable-event",
        )
        second = create_notification(
            recipient=self.recipient,
            notification_type=NotificationType.SYSTEM,
            title="Duplicate",
            message="Must not create a duplicate.",
            event_key="system:stable-event",
        )
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(
            Notification.objects.filter(
                recipient_user=self.recipient,
                event_key="system:stable-event",
            ).count(),
            1,
        )


class NotificationEventIntegrationTests(APITestCase):
    password = "Notification-Integration-Password-123!"

    def test_bid_submission_creates_one_actionable_notification_for_employer(self):
        now = timezone.now()
        employer = User.objects.create_user(
            phone="09120001001", full_name="Task Employer",
            password=self.password, phone_verified_at=now,
        )
        executor = User.objects.create_user(
            phone="09120001002", full_name="Task Executor",
            password=self.password, phone_verified_at=now,
        )
        executor_role, _ = Role.objects.get_or_create(
            code="EXECUTOR", defaults={"name": "Executor"},
        )
        UserRole.objects.get_or_create(user=executor, role=executor_role)
        profile = ExecutorProfile.objects.create(
            user=executor,
            verification_status=ExecutorProfile.VerificationStatus.APPROVED,
            profile_status="ACTIVE",
            approved_at=now,
        )
        category = TaskCategory.objects.create(
            name="Notification integration category",
            description="Notification integration test",
            is_active=True,
        )
        task = Task.objects.create(
            employer_user=employer,
            category=category,
            title="Notification integration task",
            description="A task used to test bid notifications.",
            status=TaskStatus.OPEN,
            estimated_duration_minutes=60,
            wage_budget_amount=1_000_000,
            currency_code="IRR",
            receipt_required=False,
            execution_window_start_at=now + timedelta(hours=2),
            execution_window_end_at=now + timedelta(hours=4),
            proposal_deadline_at=now + timedelta(days=1),
            delivery_criteria="Complete the requested work.",
            published_at=now,
        )

        bid = submit_bid(
            user=executor,
            task=task,
            proposed_wage_amount=900_000,
            proposed_duration_minutes=60,
            message="I can complete this work.",
        )

        notice = Notification.objects.get(
            recipient_user=employer,
            event_key=f"bid:{bid.pk}:received",
        )
        self.assertEqual(notice.notification_type, NotificationType.BID_RECEIVED)
        self.assertTrue(notice.requires_action)
        self.assertEqual(notice.entity_type, NotificationEntityType.BID)
        self.assertEqual(notice.entity_id, str(bid.pk))
        self.assertEqual(notice.metadata["task_id"], str(task.pk))
        self.assertEqual(notice.metadata["recipient_role"], "EMPLOYER")


class NotificationReminderCommandTests(APITestCase):
    def test_reminder_command_notifies_both_parties_once(self):
        now = timezone.now()
        employer = User.objects.create_user(
            phone="09120002001", full_name="Reminder Employer",
            phone_verified_at=now,
        )
        executor = User.objects.create_user(
            phone="09120002002", full_name="Reminder Executor",
            phone_verified_at=now,
        )
        profile = ExecutorProfile.objects.create(
            user=executor,
            verification_status=ExecutorProfile.VerificationStatus.APPROVED,
            profile_status="ACTIVE",
        )
        category = TaskCategory.objects.create(name="Reminder task category")
        task = Task.objects.create(
            employer_user=employer,
            category=category,
            title="Upcoming assigned task",
            description="Reminder test task.",
            status=TaskStatus.ASSIGNED,
            estimated_duration_minutes=60,
            wage_budget_amount=500_000,
            currency_code="IRR",
            execution_window_start_at=now + timedelta(hours=12),
            execution_window_end_at=now + timedelta(hours=14),
            proposal_deadline_at=now - timedelta(hours=1),
            delivery_criteria="Complete the task.",
            published_at=now - timedelta(days=1),
        )
        bid = Bid.objects.create(
            task=task,
            executor_profile=profile,
            proposed_wage_amount=400_000,
            proposed_duration_minutes=60,
            message="Assigned executor.",
            status=BidStatus.ACCEPTED,
        )

        call_command("send_task_reminders")
        call_command("send_task_reminders")

        reminders = Notification.objects.filter(
            notification_type=NotificationType.TASK_REMINDER,
            entity_id=str(task.pk),
        )
        self.assertEqual(reminders.count(), 2)
        self.assertSetEqual(
            set(reminders.values_list("recipient_user_id", flat=True)),
            {employer.pk, executor.pk},
        )


class NotificationAdminEventTests(APITestCase):
    def test_active_role_users_excludes_suspended_and_unverified_accounts(self):
        from notifications.services import _active_role_users

        now = timezone.now()
        active_admin = User.objects.create_user(
            phone="09120003010",
            full_name="Active Admin",
            phone_verified_at=now,
        )
        unverified_admin = User.objects.create_user(
            phone="09120003011",
            full_name="Unverified Admin",
        )
        suspended_admin = User.objects.create_user(
            phone="09120003012",
            full_name="Suspended Admin",
            phone_verified_at=now,
            account_status=User.AccountStatus.SUSPENDED,
        )
        admin_role, _ = Role.objects.get_or_create(
            code="ADMIN", defaults={"name": "Administrator"},
        )
        for user in (active_admin, unverified_admin, suspended_admin):
            UserRole.objects.get_or_create(user=user, role=admin_role)

        active_ids = set(
            _active_role_users("ADMIN").values_list("pk", flat=True)
        )
        self.assertSetEqual(active_ids, {active_admin.pk})

    def test_worker_verification_submission_notifies_applicant_and_admin(self):
        now = timezone.now()
        applicant = User.objects.create_user(
            phone="09120003001", full_name="Verification Applicant",
            phone_verified_at=now,
        )
        admin_user = User.objects.create_user(
            phone="09120003002", full_name="Verification Admin",
            phone_verified_at=now,
        )
        admin_role, _ = Role.objects.get_or_create(
            code="ADMIN", defaults={"name": "Administrator"},
        )
        UserRole.objects.get_or_create(user=admin_user, role=admin_role)
        profile = ExecutorProfile.objects.create(
            user=applicant,
            verification_status=ExecutorProfile.VerificationStatus.PENDING,
            profile_status="INACTIVE",
            application_submitted_at=now,
        )

        notify_worker_verification_submitted(profile, actor=applicant)

        applicant_notice = Notification.objects.get(
            recipient_user=applicant,
            notification_type=NotificationType.WORKER_VERIFICATION_SUBMITTED,
        )
        admin_notice = Notification.objects.get(
            recipient_user=admin_user,
            notification_type=NotificationType.WORKER_VERIFICATION_SUBMITTED,
        )
        self.assertFalse(applicant_notice.requires_action)
        self.assertTrue(admin_notice.requires_action)
        self.assertEqual(applicant_notice.metadata["recipient_role"], "EXECUTOR")
        self.assertEqual(admin_notice.metadata["recipient_role"], "ADMIN")
        self.assertEqual(
            admin_notice.metadata["executor_profile_id"],
            str(profile.pk),
        )

    def test_dispute_open_notifies_the_other_party_and_active_arbiter(self):
        now = timezone.now()
        employer = User.objects.create_user(
            phone="09120004001", full_name="Dispute Employer",
            phone_verified_at=now,
        )
        executor = User.objects.create_user(
            phone="09120004002", full_name="Dispute Executor",
            phone_verified_at=now,
        )
        arbiter = User.objects.create_user(
            phone="09120004003", full_name="Dispute Arbiter",
            phone_verified_at=now,
        )
        arbiter_role, _ = Role.objects.get_or_create(
            code="ARBITER", defaults={"name": "Platform Arbiter"},
        )
        UserRole.objects.get_or_create(user=arbiter, role=arbiter_role)
        profile = ExecutorProfile.objects.create(
            user=executor,
            verification_status=ExecutorProfile.VerificationStatus.APPROVED,
            profile_status="ACTIVE",
        )
        category = TaskCategory.objects.create(name="Dispute notification category")
        task = Task.objects.create(
            employer_user=employer,
            category=category,
            title="Dispute notification task",
            description="A task used to test dispute notifications.",
            status=TaskStatus.SUBMITTED,
            estimated_duration_minutes=60,
            wage_budget_amount=500_000,
            currency_code="IRR",
            execution_window_start_at=now - timedelta(hours=1),
            execution_window_end_at=now + timedelta(hours=1),
            proposal_deadline_at=now - timedelta(days=1),
            delivery_criteria="Complete the work.",
        )
        bid = Bid.objects.create(
            task=task,
            executor_profile=profile,
            proposed_wage_amount=400_000,
            proposed_duration_minutes=60,
            message="Accepted work.",
            status=BidStatus.ACCEPTED,
        )
        dispute = SimpleNamespace(
            pk=uuid4(),
            task=task,
            reason_code="QUALITY",
        )

        notify_dispute_opened(dispute, bid=bid, actor=employer)

        party_notice = Notification.objects.get(
            recipient_user=executor,
            notification_type=NotificationType.DISPUTE_OPENED,
            entity_id=str(dispute.pk),
        )
        arbiter_notice = Notification.objects.get(
            recipient_user=arbiter,
            notification_type=NotificationType.DISPUTE_OPENED,
            entity_id=str(dispute.pk),
        )
        self.assertTrue(party_notice.requires_action)
        self.assertTrue(arbiter_notice.requires_action)
        self.assertEqual(party_notice.metadata["recipient_role"], "EXECUTOR")
        self.assertEqual(arbiter_notice.metadata["recipient_role"], "ADMIN")
        self.assertEqual(arbiter_notice.metadata["arbiter_role"], "ARBITER")
