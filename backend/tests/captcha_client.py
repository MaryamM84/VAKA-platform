from rest_framework.test import APIClient

from accounts.captcha import issue


class VerifiedClient(APIClient):
    """Supply fresh proofs for business-logic tests; CAPTCHA tests use APIClient."""

    def post(self, path, *args, **kwargs):
        action = {
            "/api/auth/register/": "register",
            "/api/auth/login/password/": "password",
            "/api/auth/login/otp/send/": "otp",
            "/api/auth/otp/resend/": "resend",
            "/api/offers/bids/": "bid",
        }.get(path)
        if action and "HTTP_X_CAPTCHA_TOKEN" not in kwargs:
            kwargs["HTTP_X_CAPTCHA_TOKEN"] = issue(action)
        return super().post(path, *args, **kwargs)
