from datetime import timedelta

from django.contrib import admin
from django.contrib.messages.storage.fallback import FallbackStorage
from django.db import IntegrityError, transaction
from django.test import RequestFactory
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import ExecutorProfile, Role, User, UserRole
from reviews.admin import RatingAdmin
from reviews.models import Rating, RatingReviewerRole
from tasks.choices import TaskStatus
from tasks.models import Task, TaskCategory


class TaskRatingAPITests(APITestCase):
    def setUp(self):
        now = timezone.now()
        self.employer = User.objects.create_user(
            phone="09121110001",
            full_name="Rating Employer",
            password="Strong-test-password-123!",
            phone_verified_at=now,
        )
        self.executor = User.objects.create_user(
            phone="09121110002",
            full_name="Rating Executor",
            password="Strong-test-password-123!",
            phone_verified_at=now,
        )
        self.other_user = User.objects.create_user(
            phone="09121110003",
            full_name="Unrelated User",
            password="Strong-test-password-123!",
            phone_verified_at=now,
        )
        self.profile = ExecutorProfile.objects.create(
            user=self.executor,
            verification_status=ExecutorProfile.VerificationStatus.APPROVED,
            profile_status="ACTIVE",
            approved_at=now,
        )
        self.category = TaskCategory.objects.create(name="Rating test category")
        self.task = self.make_task(
            employer=self.employer,
            status=TaskStatus.COMPLETED,
        )
        from offers.models import Bid, BidStatus

        self.bid = Bid.objects.create(
            task=self.task,
            executor_profile=self.profile,
            proposed_wage_amount=100000,
            proposed_duration_minutes=60,
            message="Completed task bid",
            status=BidStatus.ACCEPTED,
        )
        self.client.force_authenticate(user=self.employer)

    def make_task(self, *, employer, status):
        now = timezone.now()
        return Task.objects.create(
            employer_user=employer,
            category=self.category,
            title="Completed rating task",
            description="A task used by rating API tests.",
            status=status,
            estimated_duration_minutes=60,
            wage_budget_amount=100000,
            execution_window_start_at=now + timedelta(days=1),
            execution_window_end_at=now + timedelta(days=2),
            proposal_deadline_at=now + timedelta(hours=12),
            delivery_criteria="Complete the task.",
            published_at=now,
        )

    def rating_url(self):
        return f"/api/tasks/{self.task.pk}/ratings/"

    def eligibility_url(self):
        return f"/api/tasks/{self.task.pk}/rating-eligibility/"

    def test_employer_can_rate_accepted_executor_after_completion(self):
        response = self.client.post(
            self.rating_url(),
            {"score": 5, "comment": "Excellent work."},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["score"], 5)
        self.assertEqual(response.data["comment"], "Excellent work.")
        self.assertEqual(response.data["reviewer_role"], RatingReviewerRole.EMPLOYER)
        self.assertEqual(response.data["reviewer"]["user_id"], str(self.employer.pk))
        self.assertEqual(response.data["reviewee"]["user_id"], str(self.executor.pk))
        self.assertEqual(Rating.objects.filter(task=self.task).count(), 1)

        from notifications.models import Notification, NotificationType
        notice = Notification.objects.get(
            recipient_user=self.executor,
            notification_type=NotificationType.RATING_RECEIVED,
            entity_id=str(response.data["rating_id"]),
        )
        self.assertEqual(notice.metadata["task_id"], str(self.task.pk))
        self.assertEqual(notice.metadata["score"], 5)
        self.assertEqual(notice.metadata["comment"], "Excellent work.")

    def test_executor_can_rate_employer_independently(self):
        self.client.force_authenticate(user=self.executor)
        response = self.client.post(
            self.rating_url(),
            {"score": 4},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["reviewer_role"], RatingReviewerRole.EXECUTOR)
        self.assertEqual(response.data["reviewer"]["user_id"], str(self.executor.pk))
        self.assertEqual(response.data["reviewee"]["user_id"], str(self.employer.pk))
        self.assertEqual(response.data["comment"], "")

    def test_same_side_cannot_submit_more_than_one_rating_for_task(self):
        first = self.client.post(
            self.rating_url(),
            {"score": 5},
            format="json",
        )
        second = self.client.post(
            self.rating_url(),
            {"score": 3},
            format="json",
        )

        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(Rating.objects.filter(task=self.task).count(), 1)

    def test_database_unique_constraint_enforces_one_rating_per_role_per_task(self):
        Rating.objects.create(
            task=self.task,
            reviewer=self.employer,
            reviewee=self.executor,
            reviewer_role=RatingReviewerRole.EMPLOYER,
            score=5,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Rating.objects.create(
                    task=self.task,
                    reviewer=self.employer,
                    reviewee=self.executor,
                    reviewer_role=RatingReviewerRole.EMPLOYER,
                    score=4,
                )

    def test_rating_is_rejected_before_task_completion(self):
        self.task.status = TaskStatus.IN_PROGRESS
        self.task.save(update_fields=["status"])

        response = self.client.post(
            self.rating_url(),
            {"score": 5},
            format="json",
        )
        eligibility = self.client.get(self.eligibility_url())

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(eligibility.status_code, status.HTTP_200_OK)
        self.assertFalse(eligibility.data["can_rate"])
        self.assertEqual(eligibility.data["reason"], "TASK_NOT_COMPLETED")
        self.assertFalse(Rating.objects.filter(task=self.task).exists())

    def test_unrelated_user_cannot_rate_or_check_eligibility(self):
        self.client.force_authenticate(user=self.other_user)

        create_response = self.client.post(
            self.rating_url(),
            {"score": 5},
            format="json",
        )
        eligibility_response = self.client.get(self.eligibility_url())

        self.assertEqual(create_response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(eligibility_response.status_code, status.HTTP_403_FORBIDDEN)

    def test_invalid_score_and_unexpected_fields_are_rejected(self):
        invalid_score = self.client.post(
            self.rating_url(),
            {"score": 6},
            format="json",
        )
        unexpected = self.client.post(
            self.rating_url(),
            {"score": 5, "reviewee_id": str(self.other_user.pk)},
            format="json",
        )

        self.assertEqual(invalid_score.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(unexpected.status_code, status.HTTP_400_BAD_REQUEST)

    def test_eligibility_endpoint_reports_can_rate_and_already_rated(self):
        eligible = self.client.get(self.eligibility_url())
        self.assertEqual(eligible.status_code, status.HTTP_200_OK)
        self.assertTrue(eligible.data["can_rate"])
        self.assertEqual(eligible.data["reviewer_role"], RatingReviewerRole.EMPLOYER)
        self.assertEqual(
            eligible.data["target_user"]["user_id"],
            str(self.executor.pk),
        )

        self.client.post(self.rating_url(), {"score": 5}, format="json")
        already_rated = self.client.get(self.eligibility_url())

        self.assertEqual(already_rated.status_code, status.HTTP_200_OK)
        self.assertFalse(already_rated.data["can_rate"])
        self.assertEqual(already_rated.data["reason"], "ALREADY_RATED")
        self.assertEqual(already_rated.data["existing_rating"]["score"], 5)

    def test_public_user_reviews_return_summary_and_reviewer_details(self):
        self.client.post(
            self.rating_url(),
            {"score": 5, "comment": "Very reliable."},
            format="json",
        )
        self.client.force_authenticate(user=None)

        response = self.client.get(f"/api/users/{self.executor.pk}/reviews/")

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["average_rating"], 5.0)
        self.assertEqual(response.data["rating_count"], 1)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["comment"], "Very reliable.")
        self.assertEqual(
            response.data["results"][0]["reviewer"]["full_name"],
            self.employer.full_name,
        )

    def test_hidden_reviews_are_excluded_from_public_list_and_aggregates(self):
        rating = Rating.objects.create(
            task=self.task,
            reviewer=self.employer,
            reviewee=self.executor,
            reviewer_role=RatingReviewerRole.EMPLOYER,
            score=2,
            comment="Hidden feedback",
            is_visible=False,
        )

        response = self.client.get(f"/api/users/{self.executor.pk}/reviews/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 0)
        self.assertEqual(response.data["average_rating"], 0.0)
        self.assertEqual(response.data["rating_count"], 0)
        self.assertEqual(response.data["results"], [])

    def test_user_profile_exposes_real_rating_aggregates(self):
        Rating.objects.create(
            task=self.task,
            reviewer=self.employer,
            reviewee=self.executor,
            reviewer_role=RatingReviewerRole.EMPLOYER,
            score=4,
        )

        response = self.client.get(f"/api/profiles/{self.profile.pk}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["average_rating"], 4.0)
        self.assertEqual(response.data["rating_count"], 1)

    def test_ratings_are_immutable_after_submission(self):
        rating = Rating.objects.create(
            task=self.task,
            reviewer=self.employer,
            reviewee=self.executor,
            reviewer_role=RatingReviewerRole.EMPLOYER,
            score=5,
        )
        rating.score = 1

        from django.core.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            rating.save()

    def test_rating_is_registered_in_admin_with_moderation_actions(self):
        self.assertTrue(admin.site.is_registered(Rating))
        model_admin = RatingAdmin(Rating, admin.site)
        self.assertIn("hide_selected_ratings", model_admin.actions)
        self.assertIn("unhide_selected_ratings", model_admin.actions)

    def test_admin_can_hide_and_unhide_reviews(self):
        rating = Rating.objects.create(
            task=self.task,
            reviewer=self.employer,
            reviewee=self.executor,
            reviewer_role=RatingReviewerRole.EMPLOYER,
            score=5,
        )
        staff = User.objects.create_user(
            phone="09121110004",
            full_name="Admin User",
            password="Strong-test-password-123!",
            phone_verified_at=timezone.now(),
        )
        admin_role, _ = Role.objects.get_or_create(
            code="ADMIN",
            defaults={"name": "Administrator"},
        )
        UserRole.objects.create(user=staff, role=admin_role)
        self.assertTrue(staff.is_staff)

        request = RequestFactory().post("/admin/reviews/rating/")
        request.user = staff
        request.session = {}
        request._messages = FallbackStorage(request)
        self.assertTrue(admin.site.has_permission(request))
        model_admin = RatingAdmin(Rating, admin.site)
        self.assertTrue(model_admin.has_module_permission(request))
        self.assertTrue(model_admin.has_change_permission(request))
        queryset = Rating.objects.filter(pk=rating.pk)

        model_admin.hide_selected_ratings(request, queryset)
        rating.refresh_from_db()
        self.assertFalse(rating.is_visible)
        self.assertEqual(rating.moderated_by_id, staff.pk)

        model_admin.unhide_selected_ratings(request, queryset)
        rating.refresh_from_db()
        self.assertTrue(rating.is_visible)
        self.assertEqual(rating.moderated_by_id, staff.pk)
