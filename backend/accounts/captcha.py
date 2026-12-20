"""Self-hosted image fallback and one-time CAPTCHA proof support.

Google reCAPTCHA v2 is the primary provider. This module retains the VAKA
4x4 image challenge as a provider-outage fallback and consumes action-bound,
single-use proofs from either provider.
"""

import base64
import io
import secrets
from datetime import timedelta
from functools import lru_cache
from pathlib import Path
from uuid import UUID, uuid4

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac

from .models import CaptchaChallenge, CaptchaProof


CHALLENGE_TTL_SECONDS = 180
PROOF_TTL_SECONDS = 300
MAX_ATTEMPTS = 5
GRID_SIZE = 4
IMAGE_SIZE = 480
CELL_SIZE = IMAGE_SIZE // GRID_SIZE


class CaptchaError(Exception):
    """Base error for CAPTCHA verification."""


class CaptchaInvalid(CaptchaError):
    """The challenge answer or proof is invalid."""


class CaptchaExpired(CaptchaError):
    """The challenge or proof has expired."""


def _digest(salt, value):
    return salted_hmac(
        salt,
        str(value),
        secret=settings.SECRET_KEY,
        algorithm="sha256",
    ).hexdigest()


# These are the six locally supplied VAKA illustrations. The two bicycle images
# intentionally form one category; the other four files represent distinct
# categories, giving five image categories in total.
CAPTCHA_LOCAL_ASSETS = {
    "bike": ("bike_01.jpg", "bike_02.jpg"),
    "light": ("traffic_light_01.jpg",),
    "package": ("package_01.jpg",),
    "laptop": ("laptop_01.jpg",),
    "van": ("van_01.jpg",),
}


@lru_cache(maxsize=16)
def _captcha_asset_bytes(filename):
    """Read a bundled CAPTCHA image once and keep its bytes in process cache."""
    asset_path = Path(__file__).resolve().parent / "captcha_assets" / filename
    return asset_path.read_bytes()


@lru_cache(maxsize=16)
def _captcha_asset_data_uri(filename):
    encoded = base64.b64encode(_captcha_asset_bytes(filename)).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


def _local_image_tile(kind, size, rng):
    from PIL import Image, ImageOps

    filename = rng.choice(CAPTCHA_LOCAL_ASSETS[kind])
    with Image.open(io.BytesIO(_captcha_asset_bytes(filename))) as source:
        tile = ImageOps.fit(
            source.convert("RGB"),
            (size, size),
            method=Image.Resampling.LANCZOS,
        )

    if rng.choice((True, False)):
        tile = ImageOps.mirror(tile)
    angle = rng.uniform(-5.0, 5.0)
    if abs(angle) >= 0.25:
        tile = tile.rotate(
            angle,
            resample=Image.Resampling.BICUBIC,
            expand=False,
            fillcolor="#f8fafc",
        )
    return tile


