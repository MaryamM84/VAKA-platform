"""Google reCAPTCHA v2, local fallback, proof enforcement and security tests."""

from datetime import timedelta
from unittest.mock import Mock, patch

import requests
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework.throttling import ScopedRateThrottle

from accounts.captcha import (
    CAPTCHA_LOCAL_ASSETS,
    CaptchaExpired as ServiceCaptchaExpired,
    CaptchaInvalid as ServiceCaptchaInvalid,
    _captcha_asset_bytes,
    _render_grid,
    _local_image_tile,
    consume_captcha_proof,
    create_captcha_challenge,
)
from accounts.models import (
    CaptchaChallenge,
    CaptchaProof,
    GoogleCaptchaSession,
    Role,
    User,
    UserRole,
)
from config.sentry import scrub_sentry_event


class GoogleCaptchaAPITests(APITestCase):
    def setUp(self):
        cache.clear()
        self.challenge_url = "/api/auth/captcha/"
        self.verify_url = "/api/auth/captcha/verify/"

    def _google_success_response(self, hostname="frontend.example.test"):
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "success": True,
            "hostname": hostname,
            "challenge_ts": timezone.now().isoformat(),
        }
        return response

    def _create_google_session(self, action="register"):
        response = self.client.post(
            self.challenge_url,
            {"action": action},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["provider"], "google_recaptcha_v2")
        return response.data["challenge"]

    def _get_google_proof(self, action="register"):
        session_id = self._create_google_session(action)
        with patch(
            "accounts.google_captcha.requests.post",
            return_value=self._google_success_response(),
        ):
            response = self.client.post(
                self.verify_url,
                {
                    "provider": "google_recaptcha_v2",
                    "action": action,
                    "challenge": session_id,
                    "token": "google-recaptcha-response-token",
                },
                format="json",
            )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return response.data["token"]

    @override_settings(
        CAPTCHA_ENABLED=True,
        CAPTCHA_PROVIDER="google_recaptcha_v2",
        CAPTCHA_FALLBACK_ENABLED=True,
        GOOGLE_RECAPTCHA_SITE_KEY="public-site-key",
        GOOGLE_RECAPTCHA_SECRET_KEY="server-secret-key",
        GOOGLE_RECAPTCHA_ALLOWED_HOSTNAMES=("frontend.example.test",),
        DEBUG=False,
    )
    def test_challenge_endpoint_returns_google_v2_site_key_only(self):
        response = self.client.post(
            self.challenge_url,
            {"action": "register"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["provider"], "google_recaptcha_v2")
        self.assertEqual(response.data["site_key"], "public-site-key")
        self.assertEqual(response.data["action"], "register")
        self.assertTrue(response.data["challenge"])
        session = GoogleCaptchaSession.objects.get(
            session_id=response.data["challenge"]
        )
        self.assertEqual(session.action, "register")
        self.assertTrue(response.data["fallback_available"])
        self.assertNotIn("server-secret-key", str(response.data))
        self.assertNotIn("media", response.data)

    @override_settings(CAPTCHA_ENABLED=True)
    def test_every_supported_local_category_can_be_selected(self):
        for kind in CaptchaChallenge.Kind.values:
            with self.subTest(kind=kind):
                with patch("accounts.captcha.secrets.choice", return_value=kind):
                    with patch(
                        "accounts.captcha._render_grid",
                        return_value="data:image/jpeg;base64,dGVzdA==",
                    ):
                        challenge, media, _answer = create_captcha_challenge("register")
                self.assertEqual(challenge.kind, kind)
                self.assertTrue(media.startswith("data:image/jpeg;base64,"))

    @override_settings(CAPTCHA_ENABLED=True)
    def test_user_gallery_assets_are_bundled_and_rendered(self):
        self.assertEqual(
            set(CAPTCHA_LOCAL_ASSETS),
            {"bike", "light", "package", "laptop", "van"},
        )
        expected_categories = {"bike", "light", "package", "laptop", "van"}
        self.assertEqual(set(CaptchaChallenge.Kind.values), expected_categories)
        self.assertEqual(set(CAPTCHA_LOCAL_ASSETS), expected_categories)
        self.assertEqual(sum(len(files) for files in CAPTCHA_LOCAL_ASSETS.values()), 6)
        self.assertEqual(len(CAPTCHA_LOCAL_ASSETS["bike"]), 2)

        for kind, filenames in CAPTCHA_LOCAL_ASSETS.items():
            with self.subTest(kind=kind):
                for filename in filenames:
                    self.assertGreater(len(_captcha_asset_bytes(filename)), 10_000)
                with patch("accounts.captcha._local_image_tile", wraps=_local_image_tile) as image_mock:
                    media = _render_grid(kind, [1, 5, 9])
                self.assertTrue(media.startswith("data:image/jpeg;base64,"))
                self.assertEqual(image_mock.call_count, 16)
                self.assertTrue(
                    all(call.args[0] in expected_categories for call in image_mock.call_args_list)
                )

    @override_settings(CAPTCHA_ENABLED=True)
    @patch(
        "accounts.captcha._render_grid",
        side_effect=RuntimeError("raster renderer unavailable"),
    )
    @patch("accounts.captcha.secrets.choice", return_value="package")
    def test_svg_fallback_embeds_a_bundled_gallery_image(
        self, _mock_choice, _mock_renderer
    ):
        import base64

        _challenge, media, _answer = create_captcha_challenge("register")
        self.assertTrue(media.startswith("data:image/svg+xml;base64,"))
        svg = base64.b64decode(media.split(",", 1)[1])
        self.assertIn(b"data:image/jpeg;base64,", svg)
        self.assertEqual(svg.count(b'<image href="data:image/jpeg;base64,'), 16)

    @override_settings(
        CAPTCHA_ENABLED=True,
        GOOGLE_RECAPTCHA_SITE_KEY="public-site-key",
        GOOGLE_RECAPTCHA_SECRET_KEY="server-secret-key",
        GOOGLE_RECAPTCHA_ALLOWED_HOSTNAMES=("frontend.example.test",),
        DEBUG=False,
    )
    @patch("accounts.google_captcha.requests.post")
    def test_google_session_is_action_bound_expires_and_cannot_be_reused(
        self, mock_post
    ):
        session_id = self._create_google_session("register")

        wrong_action = self.client.post(
            self.verify_url,
            {
                "provider": "google_recaptcha_v2",
                "action": "bid",
                "challenge": session_id,
                "token": "google-token",
            },
            format="json",
        )
        self.assertEqual(wrong_action.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(wrong_action.json()["error"]["code"], "captcha_invalid")
        mock_post.assert_not_called()

        GoogleCaptchaSession.objects.filter(pk=session_id).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )
        expired = self.client.post(
            self.verify_url,
            {
                "provider": "google_recaptcha_v2",
                "action": "register",
                "challenge": session_id,
                "token": "google-token",
            },
            format="json",
        )
        self.assertEqual(expired.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(expired.json()["error"]["code"], "captcha_expired")
        mock_post.assert_not_called()

        session_id = self._create_google_session("register")
        mock_post.return_value = self._google_success_response()
        first = self.client.post(
            self.verify_url,
            {
                "provider": "google_recaptcha_v2",
                "action": "register",
                "challenge": session_id,
                "token": "one-use-google-token",
            },
            format="json",
        )
        self.assertEqual(first.status_code, status.HTTP_200_OK, first.data)

        replay = self.client.post(
            self.verify_url,
            {
                "provider": "google_recaptcha_v2",
                "action": "register",
                "challenge": session_id,
                "token": "another-google-token",
            },
            format="json",
        )
        self.assertEqual(replay.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(replay.json()["error"]["code"], "captcha_invalid")

    @override_settings(
        CAPTCHA_ENABLED=True,
        CAPTCHA_PROVIDER="google_recaptcha_v2",
        CAPTCHA_FALLBACK_ENABLED=True,
        GOOGLE_RECAPTCHA_SITE_KEY="public-site-key",
        GOOGLE_RECAPTCHA_SECRET_KEY="server-secret-key",
        GOOGLE_RECAPTCHA_ALLOWED_HOSTNAMES=("frontend.example.test",),
        DEBUG=False,
    )
    @patch("accounts.google_captcha.requests.post")
    def test_google_token_is_verified_server_side_and_issues_one_time_proof(
        self, mock_post
    ):
        mock_post.return_value = self._google_success_response()
        session_id = self._create_google_session("register")

        response = self.client.post(
            self.verify_url,
            {
                "provider": "google_recaptcha_v2",
                "action": "register",
                "challenge": session_id,
                "token": "google-response-token",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["provider"], "google_recaptcha_v2")
        self.assertTrue(response.data["token"])
        self.assertEqual(response.data["expires_in"], 300)

        kwargs = mock_post.call_args.kwargs
        self.assertEqual(
            kwargs["data"],
            {
                "secret": "server-secret-key",
                "response": "google-response-token",
            },
        )
        self.assertEqual(kwargs["timeout"], 4.0)
        self.assertNotIn("remoteip", kwargs["data"])

        proof = CaptchaProof.objects.get()
        self.assertNotEqual(proof.proof_digest, response.data["token"])
        self.assertEqual(proof.action, "register")
        self.assertEqual(proof.provider, "google_recaptcha_v2")

        consume_captcha_proof(response.data["token"], "register")
        proof.refresh_from_db()
        self.assertIsNotNone(proof.consumed_at)
        with self.assertRaises(ServiceCaptchaInvalid):
            consume_captcha_proof(response.data["token"], "register")

    @override_settings(
        CAPTCHA_ENABLED=True,
        GOOGLE_RECAPTCHA_SITE_KEY="public-site-key",
        GOOGLE_RECAPTCHA_SECRET_KEY="server-secret-key",
        GOOGLE_RECAPTCHA_ALLOWED_HOSTNAMES=("frontend.example.test",),
        DEBUG=False,
    )
    @patch("accounts.google_captcha.requests.post")
    def test_invalid_google_response_is_rejected(self, mock_post):
        response_from_google = Mock()
        response_from_google.raise_for_status.return_value = None
        response_from_google.json.return_value = {
            "success": False,
            "error-codes": ["invalid-input-response"],
        }
        mock_post.return_value = response_from_google
        session_id = self._create_google_session("register")

        response = self.client.post(
            self.verify_url,
            {
                "provider": "google_recaptcha_v2",
                "action": "register",
                "challenge": session_id,
                "token": "invalid-google-token",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json()["error"]["code"], "captcha_invalid")
        self.assertEqual(CaptchaProof.objects.count(), 0)

    @override_settings(
        CAPTCHA_ENABLED=True,
        GOOGLE_RECAPTCHA_SITE_KEY="public-site-key",
        GOOGLE_RECAPTCHA_SECRET_KEY="server-secret-key",
        GOOGLE_RECAPTCHA_ALLOWED_HOSTNAMES=("frontend.example.test",),
        DEBUG=False,
    )
    @patch("accounts.google_captcha.requests.post")
    def test_google_hostname_must_match_allowlist(self, mock_post):
        mock_post.return_value = self._google_success_response(
            hostname="attacker.example.test"
        )
        session_id = self._create_google_session("register")

        response = self.client.post(
            self.verify_url,
            {
                "provider": "google_recaptcha_v2",
                "action": "register",
                "challenge": session_id,
                "token": "google-token-wrong-host",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json()["error"]["code"], "captcha_invalid")
        self.assertEqual(CaptchaProof.objects.count(), 0)

    @override_settings(
        CAPTCHA_ENABLED=True,
        CAPTCHA_PROVIDER="google_recaptcha_v2",
        CAPTCHA_FALLBACK_ENABLED=True,
        GOOGLE_RECAPTCHA_SITE_KEY="public-site-key",
        GOOGLE_RECAPTCHA_SECRET_KEY="server-secret-key",
        GOOGLE_RECAPTCHA_ALLOWED_HOSTNAMES=("frontend.example.test",),
        DEBUG=False,
    )
    @patch(
        "accounts.google_captcha.requests.post",
        side_effect=requests.Timeout("provider timeout"),
    )
    def test_google_outage_returns_503_and_local_fallback_remains_available(
        self, _mock_post
    ):
        session_id = self._create_google_session("register")
        failed = self.client.post(
            self.verify_url,
            {
                "provider": "google_recaptcha_v2",
                "action": "register",
                "challenge": session_id,
                "token": "google-token",
            },
            format="json",
        )
        self.assertEqual(
            failed.status_code,
            status.HTTP_503_SERVICE_UNAVAILABLE,
            failed.data,
        )
        self.assertEqual(
            failed.json()["error"]["code"],
            "captcha_provider_unavailable",
        )

        challenge, media, answer = create_captcha_challenge("register")
        with patch(
            "accounts.captcha_views.create_captcha_challenge",
            return_value=(challenge, media, answer),
        ):
            fallback = self.client.post(
                self.challenge_url,
                {"action": "register", "provider": "vaka_image"},
                format="json",
            )

        self.assertEqual(fallback.status_code, status.HTTP_200_OK, fallback.data)
        self.assertEqual(fallback.data["provider"], "vaka_image")
        self.assertEqual(fallback.data["challenge"], str(challenge.pk))
        self.assertTrue(fallback.data["media"].startswith("data:image/"))

        verified_fallback = self.client.post(
            self.verify_url,
            {
                "provider": "vaka_image",
                "action": "register",
                "challenge": str(challenge.pk),
                "answer": answer,
            },
            format="json",
        )
        self.assertEqual(
            verified_fallback.status_code, status.HTTP_200_OK, verified_fallback.data
        )
        self.assertEqual(verified_fallback.data["provider"], "vaka_image")

    @override_settings(
        CAPTCHA_ENABLED=True,
        CAPTCHA_PROVIDER="google_recaptcha_v2",
        CAPTCHA_FALLBACK_ENABLED=True,
        GOOGLE_RECAPTCHA_SITE_KEY="",
        GOOGLE_RECAPTCHA_SECRET_KEY="",
    )
    def test_missing_google_configuration_uses_local_fallback(self):
        response = self.client.post(
            self.challenge_url,
            {"action": "register"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["provider"], "vaka_image")
        self.assertIn("challenge", response.data)
        self.assertIn("media", response.data)

    @override_settings(
        CAPTCHA_ENABLED=True,
        CAPTCHA_PROVIDER="google_recaptcha_v2",
        CAPTCHA_FALLBACK_ENABLED=True,
        GOOGLE_RECAPTCHA_SITE_KEY="public-site-key",
        GOOGLE_RECAPTCHA_SECRET_KEY="server-secret-key",
        GOOGLE_RECAPTCHA_ALLOWED_HOSTNAMES=(),
        DEBUG=False,
    )
    def test_missing_production_hostname_allowlist_uses_local_fallback(self):
        response = self.client.post(
            self.challenge_url,
            {"action": "register"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["provider"], "vaka_image")
        self.assertIn("media", response.data)

    @override_settings(
        CAPTCHA_ENABLED=True,
        CAPTCHA_PROVIDER="google_recaptcha_v2",
        CAPTCHA_FALLBACK_ENABLED=False,
        GOOGLE_RECAPTCHA_SITE_KEY="",
        GOOGLE_RECAPTCHA_SECRET_KEY="",
    )
    def test_missing_google_configuration_fails_closed_when_fallback_disabled(self):
        response = self.client.post(
            self.challenge_url,
            {"action": "register"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(
            response.json()["error"]["code"],
            "captcha_provider_unavailable",
        )

    @override_settings(CAPTCHA_ENABLED=True)
    def test_audio_and_unknown_fields_are_rejected(self):
        for payload in (
            {"action": "register", "audio": True},
            {"action": "register", "audio": False},
            {"action": "admin"},
        ):
            response = self.client.post(
                self.challenge_url,
                payload,
                format="json",
            )
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @override_settings(CAPTCHA_ENABLED=True)
    def test_local_fallback_rejects_wrong_answer_and_tracks_attempts(self):
        challenge, _media, answer = create_captcha_challenge("register")
        wrong_answer = "0" if answer != "0" else "1"

        response = self.client.post(
            self.verify_url,
            {
                "provider": "vaka_image",
                "action": "register",
                "challenge": str(challenge.pk),
                "answer": wrong_answer,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json()["error"]["code"], "captcha_invalid")
        challenge.refresh_from_db()
        self.assertEqual(challenge.attempts, 1)

    @override_settings(CAPTCHA_ENABLED=True)
    def test_local_fallback_rejects_expired_challenge(self):
        challenge, _media, answer = create_captcha_challenge("register")
        CaptchaChallenge.objects.filter(pk=challenge.pk).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )

        response = self.client.post(
            self.verify_url,
            {
                "provider": "vaka_image",
                "action": "register",
                "challenge": str(challenge.pk),
                "answer": answer,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json()["error"]["code"], "captcha_expired")

    @override_settings(CAPTCHA_ENABLED=True)
    @patch(
        "accounts.captcha._render_grid",
        side_effect=RuntimeError("raster renderer unavailable"),
    )
    def test_local_fallback_uses_svg_if_png_rendering_fails(self, _mock_renderer):
        challenge, media, _answer = create_captcha_challenge("register")
        self.assertIsNotNone(challenge.pk)
        self.assertTrue(media.startswith("data:image/svg+xml;base64,"))

    @override_settings(CAPTCHA_ENABLED=True)
    def test_local_fallback_proof_is_bound_to_action(self):
        challenge, _media, answer = create_captcha_challenge("bid")

        response = self.client.post(
            self.verify_url,
            {
                "provider": "vaka_image",
                "action": "register",
                "challenge": str(challenge.pk),
                "answer": answer,
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json()["error"]["code"], "captcha_invalid")

    @override_settings(
        CAPTCHA_ENABLED=True,
        GOOGLE_RECAPTCHA_SITE_KEY="public-site-key",
        GOOGLE_RECAPTCHA_SECRET_KEY="server-secret-key",
        GOOGLE_RECAPTCHA_ALLOWED_HOSTNAMES=("frontend.example.test",),
        DEBUG=False,
    )
    def test_registration_requires_google_proof_and_consumes_it(self):
        Role.objects.get_or_create(
            code="EMPLOYER",
            defaults={"name": "Employer"},
        )
        payload = {
            "phone": "09121112223",
            "password": "Strong-test-password-123!",
            "password_confirm": "Strong-test-password-123!",
        }

        missing = self.client.post(
            "/api/auth/register/",
            payload,
            format="json",
        )
        self.assertEqual(missing.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(missing.json()["error"]["code"], "captcha_required")
        self.assertFalse(User.objects.filter(phone=payload["phone"]).exists())

        proof = self._get_google_proof("register")
        with patch("accounts.views.send_otp"):
            created = self.client.post(
                "/api/auth/register/",
                payload,
                format="json",
                HTTP_X_CAPTCHA_TOKEN=proof,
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
            HTTP_X_CAPTCHA_TOKEN=proof,
        )
        self.assertEqual(replay.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(replay.json()["error"]["code"], "captcha_invalid")

    @override_settings(
        CAPTCHA_ENABLED=True,
        GOOGLE_RECAPTCHA_SITE_KEY="public-site-key",
        GOOGLE_RECAPTCHA_SECRET_KEY="server-secret-key",
        GOOGLE_RECAPTCHA_ALLOWED_HOSTNAMES=("frontend.example.test",),
        DEBUG=False,
    )
    def test_password_login_accepts_google_proof(self):
        user = User.objects.create_user(
            phone="09121112227",
            full_name="Login CAPTCHA user",
            password="Strong-test-password-123!",
            phone_verified_at=timezone.now(),
        )
        proof = self._get_google_proof("password")

        response = self.client.post(
            "/api/auth/login/password/",
            {
                "phone": user.phone,
                "password": "Strong-test-password-123!",
            },
            format="json",
            HTTP_X_CAPTCHA_TOKEN=proof,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertIn("access", response.data)

    @override_settings(
        CAPTCHA_ENABLED=True,
        GOOGLE_RECAPTCHA_SITE_KEY="public-site-key",
        GOOGLE_RECAPTCHA_SECRET_KEY="server-secret-key",
        GOOGLE_RECAPTCHA_ALLOWED_HOSTNAMES=("frontend.example.test",),
        DEBUG=False,
    )
    def test_bid_submission_accepts_google_proof(self):
        from datetime import timedelta

        from accounts.models import ExecutorProfile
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
            description="Task for CAPTCHA bid integration test.",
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

        proof = self._get_google_proof("bid")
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
            HTTP_X_CAPTCHA_TOKEN=proof,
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

    @override_settings(
        CAPTCHA_ENABLED=True,
        CAPTCHA_PROVIDER="google_recaptcha_v2",
        GOOGLE_RECAPTCHA_SITE_KEY="public-site-key",
        GOOGLE_RECAPTCHA_SECRET_KEY="server-secret-key",
    )
    @patch.object(
        ScopedRateThrottle,
        "THROTTLE_RATES",
        {
            "captcha_generate": "1/min",
            "captcha_verify": "20/min",
        },
    )
    def test_captcha_generation_returns_standard_429_and_retry_after(self):
        payload = {"action": "register"}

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
                "url": (
                    "https://api.example.test/api/auth/register/"
                    "?token=secret#private"
                ),
                "data": {"password": "secret-password", "phone": "09120000000"},
                "query_string": "token=secret",
                "headers": {
                    "Authorization": "Bearer abc.def.ghi",
                    "X-Captcha-Token": "captcha-proof",
                    "Content-Type": "application/json",
                    "X-Forwarded-For": "192.0.2.1",
                },
                "cookies": {"sessionid": "session-secret"},
            },
            "user": {
                "id": "private-user-id",
                "email": "private@example.test",
                "username": "private-user",
                "ip_address": "192.0.2.1",
            },
            "extra": {"password": "secret-password", "safe_context": "ok"},
        }

        cleaned = scrub_sentry_event(event)

        self.assertNotIn("data", cleaned["request"])
        self.assertNotIn("query_string", cleaned["request"])
        self.assertNotIn("cookies", cleaned["request"])
        self.assertEqual(cleaned["request"]["headers"]["Authorization"], "[Filtered]")
        self.assertEqual(cleaned["request"]["headers"]["X-Captcha-Token"], "[Filtered]")
        self.assertEqual(cleaned["request"]["headers"]["Content-Type"], "application/json")
        self.assertNotIn("X-Forwarded-For", cleaned["request"]["headers"])
        self.assertEqual(
            cleaned["user"],
            {"id": "private-user-id"},
        )
        self.assertEqual(
            cleaned["request"]["url"],
            "https://api.example.test/api/auth/register/",
        )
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
