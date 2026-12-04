from datetime import timedelta
from io import StringIO
import json
from uuid import uuid4

from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import ExecutorProfile, User
from offers.models import Bid, BidStatus
from tasks.choices import TaskStatus
from tasks.models import SavedTask, Task, TaskCategory
from tasks.management.commands.landing_category_ids import CARDS


class LandingAPITests(APITestCase):
    def setUp(self):
        self.now = timezone.now()
        self.owner = self.make_user("09128881101")
        self.viewer = self.make_user("09128881102")
        self.category = TaskCategory.objects.create(name="Cleaning")

    def make_user(self, phone):
        return User.objects.create_user(phone=phone, full_name=phone[-4:], phone_verified_at=self.now)

    def make_task(self, **overrides):
        fields = dict(
            employer_user=self.owner, category=self.category,
            title="Clean room", description="Cleaning", status=TaskStatus.OPEN,
            estimated_duration_minutes=30, wage_budget_amount=100000,
            execution_window_start_at=self.now + timedelta(days=1),
            execution_window_end_at=self.now + timedelta(days=1, hours=2),
            proposal_deadline_at=self.now + timedelta(hours=12),
            delivery_criteria="Done", published_at=self.now,
        )
        fields.update(overrides)
        return Task.objects.create(**fields)

    def make_worker(self, phone, **overrides):
        fields = dict(user=self.make_user(phone), verification_status=ExecutorProfile.VerificationStatus.APPROVED,
                      profile_status="ACTIVE", service_area_city="Tehran")
        fields.update(overrides)
        return ExecutorProfile.objects.create(**fields)

    def test_public_catalog_and_discovery_ignore_bad_token_and_hide_deleted(self):
        visible = self.make_task()
        hidden = self.make_task(deleted_at=self.now)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer invalid")
        self.assertEqual(self.client.get(reverse("task-category-list")).status_code, 200)
        response = self.client.get(reverse("task-discovery-list"), {"page_size": 6, "ordering": "-published_at"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["task_id"] for item in response.data["results"]], [str(visible.pk)])
        self.assertEqual(self.client.get(reverse("task-discovery-detail", args=[hidden.pk])).status_code, 404)

    def test_saved_tasks_are_private_idempotent_and_hide_unavailable(self):
        task = self.make_task()
        list_url = reverse("profile:saved-task-list")
        detail_url = reverse("profile:saved-task-detail", args=[task.pk])
        self.assertEqual(self.client.get(list_url).status_code, 401)
        self.assertEqual(self.client.put(detail_url).status_code, 401)
        self.client.force_authenticate(self.viewer)
        for _ in range(2):
            response = self.client.put(detail_url)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data["task_id"], str(task.pk))
        self.assertEqual(SavedTask.objects.count(), 1)
        self.assertEqual(self.client.get(list_url).data["count"], 1)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(list_url).data["count"], 0)
        self.assertEqual(self.client.delete(detail_url).status_code, 204)
        self.assertEqual(SavedTask.objects.count(), 1)
        self.client.force_authenticate(self.viewer)
        Task.objects.filter(pk=task.pk).update(status=TaskStatus.CANCELLED)
        self.assertEqual(self.client.get(list_url).data["count"], 0)
        self.assertEqual(self.client.put(detail_url).status_code, 404)
        self.assertEqual(self.client.delete(detail_url).status_code, 204)
        self.assertEqual(self.client.delete(detail_url).status_code, 204)
        self.assertFalse(SavedTask.objects.exists())

    def test_workers_and_stats_use_real_counts(self):
        first = self.make_worker("09128881103")
        second = self.make_worker("09128881104")
        self.make_worker("09128881105", verification_status=ExecutorProfile.VerificationStatus.PENDING)
        task = self.make_task(status=TaskStatus.COMPLETED)
        self.make_task(status=TaskStatus.DRAFT, published_at=None)
        self.make_task(deleted_at=self.now)
        Bid.objects.create(task=task, executor_profile=first, proposed_wage_amount=100000,
                           proposed_duration_minutes=30, message="Ready", status=BidStatus.ACCEPTED)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer invalid")
        response = self.client.get(reverse("public-worker-list"), {"city": "tehran"})
        self.assertEqual(response.status_code, 200)
        rows = {r["profile_id"]: r for r in response.data["results"]}
        self.assertEqual(set(rows), {str(first.pk), str(second.pk)})
        self.assertEqual(rows[str(first.pk)]["completed_tasks_count"], 1)
        self.assertEqual(rows[str(second.pk)]["completed_tasks_count"], 0)
        self.assertNotIn("phone", rows[str(first.pk)])
        self.assertNotIn("email", rows[str(first.pk)])
        response = self.client.get(reverse("landing-stats"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {
            "specialists_count": 2, "published_tasks_count": 1,
            "collaborations_count": 1, "satisfaction_percent": None, "period": "ALL_TIME",
        })

    def test_recommendations_respect_category_duration_visibility_and_mode(self):
        matching = self.make_task()
        self.make_task(estimated_duration_minutes=120)
        self.make_task(deleted_at=self.now)
        self.make_task(category=TaskCategory.objects.create(name="Other"))
        self.make_task(proposal_deadline_at=self.now - timedelta(minutes=1))
        url = reverse("landing-recommendations")
        payload = {"category_id": str(self.category.pk), "duration_minutes": 60, "mode": "ANY"}
        response = self.client.post(url, payload, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([r["task_id"] for r in response.data["tasks"]], [str(matching.pk)])
        self.assertTrue(response.data["mode_supported"])
        for mode in ("REMOTE", "IN_PERSON"):
            response = self.client.post(url, {**payload, "mode": mode}, format="json")
            self.assertEqual(response.status_code, 200)
            self.assertFalse(response.data["mode_supported"])
            self.assertEqual(response.data["tasks"], [])
        for invalid in ({"duration_minutes": 301}, {"category_id": str(uuid4())}, {"mode": "OTHER"}):
            self.assertEqual(self.client.post(url, {**payload, **invalid}, format="json").status_code, 400)

    def test_category_filters_can_include_active_descendants(self):
        child = TaskCategory.objects.create(name="Tidying", parent_category=self.category)
        grandchild = TaskCategory.objects.create(name="Shelves", parent_category=child)
        inactive = TaskCategory.objects.create(
            name="Unavailable", parent_category=self.category, is_active=False,
        )
        other = TaskCategory.objects.create(name="Delivery")
        direct_task = self.make_task()
        child_task = self.make_task(category=child)
        grandchild_task = self.make_task(category=grandchild)
        self.make_task(
            category=child, title="Organize files", description="Sort files",
            estimated_duration_minutes=120,
        )
        self.make_task(category=child, deleted_at=self.now)
        self.make_task(category=inactive)
        self.make_task(category=other)

        category_id = str(self.category.pk)
        discovery = reverse("task-discovery-list")
        recommendations = reverse("landing-recommendations")
        for include_subcategories in (False, True):
            with self.subTest(include_subcategories=include_subcategories):
                discovery_query = {"category_id": category_id, "search": "clean"}
                recommendation_query = {
                    "category_id": category_id, "duration_minutes": 60, "mode": "ANY",
                }
                expected = {str(direct_task.pk)}
                if include_subcategories:
                    discovery_query["include_subcategories"] = "true"
                    recommendation_query["include_subcategories"] = True
                    expected.update((str(child_task.pk), str(grandchild_task.pk)))
                orders = self.client.get(discovery, discovery_query)
                suggestions = self.client.post(recommendations, recommendation_query, format="json")
                self.assertEqual(orders.status_code, 200)
                self.assertEqual(suggestions.status_code, 200)
                self.assertEqual(
                    {item["task_id"] for item in orders.data["results"]},
                    expected,
                )
                self.assertEqual(
                    {item["task_id"] for item in suggestions.data["tasks"]},
                    expected,
                )

    def test_category_mapping_validates_database_ids(self):
        mapping = {name: TaskCategory.objects.create(name=name).pk for name in CARDS}
        out = StringIO()
        call_command("landing_category_ids", stdout=out, **mapping)
        self.assertEqual(json.loads(out.getvalue()), {k: str(v) for k, v in mapping.items()})
        with self.assertRaises(CommandError):
            call_command("landing_category_ids", stdout=StringIO(), **{**mapping, "study": uuid4()})

    def test_schema_includes_new_routes(self):
        response = self.client.get(reverse("schema"), {"format": "json"})
        self.assertEqual(response.status_code, 200)
        paths = response.json()["paths"]
        for path, methods in {
            "/api/profiles/": ("get",),
            "/api/landing/stats/": ("get",),
            "/api/landing/recommendations/": ("post",),
            "/api/profile/saved-tasks/": ("get",),
            "/api/profile/saved-tasks/{task_id}/": ("put", "delete"),
        }.items():
            for method in methods:
                self.assertIn(method, paths[path])
