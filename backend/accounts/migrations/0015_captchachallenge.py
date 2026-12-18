# Generated for VAKA image-only CAPTCHA challenges.
import uuid

from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0014_workerverificationidentity"),
    ]

    operations = [
        migrations.CreateModel(
            name="CaptchaChallenge",
            fields=[
                (
                    "challenge_id",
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
                    "kind",
                    models.CharField(
                        choices=[
                            ("light", "Traffic lights"),
                            ("bike", "Bicycles"),
                        ],
                        max_length=8,
                    ),
                ),
                ("answer_digest", models.CharField(max_length=64)),
                ("attempts", models.PositiveSmallIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("expires_at", models.DateTimeField(db_index=True)),
                ("solved_at", models.DateTimeField(blank=True, null=True)),
                (
                    "proof_digest",
                    models.CharField(
                        blank=True,
                        max_length=64,
                        null=True,
                        unique=True,
                    ),
                ),
                ("proof_expires_at", models.DateTimeField(blank=True, null=True)),
                ("consumed_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "db_table": "captcha_challenges",
                "indexes": [
                    models.Index(fields=["created_at"], name="captcha_created_idx"),
                    models.Index(
                        fields=["action", "expires_at"],
                        name="captcha_action_exp_idx",
                    ),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=Q(attempts__lte=5),
                        name="ck_captcha_attempts_max_5",
                    ),
                    models.CheckConstraint(
                        condition=Q(kind__in=["light", "bike"]),
                        name="ck_captcha_image_kind",
                    ),
                    models.CheckConstraint(
                        condition=Q(
                            action__in=[
                                "register",
                                "password",
                                "otp",
                                "resend",
                                "bid",
                            ]
                        ),
                        name="ck_captcha_action",
                    ),
                ],
            },
        ),
    ]
