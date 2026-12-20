# Generated for Google reCAPTCHA v2 proof persistence.
import uuid

from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0015_captchachallenge"),
    ]

    operations = [
        migrations.CreateModel(
            name="CaptchaProof",
            fields=[
                (
                    "proof_id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "action",
                    models.CharField(
                        choices=[
                            ("register", "Registration"),
                            ("password", "Password login"),
                            ("otp", "Request login OTP"),
                            ("resend", "Resend OTP"),
                            ("bid", "Submit bid"),
                        ],
                        max_length=24,
                    ),
                ),
                (
                    "provider",
                    models.CharField(
                        choices=[("google_recaptcha_v2", "Google reCAPTCHA v2")],
                        max_length=32,
                    ),
                ),
                ("proof_digest", models.CharField(max_length=64, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("expires_at", models.DateTimeField(db_index=True)),
                ("consumed_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "db_table": "captcha_proofs",
                "indexes": [
                    models.Index(
                        fields=["action", "expires_at"],
                        name="captcha_proof_action_exp_idx",
                    ),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=Q(
                            action__in=["register", "password", "otp", "resend", "bid"]
                        ),
                        name="ck_captcha_proof_action",
                    ),
                    models.CheckConstraint(
                        condition=Q(provider="google_recaptcha_v2"),
                        name="ck_captcha_proof_provider",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="GoogleCaptchaSession",
            fields=[
                (
                    "session_id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "action",
                    models.CharField(
                        choices=[
                            ("register", "Registration"),
                            ("password", "Password login"),
                            ("otp", "Request login OTP"),
                            ("resend", "Resend OTP"),
                            ("bid", "Submit bid"),
                        ],
                        max_length=24,
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("expires_at", models.DateTimeField(db_index=True)),
                ("consumed_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "db_table": "google_captcha_sessions",
                "indexes": [
                    models.Index(
                        fields=["action", "expires_at"],
                        name="google_captcha_action_exp_idx",
                    ),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=Q(
                            action__in=["register", "password", "otp", "resend", "bid"]
                        ),
                        name="ck_google_captcha_sess_action",
                    ),
                ],
            },
        ),
    ]