def _render_grid(kind, target_indexes):
    """Render a 4x4 grid using only the six bundled VAKA illustrations."""
    from PIL import Image, ImageDraw

    rng = secrets.SystemRandom()
    image = Image.new("RGB", (IMAGE_SIZE, IMAGE_SIZE), "#e8eef5")
    draw = ImageDraw.Draw(image)

    # Every tile, including decoys, comes from the user's six local images.
    # The two bicycle illustrations are variants of the same `bike` category.
    decoys = [name for name in CAPTCHA_LOCAL_ASSETS if name != kind]
    categories = [
        kind if index in target_indexes else rng.choice(decoys)
        for index in range(16)
    ]

    for index, category in enumerate(categories):
        row, column = divmod(index, GRID_SIZE)
        x = column * CELL_SIZE
        y = row * CELL_SIZE
        tile_image = _local_image_tile(category, CELL_SIZE - 12, rng)
        image.paste(tile_image, (x + 6, y + 6))
        draw.rectangle(
            (x + 1, y + 1, x + CELL_SIZE - 2, y + CELL_SIZE - 2),
            outline="#94a3b8",
            width=2,
        )

    draw.rectangle((0, 0, IMAGE_SIZE - 1, IMAGE_SIZE - 1), outline="#475569", width=4)
    output = io.BytesIO()
    image.save(
        output,
        format="JPEG",
        quality=86,
        optimize=True,
        progressive=True,
    )
    encoded = base64.b64encode(output.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


def _render_grid_svg(kind, target_indexes):
    """Render the same image-only challenge as a dependency-light SVG wrapper."""
    rng = secrets.SystemRandom()
    decoys = [name for name in CAPTCHA_LOCAL_ASSETS if name != kind]
    categories = [
        kind if index in target_indexes else rng.choice(decoys)
        for index in range(16)
    ]
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="480" height="480" viewBox="0 0 480 480">',
        '<rect width="480" height="480" fill="#e8eef5"/>',
    ]

    for index, category in enumerate(categories):
        row, column = divmod(index, GRID_SIZE)
        x = column * CELL_SIZE
        y = row * CELL_SIZE
        filename = rng.choice(CAPTCHA_LOCAL_ASSETS[category])
        data_uri = _captcha_asset_data_uri(filename)
        clip_id = f"captcha-cell-{index}"
        parts.extend([
            f'<defs><clipPath id="{clip_id}"><rect x="{x+6}" y="{y+6}" width="{CELL_SIZE-12}" height="{CELL_SIZE-12}" rx="3"/></clipPath></defs>',
            f'<rect x="{x+1}" y="{y+1}" width="{CELL_SIZE-2}" height="{CELL_SIZE-2}" rx="4" fill="#f8fafc" stroke="#94a3b8" stroke-width="2"/>',
            f'<image href="{data_uri}" x="{x+6}" y="{y+6}" width="{CELL_SIZE-12}" height="{CELL_SIZE-12}" preserveAspectRatio="xMidYMid slice" clip-path="url(#{clip_id})"/>',
        ])

    parts.append('<rect x="1" y="1" width="478" height="478" fill="none" stroke="#475569" stroke-width="3"/>')
    parts.append('</svg>')
    encoded = base64.b64encode("".join(parts).encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


def create_captcha_challenge(action):
    """Create a short-lived image challenge. The expected answer is never returned."""
    now = timezone.now()

    # Opportunistic cleanup prevents expired challenge rows accumulating forever.
    CaptchaChallenge.objects.filter(
        created_at__lt=now - timedelta(days=1)
    ).delete()

    kind = secrets.choice(tuple(CaptchaChallenge.Kind.values))
    target_count = secrets.randbelow(3) + 3  # 3–5 target cells.
    target_indexes = sorted(secrets.SystemRandom().sample(range(16), target_count))
    answer = ",".join(str(index) for index in target_indexes)

    challenge_id = uuid4()
    try:
        media = _render_grid(kind, target_indexes)
    except Exception:
        # The local SVG renderer is independent of Pillow and any external provider.
        media = _render_grid_svg(kind, target_indexes)

    challenge = CaptchaChallenge.objects.create(
        challenge_id=challenge_id,
        action=action,
        kind=kind,
        answer_digest=_digest(
            "vaka.captcha.answer.v1",
            f"{challenge_id}:{answer}:{action}:{kind}",
        ),
        expires_at=now + timedelta(
            seconds=getattr(settings, "CAPTCHA_CHALLENGE_TTL_SECONDS", CHALLENGE_TTL_SECONDS)
        ),
    )
    return challenge, media, answer


def verify_captcha_answer(challenge_id, answer, expected_action=None):
    """Verify a row-major answer and issue a single-use proof token."""
    try:
        challenge_uuid = UUID(str(challenge_id))
    except (TypeError, ValueError, AttributeError):
        raise CaptchaInvalid("CAPTCHA challenge is invalid.") from None

    now = timezone.now()
    error = None
    proof_token = None

    with transaction.atomic():
        challenge = (
            CaptchaChallenge.objects.select_for_update()
            .filter(pk=challenge_uuid)
            .first()
        )

        if challenge is None:
            error = CaptchaInvalid("CAPTCHA challenge is invalid.")
        elif challenge.expires_at <= now:
            error = CaptchaExpired("CAPTCHA challenge has expired.")
        elif expected_action and challenge.action != expected_action:
            error = CaptchaInvalid("CAPTCHA challenge is not valid for this action.")
        elif challenge.solved_at is not None:
            error = CaptchaInvalid("CAPTCHA challenge has already been used.")
        elif challenge.attempts >= getattr(settings, "CAPTCHA_MAX_ATTEMPTS", MAX_ATTEMPTS):
            error = CaptchaInvalid("CAPTCHA challenge is invalid.")
        else:
            expected_digest = _digest(
                "vaka.captcha.answer.v1",
                f"{challenge.challenge_id}:{answer}:{challenge.action}:{challenge.kind}",
            )
            if not constant_time_compare(challenge.answer_digest, expected_digest):
                challenge.attempts += 1
                fields = ["attempts"]
                if challenge.attempts >= getattr(settings, "CAPTCHA_MAX_ATTEMPTS", MAX_ATTEMPTS):
                    challenge.expires_at = now
                    fields.append("expires_at")
                challenge.save(update_fields=fields)
                error = CaptchaInvalid("CAPTCHA answer is incorrect.")
            else:
                proof_token = secrets.token_urlsafe(32)
                challenge.solved_at = now
                challenge.proof_digest = _digest(
                    "vaka.captcha.proof.v1",
                    proof_token,
                )
                challenge.proof_expires_at = now + timedelta(
                    seconds=getattr(settings, "CAPTCHA_PROOF_TTL_SECONDS", PROOF_TTL_SECONDS)
                )
                challenge.save(
                    update_fields=[
                        "solved_at",
                        "proof_digest",
                        "proof_expires_at",
                    ]
                )

    if error is not None:
        raise error

    return proof_token, getattr(
        settings, "CAPTCHA_PROOF_TTL_SECONDS", PROOF_TTL_SECONDS
    )



def issue_external_captcha_proof(action, provider):
    """Issue a VAKA one-time proof after an external provider verifies a token."""
    proof_token = secrets.token_urlsafe(32)
    expires_in = getattr(
        settings, "CAPTCHA_PROOF_TTL_SECONDS", PROOF_TTL_SECONDS
    )
    now = timezone.now()
    CaptchaProof.objects.filter(
        expires_at__lt=now - timedelta(days=1)
    ).delete()
    CaptchaProof.objects.create(
        action=action,
        provider=provider,
        proof_digest=_digest("vaka.captcha.proof.v1", proof_token),
        expires_at=now + timedelta(seconds=expires_in),
    )
    return proof_token, expires_in


def consume_captcha_proof(token, expected_action):
    """Atomically consume a proof for exactly one protected POST action."""
    if not token or len(token) > 256:
        raise CaptchaInvalid("CAPTCHA proof is invalid.")

    proof_digest = _digest("vaka.captcha.proof.v1", token)
    now = timezone.now()

    with transaction.atomic():
        external_proof = (
            CaptchaProof.objects.select_for_update()
            .filter(proof_digest=proof_digest)
            .first()
        )
        if external_proof is not None:
            if external_proof.consumed_at is not None:
                raise CaptchaInvalid("CAPTCHA proof is invalid.")
            if external_proof.expires_at <= now:
                raise CaptchaExpired("CAPTCHA proof has expired.")
            if external_proof.action != expected_action:
                raise CaptchaInvalid("CAPTCHA proof is not valid for this action.")

            external_proof.consumed_at = now
            external_proof.save(update_fields=["consumed_at"])
            return

        # Keep local image CAPTCHA proofs working as the provider-outage fallback.
        challenge = (
            CaptchaChallenge.objects.select_for_update()
            .filter(proof_digest=proof_digest)
            .first()
        )

        if challenge is None or challenge.consumed_at is not None:
            raise CaptchaInvalid("CAPTCHA proof is invalid.")

        if challenge.proof_expires_at is None or challenge.proof_expires_at <= now:
            raise CaptchaExpired("CAPTCHA proof has expired.")

        if challenge.action != expected_action:
            raise CaptchaInvalid("CAPTCHA proof is not valid for this action.")

        challenge.consumed_at = now
        challenge.save(update_fields=["consumed_at"])
