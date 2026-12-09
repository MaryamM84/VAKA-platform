"""Validation and private storage for dispute evidence files."""
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from PIL import Image, UnidentifiedImageError
from rest_framework.exceptions import ValidationError

MAX_EVIDENCE_FILES = 5
MAX_EVIDENCE_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
IMAGE_FORMATS = {
    "JPEG": ("image/jpeg", ".jpg"),
    "PNG": ("image/png", ".png"),
    "WEBP": ("image/webp", ".webp"),
}


def private_evidence_storage():
    return FileSystemStorage(location=settings.PRIVATE_MEDIA_ROOT, base_url=None)


def validated_evidence(upload):
    if upload.size < 1 or upload.size > MAX_EVIDENCE_BYTES:
        raise ValidationError({"evidence": "Each evidence file must be at most 10 MB."})
    upload.seek(0)
    header = upload.read(8)
    upload.seek(0)

    if header.startswith(b"%PDF-"):
        return upload, "application/pdf", ".pdf"

    try:
        with Image.open(upload) as image:
            image_format = image.format
            width, height = image.size
            if width < 1 or height < 1 or width * height > MAX_IMAGE_PIXELS:
                raise ValidationError({"evidence": "Invalid image dimensions (max 20 megapixels)."})
            image.verify()
    except ValidationError:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError,
            Image.DecompressionBombWarning, ValueError) as exc:
        raise ValidationError({
            "evidence": "Evidence must be a valid PDF, JPEG, PNG or WebP file."
        }) from exc
    finally:
        upload.seek(0)

    if image_format not in IMAGE_FORMATS:
        raise ValidationError({"evidence": "Evidence must be a PDF, JPEG, PNG or WebP file."})
    mime_type, extension = IMAGE_FORMATS[image_format]
    return upload, mime_type, extension


def safe_evidence_filename(upload_name):
    name = Path(upload_name or "evidence").name.replace("\\", "_").strip()
    return name[:255] or "evidence"


def new_evidence_key(*, task_id, dispute_id, extension):
    return f"dispute-evidence/{task_id}/{dispute_id}/{uuid4().hex}{extension}"
