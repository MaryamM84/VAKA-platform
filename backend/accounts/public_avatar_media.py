"""Public avatar-only fallback for deployments without a media proxy."""
from django.core.files.storage import default_storage
from django.http import FileResponse, Http404, HttpResponse
from django.views.decorators.http import require_safe

from .models import User


@require_safe
def public_avatar_media(request, user_id, filename):
    key = f"avatars/{user_id}/{filename}"
    # Only the current avatar of an active user may be served.
    if not User.objects.filter(
        user_id=user_id,
        avatar_key=key,
        account_status=User.AccountStatus.ACTIVE,
        phone_verified_at__isnull=False,
    ).exists():
        raise Http404
    try:
        stream = default_storage.open(key, "rb")
    except FileNotFoundError:
        raise Http404 from None
    content_type = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}[filename.rsplit(".", 1)[1]]
    if request.method == "HEAD":
        stream.close()
        response = HttpResponse(content_type=content_type)
    else:
        response = FileResponse(stream, content_type=content_type)
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "no-store"
    return response
