"""One-attempt puzzles and action-specific, single-use verification tickets."""
import base64
import hashlib
import io
import math
import secrets
import wave
from datetime import timedelta
from pathlib import Path

from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from PIL import Image, ImageOps
from rest_framework import serializers
from rest_framework.exceptions import APIException
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from .models import CaptchaTicket

CAPTCHA_HEADER = OpenApiParameter(
    "X-Captcha-Token", str, OpenApiParameter.HEADER, required=True,
    description="Single-use proof from /api/auth/captcha/verify/ for this action.",
)
ACTIONS = ("register", "password", "otp", "resend", "bid")
TTL = 120
rng = secrets.SystemRandom()


class InvalidCaptcha(APIException):
    status_code = 400
    default_code = "captcha_invalid"
    default_detail = "Captcha expired or invalid."


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def issue(action, answer=""):
    token = secrets.token_urlsafe(32)
    CaptchaTicket.objects.create(
        digest=digest(token), action=action, answer=answer,
        expires_at=timezone.now() + timedelta(seconds=TTL),
    )
    return token


def require_captcha(request, action):
    token = request.headers.get("X-Captcha-Token")
    if not token or len(token) != 43:
        raise InvalidCaptcha()
    # Checking the affected row count prevents concurrent replay across workers.
    deleted, _ = CaptchaTicket.objects.filter(
        digest=digest(token), action=action, answer="", expires_at__gt=timezone.now(),
    ).delete()
    if not deleted:
        raise InvalidCaptcha()


def image_puzzle():
    # Coordinates are for the square crops below, indexed from the top left.
    subject, zoom, targets = rng.choice([
        ("light", 1.10, [1, 5, 9]),
        ("bike", 1.26, [5, 6, 8, 9, 10, 11, 12, 13, 14, 15]),
    ])
    with Image.open(Path(__file__).parent / "captcha_assets" / f"{subject}.png") as src:
        side = round(src.width / zoom)
        x = (src.width - side) // 2 if subject == "bike" else 0
        y = round(src.height * 0.062) if subject == "bike" else 0
        photo = src.crop((x, y, x + side, y + side)).convert("RGB").resize((640, 640))

    def tile(index):
        x, y = index % 4 * 160, index // 4 * 160
        return (x, y, x + 160, y + 160)

    # Move subject fragments to unpredictable cells, keeping the rest of the scene.
    positions = sorted(rng.sample(range(16), len(targets)))
    for old, new in zip(sorted(set(targets) - set(positions)),
                        sorted(set(positions) - set(targets))):
        a, b = tile(old), tile(new)
        first = photo.crop(a)
        photo.paste(photo.crop(b), a)
        photo.paste(first, b)
    if rng.choice([True, False]):
        photo = ImageOps.mirror(photo)
        positions = sorted(i ^ 3 for i in positions)
    output = io.BytesIO()
    photo.save(output, "JPEG", quality=rng.randint(80, 90))
    return subject, "image/jpeg", output.getvalue(), ",".join(map(str, positions))


def audio_puzzle():
    # Four short groups of chimes, with a pause between groups.
    digits = [rng.randint(1, 5) for _ in range(4)]
    samples = bytearray()
    for count in digits:
        frequency = rng.randint(480, 810)
        for _ in range(count):
            samples.extend(
                round(128 + 85 * math.sin(2 * math.pi * frequency * i / 8000)
                      * math.exp(-i / 550)) for i in range(1600)
            )
            samples.extend(b"\x80" * 1400)
        samples.extend(b"\x80" * 6200)
    output = io.BytesIO()
    with wave.open(output, "wb") as track:
        track.setparams((1, 1, 8000, 0, "NONE", "NONE"))
        track.writeframes(samples)
    return "audio", "audio/wav", output.getvalue(), "".join(map(str, digits))


class ChallengeInput(serializers.Serializer):
    action = serializers.ChoiceField(choices=ACTIONS)
    audio = serializers.BooleanField(default=False)


class VerifyInput(serializers.Serializer):
    challenge = serializers.RegexField(r"^[A-Za-z0-9_-]{43}$")
    answer = serializers.RegexField(r"^[0-9,]{1,48}$")


class CaptchaThrottle(AnonRateThrottle):
    scope = "captcha"
    rate = "15/min"


class ChallengeView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [CaptchaThrottle]

    @extend_schema(request=ChallengeInput, responses={200: dict})
    def post(self, request):
        data = ChallengeInput(data=request.data)
        data.is_valid(raise_exception=True)
        CaptchaTicket.objects.filter(expires_at__lte=timezone.now()).delete()
        kind, mime, body, answer = (
            audio_puzzle() if data.validated_data["audio"] else image_puzzle()
        )
        return Response({
            "challenge": issue(data.validated_data["action"], answer),
            "kind": kind,
            "media": f"data:{mime};base64," + base64.b64encode(body).decode(),
        }, headers={"Cache-Control": "no-store"})


class VerifyView(ChallengeView):
    @extend_schema(request=VerifyInput, responses={200: dict})
    def post(self, request):
        data = VerifyInput(data=request.data)
        data.is_valid(raise_exception=True)
        ticket = CaptchaTicket.objects.filter(
            digest=digest(data.validated_data["challenge"]),
            expires_at__gt=timezone.now(),
        ).exclude(answer="").first()
        if not ticket or not ticket.delete()[0]:
            raise InvalidCaptcha()
        if not secrets.compare_digest(ticket.answer, data.validated_data["answer"]):
            raise InvalidCaptcha()
        return Response({"token": issue(ticket.action), "expires_in": TTL},
                        headers={"Cache-Control": "no-store"})
