"""Integration tests for AT-01 task creation and AI fallback."""

from unittest.mock import patch

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import Role
from ai.adapters.base import TaskAnalysisResult
from ai.adapters.mock import MockAIAdapter
from tasks.choices import TaskStatus
from tasks.models import Task

from tests.test_tasks_api import APITestDataMixin


class AITaskCreationTests(APITestDataMixin, APITestCase):

    def setUp(self):
        self.employer_role = Role.objects.get_or_create(
            code="EMPLOYER",
            defaults={"name": "Employer"},
        )[0]

        self.employer = self.make_employer()
        self.category = self.make_category()

        self.client.force_authenticate(user=self.employer)

        self.url = reverse("task-list-create")

        patcher = patch("ai.services.task_consistency.get_ai_adapter")

        self.mock_factory = patcher.start()
        self.addCleanup(patcher.stop)

        self.mock_factory.return_value = MockAIAdapter()

    def test_consistent_task_is_created_as_draft(self):
        response = self.client.post(
            self.url,
            self.valid_task_payload(),
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
            response.data,
        )

        task = Task.objects.get()

        self.assertEqual(task.status, TaskStatus.DRAFT)
        self.assertEqual(task.employer_user, self.employer)

        analysis = response.data["ai_consistency"]

        self.assertEqual(analysis["status"], "consistent")
        self.assertTrue(analysis["ai_available"])
        self.assertFalse(analysis["needs_review"])

        self.mock_factory.assert_called_once_with()

    def test_inconsistent_task_is_flagged_but_created(self):
        self.mock_factory.return_value = MockAIAdapter(
            result=TaskAnalysisResult(
                title_description_consistent=False,
                duration_is_reasonable=True,
                suggested_duration_minutes=90,
                reason="Simulated title-description mismatch.",
            )
        )

        response = self.client.post(
            self.url,
            self.valid_task_payload(),
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
            response.data,
        )

        self.assertEqual(Task.objects.count(), 1)

        analysis = response.data["ai_consistency"]

        self.assertEqual(analysis["status"], "needs_review")
        self.assertTrue(analysis["needs_review"])
        self.assertTrue(analysis["is_advisory"])

    def test_suggested_duration_does_not_modify_saved_task(self):
        self.mock_factory.return_value = MockAIAdapter(
            result=TaskAnalysisResult(
                title_description_consistent=True,
                duration_is_reasonable=False,
                suggested_duration_minutes=120,
                reason="Simulated unreasonable duration.",
            )
        )

        payload = self.valid_task_payload()
        payload["estimated_duration_minutes"] = 5

        response = self.client.post(
            self.url,
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
            response.data,
        )

        task = Task.objects.get()

        self.assertEqual(task.estimated_duration_minutes, 5)

        analysis = response.data["ai_consistency"]

        self.assertTrue(analysis["needs_review"])

        self.assertEqual(
            analysis["suggested_duration_minutes"],
            120,
        )

    def test_ai_outage_does_not_prevent_task_creation(self):
        self.mock_factory.return_value = MockAIAdapter(should_fail=True)

        response = self.client.post(
            self.url,
            self.valid_task_payload(),
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
            response.data,
        )

        self.assertEqual(Task.objects.count(), 1)

        analysis = response.data["ai_consistency"]

        self.assertEqual(analysis["status"], "unavailable")
        self.assertFalse(analysis["ai_available"])
        self.assertIsNone(analysis["duration_is_reasonable"])
        self.assertIsNone(analysis["reason"])

    def test_invalid_duration_is_rejected_without_ai_call(self):
        for duration in (0, 301):
            with self.subTest(duration=duration):
                payload = self.valid_task_payload()
                payload["estimated_duration_minutes"] = duration

                response = self.client.post(
                    self.url,
                    payload,
                    format="json",
                )

                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                    response.data,
                )

        self.assertEqual(Task.objects.count(), 0)
        self.mock_factory.assert_not_called()

    def test_valid_duration_boundaries_are_accepted(self):
        for duration in (1, 300):
            with self.subTest(duration=duration):
                payload = self.valid_task_payload()
                payload["estimated_duration_minutes"] = duration

                response = self.client.post(
                    self.url,
                    payload,
                    format="json",
                )

                self.assertEqual(
                    response.status_code,
                    status.HTTP_201_CREATED,
                    response.data,
                )

        self.assertEqual(Task.objects.count(), 2)

    def test_anonymous_user_cannot_trigger_ai_analysis(self):
        self.client.force_authenticate(user=None)

        response = self.client.post(
            self.url,
            self.valid_task_payload(),
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        self.mock_factory.assert_not_called()
        self.assertEqual(Task.objects.count(), 0)

    def test_non_employer_cannot_trigger_ai_analysis(self):
        user = self.make_user("09120000002")

        self.client.force_authenticate(user=user)

        response = self.client.post(
            self.url,
            self.valid_task_payload(),
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.mock_factory.assert_not_called()
        self.assertEqual(Task.objects.count(), 0)


class AITaskPublicationTests(APITestDataMixin, APITestCase):

    def setUp(self):
        self.employer_role = Role.objects.get_or_create(
            code="EMPLOYER",
            defaults={"name": "Employer"},
        )[0]

        self.employer = self.make_employer()
        self.category = self.make_category()

        self.client.force_authenticate(user=self.employer)

        patcher = patch("ai.services.task_consistency.get_ai_adapter")

        self.mock_factory = patcher.start()
        self.addCleanup(patcher.stop)

        self.mock_factory.return_value = MockAIAdapter()

        response = self.client.post(
            reverse("task-list-create"),
            self.valid_task_payload(),
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
            response.data,
        )

        self.task = Task.objects.get()

        self.url = reverse(
            "task-publish",
            kwargs={"task_id": self.task.pk},
        )

        self.mock_factory.reset_mock()

    def test_consistent_task_can_be_published(self):
        response = self.client.post(
            self.url,
            {},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        self.task.refresh_from_db()

        self.assertEqual(
            self.task.status,
            TaskStatus.OPEN,
        )

        self.assertEqual(
            response.data["ai_consistency"]["status"],
            "consistent",
        )

        self.mock_factory.assert_called_once_with()

    def test_inconsistent_task_returns_advisory_warning(self):
        self.mock_factory.return_value = MockAIAdapter(
            result=TaskAnalysisResult(
                title_description_consistent=False,
                duration_is_reasonable=True,
                suggested_duration_minutes=90,
                reason="Simulated inconsistency.",
            )
        )

        response = self.client.post(
            self.url,
            {},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        self.task.refresh_from_db()

        self.assertEqual(
            self.task.status,
            TaskStatus.OPEN,
        )

        analysis = response.data["ai_consistency"]

        self.assertEqual(
            analysis["status"],
            "needs_review",
        )

        self.assertTrue(analysis["is_advisory"])

    def test_ai_outage_does_not_prevent_publication(self):
        self.mock_factory.return_value = MockAIAdapter(should_fail=True)

        response = self.client.post(
            self.url,
            {},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        self.task.refresh_from_db()

        self.assertEqual(
            self.task.status,
            TaskStatus.OPEN,
        )

        analysis = response.data["ai_consistency"]

        self.assertEqual(
            analysis["status"],
            "unavailable",
        )

        self.assertFalse(analysis["ai_available"])

    def test_another_employer_cannot_trigger_ai_analysis(self):
        other_employer = self.make_employer("09120000002")

        self.client.force_authenticate(user=other_employer)

        response = self.client.post(
            self.url,
            {},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        self.mock_factory.assert_not_called()

        self.task.refresh_from_db()

        self.assertEqual(
            self.task.status,
            TaskStatus.DRAFT,
        )

    def test_repeated_publication_does_not_call_ai(self):
        first_response = self.client.post(
            self.url,
            {},
            format="json",
        )

        self.assertEqual(
            first_response.status_code,
            status.HTTP_200_OK,
        )

        self.mock_factory.reset_mock()

        second_response = self.client.post(
            self.url,
            {},
            format="json",
        )

        self.assertEqual(
            second_response.status_code,
            status.HTTP_409_CONFLICT,
        )

        self.mock_factory.assert_not_called()

    def test_ai_suggestion_does_not_modify_duration(self):
        original_duration = self.task.estimated_duration_minutes

        self.mock_factory.return_value = MockAIAdapter(
            result=TaskAnalysisResult(
                title_description_consistent=True,
                duration_is_reasonable=False,
                suggested_duration_minutes=180,
                reason="Simulated duration mismatch.",
            )
        )

        response = self.client.post(
            self.url,
            {},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        self.task.refresh_from_db()

        self.assertEqual(
            self.task.estimated_duration_minutes,
            original_duration,
        )

        self.assertEqual(
            response.data["ai_consistency"]["suggested_duration_minutes"],
            180,
        )
