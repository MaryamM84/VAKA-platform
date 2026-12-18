"""Image CAPTCHA, proof enforcement, throttling and Sentry privacy tests."""

from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework.throttling import ScopedRateThrottle

from accounts.captcha import (
    CaptchaExpired as ServiceCaptchaExpired,
    CaptchaInvalid as ServiceCaptchaInvalid,
    create_captcha_challenge,
)
from accounts.models import CaptchaChallenge, Role, User, UserRole
from config.sentry import scrub_sentry_event


class CaptchaAPITests(APITestCase):
    def setUp(self):
        cache.clear()
        self.challenge_url = "/api/auth/captcha/"
        self.verify_url = "/api/auth/captcha/verify/"

    @override_settings(CAPTCHA_ENABLED=True)
    def test_create_returns_frontend_contract_and_image_only_kinds(self):
        response = self.client.post(
            self.challenge_url,
            {"action": "register", "audio": False},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertIn(response.data["kind"], {"light", "bike"})
        self.assertTrue(response.data["media"].startswith("data:image/png;base64,"))
        self.assertTrue(response.data["challenge"])
        self.assertNotIn("audio", response.data)

        challenge = CaptchaChallenge.objects.get(
            challenge_id=response.data["challenge"]
        )
        self.assertEqual(challenge.action, CaptchaChallenge.Action.REGISTER)

    @override_settings(CAPTCHA_ENABLED=True)
    def test_audio_challenge_is_rejected(self):
        response = self.client.post(
            self.challenge_url,
            {"action": "register", "audio": True},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(CaptchaChallenge.objects.count(), 0)

    @override_settings(CAPTCHA_ENABLED=True)
    def test_unknown_action_and_unexpected_fields_are_rejected(self):
        for payload in (
            {"action": "admin", "audio": False},
            {"action": "register", "audio": False, "text": "1234"},
        ):
            response = self.client.post(self.challenge_url, payload, format="json")
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @override_settings(CAPTCHA_ENABLED=True)
    def test_correct_answer_returns_single_use_proof(self):
        challenge, _media, answer = create_captcha_challenge("register")

        response = self.client.post(
            self.verify_url,
            {"challenge": str(challenge.pk), "answer": answer},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(response.data["token"])
        self.assertEqual(response.data["expires_in"], 300)

        from accounts.captcha import consume_captcha_proof

        consume_captcha_proof(response.data["token"], "register")
        with self.assertRaises(ServiceCaptchaInvalid):
            consume_captcha_proof(response.data["token"], "register")

    @override_settings(CAPTCHA_ENABLED=True)
    @patch("accounts.captcha._render_grid", side_effect=RuntimeError("PNG renderer unavailable"))
    def test_svg_renderer_is_used_when_png_renderer_fails(self, _mock_renderer):
        challenge, media, _answer = create_captcha_challenge("register")
        self.assertIsNotNone(challenge.pk)
        self.assertTrue(media.startswith("data:image/svg+xml;base64,"))

    @override_settings(CAPTCHA_ENABLED=True)
    def test_wrong_answer_is_rejected_and_attempt_count_increases(self):
        challenge, _media, answer = create_captcha_challenge("register")
        wrong_answer = "0" if answer != "0" else "1"

        response = self.client.post(
            self.verify_url,
            {"challenge": str(challenge.pk), "answer": wrong_answer},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json()["error"]["code"], "captcha_invalid")
        challenge.refresh_from_db()
        self.assertEqual(challenge.attempts, 1)

    @override_settings(CAPTCHA_ENABLED=True)
    def test_expired_challenge_returns_expected_error_code(self):
        challenge, _media, answer = create_captcha_challenge("register")
        CaptchaChallenge.objects.filter(pk=challenge.pk).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )

        response = self.client.post(
            self.verify_url,
            {"challenge": str(challenge.pk), "answer": answer},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json()["error"]["code"], "captcha_expired")

    @override_settings(CAPTCHA_ENABLED=True)
    def test_expired_proof_returns_captcha_expired(self):
        challenge, _media, answer = create_captcha_challenge("register")
        verified = self.client.post(
            self.verify_url,
            {"challenge": str(challenge.pk), "answer": answer},
            format="json",
        )
        CaptchaChallenge.objects.filter(pk=challenge.pk).update(
            proof_expires_at=timezone.now() - timedelta(seconds=1)
        )
        response = self.client.post(
            "/api/auth/register/",
            {
                "phone": "09121112230",
                "password": "Strong-test-password-123!",
                "password_confirm": "Strong-test-password-123!",
            },
            format="json",
            HTTP_X_CAPTCHA_TOKEN=verified.json()["token"],
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json()["error"]["code"], "captcha_expired")

    @override_settings(CAPTCHA_ENABLED=True)
    def test_registration_requires_proof_and_consumes_it(self):
        Role.objects.get_or_create(code="EMPLOYER", defaults={"name": "Employer"})
        payload = {
            "phone": "09121112223",
            "password": "Strong-test-password-123!",
            "password_confirm": "Strong-test-password-123!",
        }

        missing = self.client.post(
            "/api/auth/register/", payload, format="json"
        )
        self.assertEqual(missing.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(missing.json()["error"]["code"], "captcha_required")
        self.assertFalse(User.objects.filter(phone=payload["phone"]).exists())

        challenge, _media, answer = create_captcha_challenge("register")
        verified = self.client.post(
            self.verify_url,
            {"challenge": str(challenge.pk), "answer": answer},
            format="json",
        )
        token = verified.json()["token"]

        with patch("accounts.views.send_otp"):
            created = self.client.post(
                "/api/auth/register/",
                payload,
                format="json",
                HTTP_X_CAPTCHA_TOKEN=token,
            )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.json())
        self.assertTrue(User.objects.filter(phone=payload["phone"]).exists())

        replay = self.client.post(
            "/api/auth/register/",
            {
                **payload,
                "phone": "09121112224",
            },
            format="json",
            HTTP_X_CAPTCHA_TOKEN=token,
        )
        self.assertEqual(replay.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(replay.json()["error"]["code"], "captcha_invalid")

    @override_settings(CAPTCHA_ENABLED=True)
    def test_proof_cannot_be_used_for_a_different_action(self):
        challenge, _media, answer = create_captcha_challenge("bid")
        verified = self.client.post(
            self.verify_url,
            {"challenge": str(challenge.pk), "answer": answer},
            format="json",
        )

        response = self.client.post(
            "/api/auth/register/",
            {
                "phone": "09121112225",
                "password": "Strong-test-password-123!",
                "password_confirm": "Strong-test-password-123!",
            },
            format="json",
            HTTP_X_CAPTCHA_TOKEN=verified.json()["token"],
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json()["error"]["code"], "captcha_invalid")

    @override_settings(CAPTCHA_ENABLED=True)
    def test_password_login_accepts_password_action_proof(self):
        user = User.objects.create_user(
            phone="09121112227",
            full_name="Login CAPTCHA user",
            password="Strong-test-password-123!",
            phone_verified_at=timezone.now(),
        )
        challenge, _media, answer = create_captcha_challenge("password")
        verified = self.client.post(
            self.verify_url,
            {"challenge": str(challenge.pk), "answer": answer},
            format="json",
        )

        response = self.client.post(
            "/api/auth/login/password/",
            {
                "phone": user.phone,
                "password": "Strong-test-password-123!",
            },
            format="json",
            HTTP_X_CAPTCHA_TOKEN=verified.json()["token"],
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertIn("access", response.data)

    @override_settings(CAPTCHA_ENABLED=True)
    def test_bid_submission_accepts_bid_action_proof(self):
        from datetime import timedelta

        from accounts.models import ExecutorProfile, UserRole
        from offers.models import Bid
        from tasks.choices import TaskStatus
        from tasks.models import Task, TaskCategory

        executor_role, _ = Role.objects.get_or_create(
            code="EXECUTOR",
            defaults={"name": "Executor"},
        )
        executor = User.objects.create_user(
            phone="09121112228",
            full_name="CAPTCHA Executor",
            password="Strong-test-password-123!",
            phone_verified_at=timezone.now(),
        )
        UserRole.objects.create(user=executor, role=executor_role)
        ExecutorProfile.objects.create(
            user=executor,
            verification_status=ExecutorProfile.VerificationStatus.APPROVED,
            profile_status="ACTIVE",
            approved_at=timezone.now(),
        )

        employer = User.objects.create_user(
            phone="09121112229",
            full_name="CAPTCHA Employer",
            password="Strong-test-password-123!",
            phone_verified_at=timezone.now(),
        )
        category = TaskCategory.objects.create(
            name="CAPTCHA bid category",
            description="Category for CAPTCHA bid test",
            is_active=True,
        )
        now = timezone.now()
        task = Task.objects.create(
            employer_user=employer,
            category=category,
            title="CAPTCHA protected task",
            description="Task for bid CAPTCHA integration test.",
            status=TaskStatus.OPEN,
            estimated_duration_minutes=60,
            wage_budget_amount=5_000_000,
            currency_code="IRR",
            receipt_required=False,
            execution_window_start_at=now + timedelta(hours=2),
            execution_window_end_at=now + timedelta(hours=5),
            proposal_deadline_at=now + timedelta(days=2),
            delivery_criteria="Complete the work.",
            published_at=now,
        )

        challenge, _media, answer = create_captcha_challenge("bid")
        verified = self.client.post(
            self.verify_url,
            {"challenge": str(challenge.pk), "answer": answer},
            format="json",
        )
        self.client.force_authenticate(user=executor)

        response = self.client.post(
            "/api/offers/bids/",
            {
                "task_id": str(task.pk),
                "proposed_wage_amount": 2_500_000,
                "proposed_duration_minutes": 120,
                "message": "I can complete this task.",
            },
            format="json",
            HTTP_X_CAPTCHA_TOKEN=verified.json()["token"],
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(Bid.objects.filter(pk=response.data["bid_id"]).exists())

    @override_settings(CAPTCHA_ENABLED=True)
    def test_otp_send_and_resend_require_proofs(self):
        for url in (
            "/api/auth/login/otp/send/",
            "/api/auth/otp/resend/",
        ):
            with self.subTest(url=url):
                response = self.client.post(url, {}, format="json")
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(
                    response.json()["error"]["code"],
                    "captcha_required",
                )

    @override_settings(CAPTCHA_ENABLED=True)
    def test_bid_submission_requires_bid_action_proof(self):
        user = User.objects.create_user(
            phone="09121112226",
            full_name="Verified executor",
            password="Strong-test-password-123!",
            phone_verified_at=timezone.now(),
        )
        self.client.force_authenticate(user=user)

        response = self.client.post(
            "/api/offers/bids/",
            {},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json()["error"]["code"], "captcha_required")


class SecurityThrottleAndSentryTests(APITestCase):
    def setUp(self):
        cache.clear()

    @override_settings(CAPTCHA_ENABLED=True)
    @patch.object(
        ScopedRateThrottle,
        "THROTTLE_RATES",
        {
            "captcha_generate": "1/min",
            "captcha_verify": "20/min",
        },
    )
    def test_captcha_generation_returns_standard_429_and_retry_after(self):
        payload = {"action": "register", "audio": False}

        first = self.client.post("/api/auth/captcha/", payload, format="json")
        second = self.client.post("/api/auth/captcha/", payload, format="json")

        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertEqual(second.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(second.json()["error"]["code"], "throttled")
        self.assertTrue(second.get("Retry-After"))

    def test_sentry_scrubber_removes_authentication_and_personal_data(self):
        event = {
            "request": {
                "method": "POST",
                "url": "https://api.example.test/api/auth/register/",
                "data": {"password": "secret-password", "phone": "09120000000"},
                "query_string": "token=secret",
                "headers": {
                    "Authorization": "Bearer abc.def.ghi",
                    "X-Captcha-Token": "captcha-proof",
                    "Content-Type": "application/json",
                },
                "cookies": {"sessionid": "session-secret"},
            },
            "user": {"id": "private-user-id", "ip_address": "192.0.2.1"},
            "extra": {"password": "secret-password", "safe_context": "ok"},
        }

        cleaned = scrub_sentry_event(event)

        self.assertNotIn("data", cleaned["request"])
        self.assertNotIn("query_string", cleaned["request"])
        self.assertNotIn("cookies", cleaned["request"])
        self.assertEqual(cleaned["request"]["headers"]["Authorization"], "[Filtered]")
        self.assertEqual(cleaned["request"]["headers"]["X-Captcha-Token"], "[Filtered]")
        self.assertEqual(cleaned["request"]["headers"]["Content-Type"], "application/json")
        self.assertNotIn("user", cleaned)
        self.assertEqual(cleaned["extra"]["password"], "[Filtered]")
        self.assertEqual(cleaned["extra"]["safe_context"], "ok")

    @patch.object(
        ScopedRateThrottle,
        "THROTTLE_RATES",
        {
            "task_create": "1/min",
            "wallet_write": "1/min",
        },
    )
    def test_task_creation_write_scope_returns_429_but_does_not_throttle_get(self):
        employer_role, _ = Role.objects.get_or_create(
            code="EMPLOYER",
            defaults={"name": "Employer"},
        )
        employer = User.objects.create_user(
            phone="09121112231",
            full_name="Throttle employer",
            password="Strong-test-password-123!",
            phone_verified_at=timezone.now(),
        )
        UserRole.objects.create(user=employer, role=employer_role)
        self.client.force_authenticate(user=employer)

        self.assertEqual(self.client.get("/api/tasks/").status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get("/api/tasks/").status_code, status.HTTP_200_OK)

        first = self.client.post("/api/tasks/", {}, format="json")
        second = self.client.post("/api/tasks/", {}, format="json")

        self.assertEqual(first.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(second.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(second.json()["error"]["code"], "throttled")
        self.assertTrue(second.get("Retry-After"))

    @patch.object(
        ScopedRateThrottle,
        "THROTTLE_RATES",
        {
            "wallet_write": "1/min",
        },
    )
    def test_wallet_write_scope_returns_standard_429(self):
        user = User.objects.create_user(
            phone="09121112232",
            full_name="Throttle wallet user",
            password="Strong-test-password-123!",
            phone_verified_at=timezone.now(),
        )
        self.client.force_authenticate(user=user)

        first = self.client.post(
            "/api/wallet/deposit/",
            {},
            format="json",
            HTTP_IDEMPOTENCY_KEY="wallet-throttle-first",
        )
        second = self.client.post(
            "/api/wallet/deposit/",
            {},
            format="json",
            HTTP_IDEMPOTENCY_KEY="wallet-throttle-second",
        )

        self.assertEqual(first.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(second.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(second.json()["error"]["code"], "throttled")
        self.assertTrue(second.get("Retry-After"))

    def test_sensitive_views_have_configured_rate_scopes(self):
        from tasks.views import TaskListCreateView, TaskPublishView
        from offers.views import BidSubmissionView, MyBidDetailView, EmployerBidRejectView
        from reviews.views import TaskDisputeListCreateView, TaskDisputeEvidenceView
        from payments.views import WalletDepositView
        from accounts.profile_avatar_views import MyProfileAvatarView
        from accounts.worker_verification_views import WorkerVerificationDocumentUploadView
        from tasks.ai_preview import TaskConsistencyPreviewThrottle
        from tasks.ai_pricing import PriceSuggestionThrottle
        from tasks.ai_recommendations import RecommendationThrottle

        self.assertEqual(TaskListCreateView.throttle_scope, "task_create")
        self.assertEqual(TaskPublishView.throttle_scope, "task_publish")
        self.assertEqual(BidSubmissionView.throttle_scope, "bid_submit")
        self.assertEqual(MyBidDetailView.throttle_scope, "bid_manage")
        self.assertEqual(EmployerBidRejectView.throttle_scope, "bid_manage")
        self.assertEqual(TaskDisputeListCreateView.throttle_scope, "dispute_create")
        self.assertEqual(TaskDisputeEvidenceView.throttle_scope, "file_upload")
        self.assertEqual(WalletDepositView.throttle_scope, "wallet_write")
        self.assertEqual(MyProfileAvatarView.throttle_scope, "file_upload")
        self.assertEqual(WorkerVerificationDocumentUploadView.throttle_scope, "file_upload")
        self.assertEqual(TaskConsistencyPreviewThrottle.rate, "20/hour")
        self.assertEqual(PriceSuggestionThrottle.rate, "20/hour")
        self.assertEqual(RecommendationThrottle.rate, "20/hour")
