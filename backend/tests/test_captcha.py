from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.captcha import CaptchaThrottle, digest, issue
from accounts.models import CaptchaTicket, User


class CaptchaTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def verify(self, challenge, answer):
        return self.client.post("/api/auth/captcha/verify/", {
            "challenge": challenge, "answer": answer,
        }, format="json")

    def test_challenges_return_no_answer_and_cannot_be_replayed(self):
        for audio in [False, True]:
            response = self.client.post("/api/auth/captcha/", {
                "action": "register", "audio": audio,
            }, format="json")
            self.assertEqual(response.status_code, 200)
            body = response.json()
            self.assertEqual(set(body), {"challenge", "kind", "media"})
            self.assertTrue(body["media"].startswith("data:audio/" if audio else "data:image/"))
            challenge = body["challenge"]
            answer = CaptchaTicket.objects.get(pk=digest(challenge)).answer
            proof = self.verify(challenge, answer).json()["token"]
            self.assertEqual(self.verify(challenge, answer).status_code, 400)
            self.assertEqual(self.verify(proof, answer).status_code, 400)
            self.assertTrue(CaptchaTicket.objects.filter(pk=digest(proof), action="register").exists())

    def test_wrong_and_expired_challenges(self):
        challenge = issue("register", "1,5,9")
        self.assertEqual(self.verify(challenge, "5").status_code, 400)
        self.assertEqual(self.verify(challenge, "1,5,9").status_code, 400)
        expired = issue("register", "1,2")
        CaptchaTicket.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.verify(expired, "1,2").status_code, 400)

    def test_guards_run_before_payload_validation(self):
        user = User.objects.create_user(phone="09121111111", password="Example123!")
        self.client.force_authenticate(user=user)
        for path, action in [
            ("/api/auth/register/", "register"),
            ("/api/auth/login/otp/send/", "otp"),
            ("/api/auth/login/password/", "password"),
            ("/api/auth/otp/resend/", "resend"),
            ("/api/offers/bids/", "bid"),
        ]:
            def post(token):
                return self.client.post(path, {}, format="json", HTTP_X_CAPTCHA_TOKEN=token)

            token = issue(action)
            self.assertNotEqual(post(token).json()["error"]["code"], "captcha_invalid")
            for bad in ["", token, issue(action, "1,2"), issue("other")]:
                self.assertEqual(post(bad).json()["error"]["code"], "captcha_invalid")

    def test_expired_proof(self):
        token = issue("register")
        CaptchaTicket.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        response = self.client.post("/api/auth/register/", {}, HTTP_X_CAPTCHA_TOKEN=token)
        self.assertEqual(response.json()["error"]["code"], "captcha_invalid")

    @override_settings(CORS_ALLOWED_ORIGINS=["http://localhost:3000"])
    @patch.object(CaptchaThrottle, "rate", "1/min")
    def test_retry_after_visible_to_frontend(self):
        self.verify("x" * 43, "1")
        response = self.client.post("/api/auth/captcha/", {"action": "register"},
                                    HTTP_ORIGIN="http://localhost:3000")
        self.assertEqual(response.status_code, 429)
        self.assertGreater(int(response["Retry-After"]), 0)
        self.assertIn("retry-after", response["Access-Control-Expose-Headers"].lower())
