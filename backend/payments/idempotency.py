"""Shared Idempotency-Key helpers for money-moving operations."""
import hashlib
import json

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from .models import IdempotencyRecord, IdempotencyStatus
from .services import WalletOperationConflict


def validate_idempotency_key(value):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 128:
        raise ValidationError({
            "Idempotency-Key": "A non-empty key of at most 128 characters is required."
        })
    try:
        return serializers.CharField(max_length=128).run_validation(value)
    except ValidationError as exc:
        raise ValidationError({"Idempotency-Key": exc.detail}) from exc


def request_fingerprint(payload):
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def begin_idempotent_operation(*, user, operation_type, idempotency_key, payload):
    """Create an idempotency record or return a completed matching replay.

    Call this inside the caller's outer transaction. The nested atomic block
    provides a savepoint so a uniqueness race can be recovered safely.
    """
    key = validate_idempotency_key(idempotency_key)
    fingerprint = request_fingerprint(payload)
    lookup = {
        "user": user,
        "operation_type": operation_type,
        "idempotency_key": key,
    }
    try:
        with transaction.atomic():
            record = IdempotencyRecord.objects.create(
                **lookup,
                request_hash=fingerprint,
                status=IdempotencyStatus.PROCESSING,
            )
        return record, False
    except IntegrityError:
        record = (
            IdempotencyRecord.objects.select_for_update()
            .filter(**lookup)
            .first()
        )
        if record is None:
            raise
        if record.request_hash != fingerprint:
            raise WalletOperationConflict(
                "This Idempotency-Key has already been used for a different request."
            )
        if record.status != IdempotencyStatus.COMPLETED or record.response_body is None:
            raise WalletOperationConflict("The previous operation is still processing.")
        return record, True


def complete_idempotent_operation(*, record, response_body, response_status=200):
    record.status = IdempotencyStatus.COMPLETED
    record.response_status = response_status
    record.response_body = response_body
    record.completed_at = timezone.now()
    record.save(update_fields=[
        "status", "response_status", "response_body", "completed_at",
    ])


def ledger_idempotency_key(*, operation_type, user_id, resource_id, request_key):
    """Stable, bounded key for the immutable wallet ledger's unique constraint."""
    raw = f"{operation_type}|{user_id}|{resource_id}|{request_key}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
