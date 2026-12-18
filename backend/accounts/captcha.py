"""Self-hosted, image-only CAPTCHA challenges and one-time proofs.

The frontend contract is documented in captcha.md:
- POST challenge with action and audio=false
- POST verify with challenge and sorted cell indexes
- send one-time proof in X-Captcha-Token
"""

import base64
import io
import secrets
from datetime import timedelta
from uuid import UUID, uuid4

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac

from .models import CaptchaChallenge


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


def _draw_traffic_light(draw, box, rng):
    x1, y1, x2, y2 = box
    cx = (x1 + x2) // 2 + rng.randint(-4, 4)
    top = y1 + 12
    body_w = 34
    body_h = 68
    left = cx - body_w // 2
    draw.line((cx, top + body_h, cx, y2 - 5), fill="#475569", width=6)
    draw.rounded_rectangle(
        (left, top, left + body_w, top + body_h),
        radius=9,
        fill="#334155",
        outline="#0f172a",
        width=3,
    )
    for offset, color in zip((14, 34, 54), ("#ef4444", "#facc15", "#22c55e")):
        draw.ellipse(
            (cx - 8, top + offset - 8, cx + 8, top + offset + 8),
            fill=color,
            outline="#e2e8f0",
            width=1,
        )


def _draw_bicycle(draw, box, rng):
    x1, y1, x2, y2 = box
    width = x2 - x1
    height = y2 - y1
    left = x1 + int(width * 0.22) + rng.randint(-3, 3)
    right = x2 - int(width * 0.22) + rng.randint(-3, 3)
    wheel_y = y2 - int(height * 0.25)
    radius = int(min(width, height) * 0.17)
    rear = (left, wheel_y)
    front = (right, wheel_y)
    crank = ((left + right) // 2, wheel_y - int(height * 0.04))
    seat = (left + int(width * 0.30), y1 + int(height * 0.35))
    handle = (right - int(width * 0.12), y1 + int(height * 0.32))
    color = "#0f766e"
    draw.ellipse(
        (rear[0] - radius, rear[1] - radius, rear[0] + radius, rear[1] + radius),
        outline="#334155", width=4,
    )
    draw.ellipse(
        (front[0] - radius, front[1] - radius, front[0] + radius, front[1] + radius),
        outline="#334155", width=4,
    )
    for start, end in (
        (rear, crank), (crank, front), (rear, seat), (seat, crank),
        (seat, handle), (handle, front),
    ):
        draw.line((start, end), fill=color, width=5)
    draw.line((seat[0] - 10, seat[1] - 4, seat[0] + 10, seat[1] - 4), fill="#334155", width=5)
    draw.line((handle[0] - 6, handle[1] - 6, handle[0] + 12, handle[1] - 6), fill="#334155", width=5)
    draw.ellipse((crank[0] - 4, crank[1] - 4, crank[0] + 4, crank[1] + 4), fill="#f59e0b")


def _draw_car(draw, box, rng):
    x1, y1, x2, y2 = box
    cx = (x1 + x2) // 2 + rng.randint(-4, 4)
    y = y1 + 43 + rng.randint(-3, 3)
    draw.rounded_rectangle((cx - 34, y, cx + 34, y + 28), radius=9, fill="#2563eb")
    draw.polygon(((cx - 22, y), (cx - 10, y - 18), (cx + 18, y - 18), (cx + 29, y)), fill="#60a5fa")
    for wx in (cx - 22, cx + 22):
        draw.ellipse((wx - 9, y + 20, wx + 9, y + 38), fill="#1e293b")


def _draw_bus(draw, box, rng):
    x1, y1, x2, y2 = box
    cx = (x1 + x2) // 2 + rng.randint(-3, 3)
    y = y1 + 20
    draw.rounded_rectangle((cx - 34, y, cx + 34, y + 57), radius=8, fill="#f59e0b", outline="#92400e", width=3)
    for wx in (cx - 23, cx - 2, cx + 19):
        draw.rectangle((wx, y + 8, wx + 14, y + 25), fill="#dbeafe")
    draw.ellipse((cx - 24, y + 48, cx - 8, y + 64), fill="#334155")
    draw.ellipse((cx + 10, y + 48, cx + 26, y + 64), fill="#334155")


def _draw_cone(draw, box, rng):
    x1, y1, x2, y2 = box
    cx = (x1 + x2) // 2 + rng.randint(-4, 4)
    top = y1 + 15
    draw.polygon(((cx, top), (cx - 24, y2 - 12), (cx + 24, y2 - 12)), fill="#f97316", outline="#9a3412")
    draw.rectangle((cx - 31, y2 - 14, cx + 31, y2 - 5), fill="#f8fafc", outline="#64748b", width=2)
    draw.line((cx - 13, top + 32, cx + 13, top + 32), fill="#fff7ed", width=7)


def _draw_pedestrian(draw, box, rng):
    x1, y1, x2, y2 = box
    cx = (x1 + x2) // 2 + rng.randint(-5, 5)
    head_y = y1 + 23
    draw.ellipse((cx - 10, head_y - 10, cx + 10, head_y + 10), fill="#fbbf24", outline="#92400e")
    draw.line((cx, head_y + 10, cx - 2, y1 + 63), fill="#7c3aed", width=8)
    draw.line((cx - 2, y1 + 40, cx - 23, y1 + 55), fill="#7c3aed", width=5)
    draw.line((cx - 2, y1 + 40, cx + 21, y1 + 52), fill="#7c3aed", width=5)
    draw.line((cx - 2, y1 + 62, cx - 20, y2 - 8), fill="#334155", width=6)
    draw.line((cx - 2, y1 + 62, cx + 19, y2 - 8), fill="#334155", width=6)


def _draw_motorcycle(draw, box, rng):
    x1, y1, x2, y2 = box
    cx = (x1 + x2) // 2 + rng.randint(-3, 3)
    y = y1 + 55
    draw.ellipse((cx - 31, y, cx - 9, y + 22), outline="#334155", width=4)
    draw.ellipse((cx + 13, y, cx + 35, y + 22), outline="#334155", width=4)
    draw.line((cx - 20, y + 10, cx - 3, y - 5, cx + 18, y + 10), fill="#dc2626", width=7)
    draw.line((cx - 3, y - 5, cx + 10, y - 16), fill="#334155", width=5)
    draw.line((cx + 10, y - 16, cx + 26, y - 14), fill="#334155", width=4)


def _draw_stop_sign(draw, box, rng):
    x1, y1, x2, y2 = box
    cx = (x1 + x2) // 2 + rng.randint(-3, 3)
    cy = y1 + 38
    draw.line((cx, cy + 17, cx, y2 - 4), fill="#64748b", width=5)
    points = []
    for i in range(8):
        import math
        angle = math.pi / 8 + i * math.pi / 4
        points.append((cx + 27 * math.cos(angle), cy + 27 * math.sin(angle)))
    draw.polygon(points, fill="#dc2626", outline="#7f1d1d")


def _draw_hydrant(draw, box, rng):
    x1, y1, x2, y2 = box
    cx = (x1 + x2) // 2 + rng.randint(-3, 3)
    y = y1 + 28
    draw.rounded_rectangle((cx - 17, y, cx + 17, y + 43), radius=7, fill="#ef4444", outline="#991b1b", width=3)
    draw.rectangle((cx - 23, y + 12, cx + 23, y + 21), fill="#b91c1c")
    draw.ellipse((cx - 13, y - 8, cx + 13, y + 9), fill="#ef4444", outline="#991b1b", width=2)
    draw.rectangle((cx - 24, y + 39, cx + 24, y + 47), fill="#991b1b")


def _draw_helmet(draw, box, rng):
    x1, y1, x2, y2 = box
    cx = (x1 + x2) // 2 + rng.randint(-3, 3)
    y = y1 + 24
    draw.pieslice((cx - 32, y, cx + 32, y + 57), 180, 360, fill="#0ea5e9", outline="#075985", width=3)
    draw.line((cx - 32, y + 28, cx + 31, y + 28), fill="#075985", width=5)
    draw.line((cx + 15, y + 28, cx + 22, y + 53), fill="#075985", width=4)


def _draw_truck(draw, box, rng):
    x1, y1, x2, y2 = box
    cx = (x1 + x2) // 2 + rng.randint(-3, 3)
    y = y1 + 30
    draw.rectangle((cx - 34, y, cx + 10, y + 35), fill="#16a34a", outline="#166534", width=3)
    draw.rectangle((cx + 10, y + 10, cx + 34, y + 35), fill="#86efac", outline="#166534", width=3)
    for wx in (cx - 21, cx + 21):
        draw.ellipse((wx - 8, y + 29, wx + 8, y + 45), fill="#334155")


_ICON_DRAWERS = {
    "light": _draw_traffic_light,
    "bike": _draw_bicycle,
    "car": _draw_car,
    "bus": _draw_bus,
    "cone": _draw_cone,
    "pedestrian": _draw_pedestrian,
    "motorcycle": _draw_motorcycle,
    "stop_sign": _draw_stop_sign,
    "hydrant": _draw_hydrant,
    "helmet": _draw_helmet,
    "truck": _draw_truck,
}


def _render_grid(kind, target_indexes):
    # Pillow is the primary PNG renderer; the self-contained SVG renderer below
    # remains available as a local fallback if raster rendering fails.
    from PIL import Image, ImageDraw

    rng = secrets.SystemRandom()
    image = Image.new("RGB", (IMAGE_SIZE, IMAGE_SIZE), "#e8eef5")
    draw = ImageDraw.Draw(image)

    decoys = [name for name in _ICON_DRAWERS if name != kind]
    icons = [kind if index in target_indexes else secrets.choice(decoys) for index in range(16)]

    for index, icon_name in enumerate(icons):
        row, column = divmod(index, GRID_SIZE)
        x = column * CELL_SIZE
        y = row * CELL_SIZE
        background = secrets.choice(("#f8fafc", "#f1f5f9", "#eef2ff", "#ecfeff"))
        tile = Image.new("RGB", (CELL_SIZE, CELL_SIZE), background)
        tile_draw = ImageDraw.Draw(tile)
        _ICON_DRAWERS[icon_name](
            tile_draw,
            (8, 8, CELL_SIZE - 8, CELL_SIZE - 8),
            rng,
        )
        angle = rng.uniform(-8, 8)
        tile = tile.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor=background)
        image.paste(tile, (x, y))
        draw.rectangle(
            (x + 1, y + 1, x + CELL_SIZE - 2, y + CELL_SIZE - 2),
            outline="#94a3b8",
            width=2,
        )

    # A thin outer frame makes the 4x4 row-major layout unambiguous.
    draw.rectangle((0, 0, IMAGE_SIZE - 1, IMAGE_SIZE - 1), outline="#475569", width=4)
    output = io.BytesIO()
    image.save(output, format="PNG", optimize=True)
    encoded = base64.b64encode(output.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _render_grid_svg(kind, target_indexes):
    """Dependency-light fallback renderer using a generated SVG data URL."""
    rng = secrets.SystemRandom()
    decoys = [name for name in _ICON_DRAWERS if name != kind]
    icons = [
        kind if index in target_indexes else secrets.choice(decoys)
        for index in range(16)
    ]
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="480" height="480" viewBox="0 0 480 480">',
        '<rect width="480" height="480" fill="#e8eef5"/>',
    ]
    backgrounds = ("#f8fafc", "#f1f5f9", "#eef2ff", "#ecfeff")
    for index, icon_name in enumerate(icons):
        row, column = divmod(index, GRID_SIZE)
        x, y = column * CELL_SIZE, row * CELL_SIZE
        cx, cy = x + CELL_SIZE // 2, y + CELL_SIZE // 2
        bg = secrets.choice(backgrounds)
        parts.append(
            f'<rect x="{x+1}" y="{y+1}" width="{CELL_SIZE-2}" height="{CELL_SIZE-2}" '
            f'rx="4" fill="{bg}" stroke="#94a3b8" stroke-width="2"/>'
        )
        if icon_name == "light":
            parts.extend([
                f'<rect x="{cx-17}" y="{y+20}" width="34" height="68" rx="8" fill="#334155" stroke="#0f172a" stroke-width="3"/>',
                f'<circle cx="{cx}" cy="{y+34}" r="8" fill="#ef4444"/>',
                f'<circle cx="{cx}" cy="{y+54}" r="8" fill="#facc15"/>',
                f'<circle cx="{cx}" cy="{y+74}" r="8" fill="#22c55e"/>',
                f'<path d="M {cx} {y+88} V {y+108}" stroke="#475569" stroke-width="6"/>',
            ])
        elif icon_name == "bike":
            parts.extend([
                f'<circle cx="{cx-28}" cy="{y+83}" r="17" fill="none" stroke="#334155" stroke-width="4"/>',
                f'<circle cx="{cx+28}" cy="{y+83}" r="17" fill="none" stroke="#334155" stroke-width="4"/>',
                f'<path d="M {cx-28} {y+83} L {cx-2} {y+43} L {cx+28} {y+83} L {cx-28} {y+83} M {cx-2} {y+43} L {cx+15} {y+42}" fill="none" stroke="#0f766e" stroke-width="5"/>',
                f'<path d="M {cx-13} {y+40} H {cx+5} M {cx+15} {y+42} l 12 -8" stroke="#334155" stroke-width="5"/>',
            ])
        elif icon_name in ("car", "truck"):
            color = "#2563eb" if icon_name == "car" else "#16a34a"
            parts.extend([
                f'<rect x="{cx-34}" y="{y+48}" width="68" height="30" rx="8" fill="{color}"/>',
                f'<path d="M {cx-22} {y+48} l 12 -18 h 25 l 12 18" fill="#93c5fd"/>',
                f'<circle cx="{cx-21}" cy="{y+79}" r="9" fill="#334155"/>',
                f'<circle cx="{cx+22}" cy="{y+79}" r="9" fill="#334155"/>',
            ])
        elif icon_name == "bus":
            parts.extend([
                f'<rect x="{cx-32}" y="{y+22}" width="64" height="64" rx="8" fill="#f59e0b" stroke="#92400e" stroke-width="3"/>',
                f'<rect x="{cx-23}" y="{y+31}" width="15" height="18" fill="#dbeafe"/>',
                f'<rect x="{cx-3}" y="{y+31}" width="15" height="18" fill="#dbeafe"/>',
                f'<rect x="{cx+17}" y="{y+31}" width="9" height="18" fill="#dbeafe"/>',
                f'<circle cx="{cx-20}" cy="{y+85}" r="8" fill="#334155"/>',
                f'<circle cx="{cx+20}" cy="{y+85}" r="8" fill="#334155"/>',
            ])
        elif icon_name == "cone":
            parts.append(
                f'<path d="M {cx} {y+20} L {cx-27} {y+91} H {cx+27} Z" fill="#f97316" stroke="#9a3412" stroke-width="3"/>'
            )
            parts.append(f'<path d="M {cx-15} {y+61} H {cx+15}" stroke="#fff7ed" stroke-width="7"/>')
        elif icon_name == "pedestrian":
            parts.extend([
                f'<circle cx="{cx}" cy="{y+30}" r="10" fill="#fbbf24"/>',
                f'<path d="M {cx} {y+41} L {cx-3} {y+72} M {cx-2} {y+52} L {cx-24} {y+66} M {cx-2} {y+52} L {cx+22} {y+65} M {cx-3} {y+72} L {cx-22} {y+103} M {cx-3} {y+72} L {cx+19} {y+103}" stroke="#7c3aed" stroke-width="7" fill="none"/>',
            ])
        elif icon_name == "motorcycle":
            parts.extend([
                f'<circle cx="{cx-22}" cy="{y+82}" r="12" fill="none" stroke="#334155" stroke-width="4"/>',
                f'<circle cx="{cx+22}" cy="{y+82}" r="12" fill="none" stroke="#334155" stroke-width="4"/>',
                f'<path d="M {cx-22} {y+82} L {cx-4} {y+57} L {cx+20} {y+82} L {cx+4} {y+82} L {cx-4} {y+57} M {cx+4} {y+57} L {cx+18} {y+42}" stroke="#dc2626" stroke-width="7" fill="none"/>',
            ])
        else:
            parts.extend([
                f'<rect x="{cx-23}" y="{y+38}" width="46" height="44" rx="9" fill="#64748b"/>',
                f'<circle cx="{cx}" cy="{y+31}" r="19" fill="#94a3b8" stroke="#475569" stroke-width="3"/>',
            ])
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

    kind = secrets.choice((CaptchaChallenge.Kind.LIGHT, CaptchaChallenge.Kind.BIKE))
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


def verify_captcha_answer(challenge_id, answer):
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


def consume_captcha_proof(token, expected_action):
    """Atomically consume a proof for exactly one protected POST action."""
    if not token or len(token) > 256:
        raise CaptchaInvalid("CAPTCHA proof is invalid.")

    proof_digest = _digest("vaka.captcha.proof.v1", token)
    now = timezone.now()

    with transaction.atomic():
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
