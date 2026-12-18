from rest_framework import serializers

from .models import CaptchaChallenge


class StrictCaptchaInputMixin:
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
    action = serializers.ChoiceField(choices=CaptchaChallenge.Action.choices)
    # Audio CAPTCHA is intentionally unsupported by product decision.
    audio = serializers.BooleanField(required=False, default=False)

    def validate_audio(self, value):
        if value:
            raise serializers.ValidationError(
                "Audio CAPTCHA is not supported. Request an image challenge."
            )
        return False


class CaptchaChallengeResponseSerializer(serializers.Serializer):
    challenge = serializers.CharField()
    kind = serializers.ChoiceField(choices=CaptchaChallenge.Kind.choices)
    media = serializers.CharField()


class CaptchaVerifyRequestSerializer(
    StrictCaptchaInputMixin,
    serializers.Serializer,
):
    challenge = serializers.CharField(max_length=36)
    answer = serializers.RegexField(
        regex=r"^(?:[0-9]|1[0-5])(?:,(?:[0-9]|1[0-5])){0,15}$",
        max_length=47,
        trim_whitespace=True,
    )

    def validate_answer(self, value):
        indexes = [int(item) for item in value.split(",")]
        if indexes != sorted(set(indexes)):
            raise serializers.ValidationError(
                "Select unique cell indexes in ascending order."
            )
        if value != ",".join(str(item) for item in indexes):
            raise serializers.ValidationError("Use comma-separated ASCII indexes.")
        return value


class CaptchaVerifyResponseSerializer(serializers.Serializer):
    token = serializers.CharField()
    expires_in = serializers.IntegerField()
