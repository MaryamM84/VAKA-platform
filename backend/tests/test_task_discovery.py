from datetime import timedelta

from django.db import connection
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import ExecutorProfile, Role, UserRole
from reviews.models import Rating, RatingReviewerRole
from tasks.choices import TaskStatus
from tasks.models import Task, TaskCategory
from tests.test_tasks_api import APITestDataMixin



class TaskDiscoveryTests(APITestDataMixin, APITestCase):
    def setUp(self):
        self.employer_role, _ = Role.objects.get_or_create(
            code="EMPLOYER",
            defaults={"name": "Employer"},
        )
        self.executor_role, _ = Role.objects.get_or_create(
            code="EXECUTOR",
            defaults={"name": "Executor"},
        )
        self.owner = self.make_employer("09128880001")
        self.viewer = self.make_employer("09128880002")
        self.category = self.make_category("Housework")
        self.other_category = self.make_category("Delivery")
        self.list_url = reverse("task-discovery-list")
        self.client.force_authenticate(user=self.viewer)

    def make_open_task(self, *, title="Clean a room", description="Need careful cleaning",
                       category=None, budget=100000, locations=None):
        self.client.force_authenticate(user=self.owner)
        payload = self.valid_task_payload(category=category or self.category)
        payload.update({
            "title": title,
            "description": description,
            "wage_budget_amount": budget,
            "locations": locations if locations is not None else [
                self.location(1, "Tehran", "Central", 35.7035, 51.4103)
            ],
        })
        created = self.client.post(reverse("task-list-create"), payload, format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        task_id = created.data["task_id"]
        published = self.client.post(reverse("task-publish", kwargs={"task_id": task_id}))
        self.assertEqual(published.status_code, status.HTTP_200_OK, published.data)
        self.client.force_authenticate(user=self.viewer)
        return Task.objects.get(pk=task_id)

    @staticmethod
    def location(order, city, region, lat, lon):
        return {
            "location_type": "SERVICE",
            "stop_order": order,
            "city": city,
            "region": region,
            "latitude": lat,
            "longitude": lon,
        }

    def results(self, **query):
        response = self.client.get(self.list_url, query)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return response.data["results"]

    def test_category_catalog_and_direct_subcategory_listing(self):
        child = self.make_category("Deep cleaning", parent=self.category)
        self.make_category("Hidden", is_active=False, parent=self.category)
        self.client.force_authenticate(user=None)
        catalog = self.client.get(reverse("task-category-list"))
        subcats = self.client.get(
            reverse("task-category-subcategories", kwargs={"category_id": self.category.pk})
        )
        self.assertEqual(catalog.status_code, 200)
        self.assertEqual(subcats.status_code, 200)
        self.assertEqual([str(row["category_id"]) for row in subcats.data], [str(child.pk)])

    def test_subcategory_parent_must_be_active(self):
        self.category.is_active = False
        self.category.save(update_fields=["is_active"])
        response = self.client.get(reverse(
            "task-category-subcategories", kwargs={"category_id": self.category.pk}
        ))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_only_open_published_tasks_are_listed(self):
        visible = self.make_open_task(title="Visible")
        cancelled = self.make_open_task(title="Cancelled")
        assigned = self.make_open_task(title="Assigned")
        expired = self.make_open_task(title="Expired")
        draft = self.make_open_task(title="Draft again")
        Task.objects.filter(pk=cancelled.pk).update(status=TaskStatus.CANCELLED)
        Task.objects.filter(pk=assigned.pk).update(status=TaskStatus.ASSIGNED)
        Task.objects.filter(pk=expired.pk).update(status=TaskStatus.EXPIRED)
        Task.objects.filter(pk=draft.pk).update(status=TaskStatus.DRAFT, published_at=None)
        self.assertEqual([r["task_id"] for r in self.results()], [str(visible.pk)])

    def test_all_time_based_expirations_are_excluded(self):
        visible = self.make_open_task(title="Visible")
        proposal_over = self.make_open_task(title="Proposal overdue")
        execution_over = self.make_open_task(title="Execution overdue")
        final_deadline_over = self.make_open_task(title="Final deadline overdue")
        yesterday = timezone.now() - timedelta(days=1)
        Task.objects.filter(pk=proposal_over.pk).update(proposal_deadline_at=yesterday)
        Task.objects.filter(pk=execution_over.pk).update(
            execution_window_start_at=yesterday - timedelta(days=1),
            execution_window_end_at=yesterday,
        )
        Task.objects.filter(pk=final_deadline_over.pk).update(deadline_at=yesterday)
        self.assertEqual([r["task_id"] for r in self.results()], [str(visible.pk)])

    def test_inactive_category_excludes_tasks(self):
        task = self.make_open_task(category=self.other_category)
        TaskCategory.objects.filter(pk=self.other_category.pk).update(is_active=False)
        self.assertFalse(any(r["task_id"] == str(task.pk) for r in self.results()))

    def test_detail_exposes_employer_id_and_empty_rating_summary(self):
        task = self.make_open_task()
        response = self.client.get(reverse("task-discovery-detail", kwargs={"task_id": task.pk}))
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        data = response.data
        self.assertEqual(data["task_id"], str(task.pk))
        self.assertEqual(data["employer_user_id"], str(self.owner.pk))
        self.assertIsNone(data["employer_average_rating"])
        self.assertEqual(data["employer_rating_count"], 0)
        self.assertIn("locations", data)
        self.assertEqual(len(data["locations"]), 1)
        location = data["locations"][0]
        self.assertTrue(location["task_location_id"])
        self.assertEqual(location["city"], "Tehran")
        self.assertEqual(location["region"], "Central")
        self.assertEqual(location["location_type"], "SERVICE")
        self.assertEqual(location["stop_order"], 1)
        for private in (
            "exact_point", "approximate_point", "location_notes",
            "exact_address_ciphertext", "latitude", "longitude",
        ):
            self.assertNotIn(private, str(data))

    def test_discovery_list_and_detail_include_visible_employer_rating_aggregates(self):
        first = self.make_open_task(title="First rated task")
        second = self.make_open_task(title="Second rated task")
        hidden = self.make_open_task(title="Task with hidden rating")

        executor = self.make_user("09128880004")
        UserRole.objects.create(user=executor, role=self.executor_role)

        Rating.objects.create(
            task=first,
            reviewer=executor,
            reviewee=self.owner,
            reviewer_role=RatingReviewerRole.EXECUTOR,
            score=5,
        )
        Rating.objects.create(
            task=second,
            reviewer=executor,
            reviewee=self.owner,
            reviewer_role=RatingReviewerRole.EXECUTOR,
            score=4,
        )
        Rating.objects.create(
            task=hidden,
            reviewer=executor,
            reviewee=self.owner,
            reviewer_role=RatingReviewerRole.EXECUTOR,
            score=1,
            is_visible=False,
        )

        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        rows = {row["task_id"]: row for row in response.data["results"]}

        for task in (first, second, hidden):
            with self.subTest(task=task.pk):
                row = rows[str(task.pk)]
                self.assertEqual(row["employer_user_id"], str(self.owner.pk))
                self.assertEqual(row["employer_average_rating"], 4.5)
                self.assertEqual(row["employer_rating_count"], 2)
                self.assertIsInstance(row["employer_average_rating"], float)
                self.assertIsInstance(row["employer_rating_count"], int)

        detail = self.client.get(
            reverse("task-discovery-detail", kwargs={"task_id": first.pk})
        )
        self.assertEqual(detail.status_code, status.HTTP_200_OK, detail.data)
        self.assertEqual(detail.data["employer_average_rating"], 4.5)
        self.assertEqual(detail.data["employer_rating_count"], 2)

    def test_discovery_detail_returns_all_locations_in_stop_order(self):
        """Discovery detail returns public fields for every saved stop."""
        task = self.make_open_task(locations=[
            self.location(2, "Karaj", "Mehrshahr", 35.82, 50.96),
            self.location(1, "Tehran", "Central", 35.7035, 51.4103),
        ])
        response = self.client.get(
            reverse("task-discovery-detail", kwargs={"task_id": task.pk})
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        locations = response.data["locations"]
        self.assertEqual(
            [
                (row["stop_order"], row["city"], row["region"], row["location_type"])
                for row in locations
            ],
            [
                (1, "Tehran", "Central", "SERVICE"),
                (2, "Karaj", "Mehrshahr", "SERVICE"),
            ],
        )
        for row in locations:
            self.assertTrue(row["task_location_id"])
            for private in (
                "exact_point", "approximate_point", "exact_address_ciphertext",
                "location_notes", "latitude", "longitude",
            ):
                self.assertNotIn(private, row)

    def test_own_published_task_is_visible_but_non_open_task_is_hidden(self):
        task = self.make_open_task()
        detail_url = reverse("task-discovery-detail", kwargs={"task_id": task.pk})
        self.client.force_authenticate(user=self.owner)
        response = self.client.get(detail_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["task_id"], str(task.pk))
        self.assertEqual(
            [row["task_id"] for row in self.results()], [str(task.pk)]
        )
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(detail_url).status_code, status.HTTP_200_OK)
        Task.objects.filter(pk=task.pk).update(status=TaskStatus.ASSIGNED)
        self.assertEqual(self.client.get(detail_url).status_code, status.HTTP_404_NOT_FOUND)

    def test_search_title_description_and_combined_search(self):
        kitchen = self.make_open_task(title="Repair kitchen shelf", description="Broken wood")
        sofa = self.make_open_task(title="Wash sofa", description="Kitchen stains")
        self.assertEqual([r["task_id"] for r in self.results(title="kItChEn")], [str(kitchen.pk)])
        self.assertEqual([r["task_id"] for r in self.results(description="Kitchen")], [str(sofa.pk)])
        self.assertEqual({r["task_id"] for r in self.results(search="Kitchen")},
                         {str(kitchen.pk), str(sofa.pk)})

    def test_search_and_location_treat_special_characters_as_literal_data(self):
        label = "O'Brien <north> 50%_"
        self.assert_literal_task_search(label, [label.replace("%_", "km")])

    def test_search_and_location_escape_each_like_wildcard(self):
        label = "O'Brien <north> 50%_discount"
        self.assert_literal_task_search(label, [label.replace("%", "percent"), label.replace("_", "X")])

    def test_sql_boolean_patterns_are_literal(self):
        label = "بازرسی (east = west OR north = south)"
        self.assert_literal_task_search(label, ["بازرسی east = west", "north = south"])

    def test_sql_comment_patterns_are_literal(self):
        label = """بازار "A" /* west */ -- O'Brien;"""
        self.assert_literal_task_search(label, ['بازار "A" west', "O'Brien;"])

    def assert_literal_task_search(self, label, other_labels):
        task = self.make_open_task(
            title=label, locations=[self.location(1, label, "East", 35.7, 51.4)],
        )
        for other in other_labels:
            self.make_open_task(title=other, locations=[self.location(1, other, "East", 35.7, 51.4)])
        for field in ("search", "city"):
            with self.subTest(field=field):
                rows = self.results(**{field: label})
                self.assertEqual([row["task_id"] for row in rows], [str(task.pk)])
                self.assertEqual(rows[0]["title"], label)

    def test_location_write_and_search_send_city_as_a_bound_parameter(self):
        city = "O'Brien Square"
        statements = []

        def record(execute, sql, params, many, context):
            if "task_locations" in sql:
                statements.append((sql, tuple(params or ())))
            return execute(sql, params, many, context)

        with connection.execute_wrapper(record):
            self.make_open_task(locations=[self.location(1, city, "East", 35.7, 51.4)])
            self.assertEqual(len(self.results(city=city)), 1)

        self.assertTrue(any("INSERT INTO task_locations" in sql and city in params
                            for sql, params in statements))
        self.assertTrue(any("SELECT" in sql and f"%{city}%" in params
                            for sql, params in statements))
        for sql, _ in statements:
            self.assertNotIn(city, sql)

    def test_sql_patterns_remain_bound_parameters(self):
        marker = "MapleDistrict"
        label = f"{marker} /* O'Brien */ 50%_"
        statements = []

        def record(execute, sql, params, many, context):
            self.assertNotIn(marker, sql)
            statements.append((sql.lstrip().split()[0].upper(), tuple(params or ())))
            return execute(sql, params, many, context)

        with connection.execute_wrapper(record):
            task = self.make_open_task(
                title=label, locations=[self.location(1, label, "East", 35.7, 51.4)],
            )
            self.assertTrue(any(verb == "INSERT" and label in params for verb, params in statements))

            pattern = f"%{connection.ops.prep_for_like_query(label)}%"
            for field in ("search", "city"):
                with self.subTest(field=field):
                    statements.clear()
                    rows = self.results(**{field: label})
                    self.assertEqual([row["task_id"] for row in rows], [str(task.pk)])
                    self.assertTrue(any(verb == "SELECT" and pattern in params
                                        for verb, params in statements))

    def test_stored_markup_is_data_in_json_and_escaped_in_browsable_api(self):
        markup = '<em title="north & west">inspection marker</em>'
        task = self.make_open_task(description=markup)
        detail = reverse("task-discovery-detail", kwargs={"task_id": task.pk})

        api = self.client.get(detail, HTTP_ACCEPT="application/json")
        self.assertEqual(api.status_code, 200)
        self.assertEqual(api.headers["Content-Type"].split(";")[0], "application/json")
        self.assertEqual(api.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(api.json()["description"], markup)

        page = self.client.get(detail, HTTP_ACCEPT="text/html")
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "&lt;em")
        self.assertContains(page, "inspection marker&lt;/em&gt;")
        self.assertNotContains(page, markup)

    def test_sql_syntax_in_text_search_and_ordering(self):
        label = "SELECT 'sample'"
        match = self.make_open_task(title=label)
        self.make_open_task(title="sample")
        self.assertEqual([row["task_id"] for row in self.results(search=label)], [str(match.pk)])

        response = self.client.get(self.list_url, {"ordering": "title DESC"})
        self.assertEqual(response.status_code, 400)

    def test_text_filters_reject_null_characters(self):
        for field in ("search", "title", "description", "city", "region"):
            with self.subTest(field=field):
                response = self.client.get(self.list_url, {field: "east\x00west"})
                self.assertEqual(response.status_code, 400, response.data)

    def test_category_and_budget_filters(self):
        small = self.make_open_task(title="Small", budget=100000)
        self.make_open_task(title="Other", category=self.other_category, budget=100000)
        self.make_open_task(title="Large", budget=900000)
        response = self.results(category_id=str(self.category.pk), min_budget=100000,
                                max_budget=200000)
        self.assertEqual([r["task_id"] for r in response], [str(small.pk)])

    def test_city_region_and_radius_are_combined_on_same_location(self):
        task = self.make_open_task(locations=[
            self.location(1, "Tehran", "North", 36.5, 53.0),
            self.location(2, "Shiraz", "Central", 35.7035, 51.4103),
        ])
        self.assertEqual(self.results(city="Tehran", latitude=35.70,
                                      longitude=51.41, radius_meters=2000), [])
        self.assertEqual([r["task_id"] for r in self.results(
            city="Shiraz", region="Central", latitude=35.70,
            longitude=51.41, radius_meters=2000
        )], [str(task.pk)])

    def test_postgis_radius_filter_uses_geography_meters(self):
        near = self.make_open_task(title="Near")
        self.make_open_task(title="Far", locations=[
            self.location(1, "Tehran", "Far", 36.0, 52.0)
        ])
        data = self.results(latitude=35.70, longitude=51.41, radius_meters=1500)
        self.assertEqual([r["task_id"] for r in data], [str(near.pk)])

    def test_location_is_persisted_in_postgis_with_private_exact_coordinates(self):
        task = self.make_open_task(locations=[
            self.location(1, "Tehran", "Central", 35.7035, 51.4103)
        ])
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT ST_X(approximate_point::geometry), ST_Y(approximate_point::geometry), "
                "ST_X(exact_point::geometry), ST_Y(exact_point::geometry) "
                "FROM task_locations WHERE task_id = %s::uuid",
                [str(task.pk)],
            )
            values = cursor.fetchone()
        self.assertAlmostEqual(values[0], 51.41)
        self.assertAlmostEqual(values[1], 35.70)
        self.assertAlmostEqual(values[2], 51.4103)
        self.assertAlmostEqual(values[3], 35.7035)

    def test_invalid_numeric_and_geo_filters_return_400(self):
        for query in (
            {"min_budget": "-1"},
            {"min_budget": "200", "max_budget": "100"},
            {"category_id": "wrong"},
            {"latitude": "35.7"},
            {"latitude": "nan", "longitude": "51", "radius_meters": "100"},
            {"latitude": "91", "longitude": "51", "radius_meters": "100"},
            {"latitude": "35", "longitude": "51", "radius_meters": "0"},
            {"ordering": "status"},
        ):
            with self.subTest(query=query):
                self.assertEqual(self.client.get(self.list_url, query).status_code, 400)

    def test_sorting_and_pagination(self):
        for i in range(12):
            self.make_open_task(title=f"Task {i}", budget=1000 + i)
        response = self.client.get(self.list_url, {"ordering": "wage_budget_amount", "page_size": 5})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["count"], 12)
        self.assertEqual(len(response.data["results"]), 5)
        self.assertEqual([r["wage_budget_amount"] for r in response.data["results"]],
                         [1000, 1001, 1002, 1003, 1004])
        response = self.client.get(self.list_url, {"page_size": 999})
        self.assertEqual(len(response.data["results"]), 12)  # max_page_size is 50

    def test_category_tasks_only_match_exact_category(self):
        direct = self.make_open_task(category=self.category)
        child = self.make_category("Child", parent=self.category)
        self.make_open_task(title="Child task", category=child)
        result = self.client.get(reverse(
            "task-category-tasks", kwargs={"category_id": self.category.pk}
        ))
        self.assertEqual(result.status_code, 200)
        self.assertEqual([r["task_id"] for r in result.data["results"]], [str(direct.pk)])

    def test_discovery_is_public_for_guests_and_unapproved_executors(self):
        task = self.make_open_task()
        self.client.force_authenticate(user=None)
        anonymous_response = self.client.get(self.list_url)
        self.assertEqual(anonymous_response.status_code, status.HTTP_200_OK)
        self.assertEqual(anonymous_response.data["count"], 1)
        self.assertEqual(anonymous_response.data["results"][0]["task_id"], str(task.pk))

        executor = self.make_user("09128880003")
        UserRole.objects.create(user=executor, role=self.executor_role)
        profile = ExecutorProfile.objects.create(user=executor)
        self.client.force_authenticate(user=executor)
        self.assertEqual(self.client.get(self.list_url).status_code, status.HTTP_200_OK)

        profile.verification_status = ExecutorProfile.VerificationStatus.APPROVED
        profile.profile_status = "ACTIVE"
        profile.save(update_fields=["verification_status", "profile_status"])
        self.assertEqual(self.client.get(self.list_url).status_code, status.HTTP_200_OK)

    def test_public_category_listing_does_not_require_authentication(self):
        task = self.make_open_task()
        self.client.force_authenticate(user=None)
        response = self.client.get(reverse(
            "task-category-tasks", kwargs={"category_id": self.category.pk}
        ))
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["task_id"], str(task.pk))

    def test_public_discovery_ignores_expired_or_invalid_bearer_header(self):
        task = self.make_open_task()
        self.client.force_authenticate(user=None)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer invalid-token")
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["results"][0]["task_id"], str(task.pk))
