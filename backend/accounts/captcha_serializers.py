"""Serializers for the provider-neutral CAPTCHA API."""

from rest_framework import serializers

from .models import CaptchaChallenge


GOOGLE_PROVIDER = "google_recaptcha_v2"
LOCAL_PROVIDER = "vaka_image"
CAPTCHA_PROVIDER_CHOICES = (
    (GOOGLE_PROVIDER, "Google reCAPTCHA v2 Checkbox"),
    (LOCAL_PROVIDER, "VAKA image fallback"),
)

AUTH_CAPTCHA_ACTION_CHOICES = (
    (CaptchaChallenge.Action.REGISTER, "Registration"),
    (CaptchaChallenge.Action.PASSWORD, "Password login"),
    (CaptchaChallenge.Action.OTP, "Request login OTP"),
    (CaptchaChallenge.Action.RESEND, "Resend OTP"),
)


class StrictCaptchaInputMixin:
    """Reject undocumented fields instead of silently ignoring client mistakes."""

    def to_internal_value(self, data):
        if not hasattr(data, "keys"):
            raise serializers.ValidationError("Expected a JSON object.")
        unknown = set(data.keys()) - set(self.fields.keys())
        if unknown:
            raise serializers.ValidationError({
                name: ["This field is not accepted."]
                for name in sorted(unknown)
            })
        return super().to_internal_value(data)


class CaptchaChallengeRequestSerializer(
    StrictCaptchaInputMixin,
    serializers.Serializer,
):
    action = serializers.ChoiceField(choices=AUTH_CAPTCHA_ACTION_CHOICES)
    provider = serializers.ChoiceField(
        choices=CAPTCHA_PROVIDER_CHOICES,
        required=False,
        help_text=(
            "Omit to use the configured primary provider. Use vaka_image only "
            "when the frontend needs the local fallback."
        ),
    )


class CaptchaChallengeResponseSerializer(serializers.Serializer):
    provider = serializers.ChoiceField(choices=CAPTCHA_PROVIDER_CHOICES)
    action = serializers.ChoiceField(choices=AUTH_CAPTCHA_ACTION_CHOICES)
    challenge = serializers.CharField()
    site_key = serializers.CharField(required=False)
    fallback_available = serializers.BooleanField()
    kind = serializers.ChoiceField(
        choices=CaptchaChallenge.Kind.choices,
        required=False,
    )
    media = serializers.CharField(required=False)


class CaptchaVerifyRequestSerializer(
    StrictCaptchaInputMixin,
    serializers.Serializer,
):
    provider = serializers.ChoiceField(
        choices=CAPTCHA_PROVIDER_CHOICES,
        default=GOOGLE_PROVIDER,
    )
    action = serializers.ChoiceField(choices=AUTH_CAPTCHA_ACTION_CHOICES)
    token = serializers.CharField(
        max_length=4096,
        required=False,
        trim_whitespace=True,
        write_only=True,
        help_text="Google g-recaptcha-response token.",
    )
    challenge = serializers.CharField(max_length=36, required=False)
    answer = serializers.RegexField(
        regex=r"^(?:[0-9]|1[0-5])(?:,(?:[0-9]|1[0-5])){0,15}$",
        max_length=47,
        required=False,
        trim_whitespace=True,
    )

    def validate(self, attrs):
        provider = attrs["provider"]
        if provider == GOOGLE_PROVIDER:
            if not attrs.get("token"):
                raise serializers.ValidationError(
                    {"token": ["This field is required for Google reCAPTCHA."]}
                )
            if not attrs.get("challenge"):
                raise serializers.ValidationError(
                    {"challenge": ["This field is required for Google CAPTCHA sessions."]}
                )
            if attrs.get("answer"):
                raise serializers.ValidationError(
                    "Do not send a local image answer with a Google token."
                )
        else:
            if not attrs.get("challenge") or not attrs.get("answer"):
                raise serializers.ValidationError({
                    "challenge": ["Challenge and answer are required for fallback."],
                    "answer": ["Challenge and answer are required for fallback."],
                })
            if attrs.get("token"):
                raise serializers.ValidationError(
                    "Do not send a Google token with the local image fallback."
                )
            indexes = [int(item) for item in attrs["answer"].split(",")]
            if indexes != sorted(set(indexes)):
                raise serializers.ValidationError({
                    "answer": ["Select unique cell indexes in ascending order."]
                })
            if attrs["answer"] != ",".join(str(item) for item in indexes):
                raise serializers.ValidationError({
                    "answer": ["Use comma-separated ASCII indexes."]
                })
        return attrs


class CaptchaVerifyResponseSerializer(serializers.Serializer):
    token = serializers.CharField()
    expires_in = serializers.IntegerField()
    provider = serializers.ChoiceField(choices=CAPTCHA_PROVIDER_CHOICES)
