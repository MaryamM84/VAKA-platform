"""Documentation-only drf-spectacular hook for Sprint 4 API examples.

Examples are synthetic, not captured responses. All amounts are integer IRR.
The generated schema remains authoritative; this hook adds examples and corrects
media/nullable metadata without altering runtime authorization or services.
"""
from copy import deepcopy


def uid(n):
    return f"00000000-0000-4000-8000-{n:012d}"


TASK, DELIVERY, REPORT, EMPLOYER, EXECUTOR, PROFILE, RESERVATION, DISPUTE, ARBITER, SETTLEMENT, EVIDENCE, CLAIM, RECEIPT = [uid(n) for n in range(1, 14)]
NOW = "2026-12-10T12:00:00Z"
LATER = "2026-12-10T12:30:00Z"
BASE = "/api/"
T = BASE + "tasks/{task_id}/"
E = BASE + "executor/tasks/{task_id}/"
M = BASE + "employer/tasks/{task_id}/"
D = T + "disputes/{dispute_id}/"
A = BASE + "arbiter/disputes/{dispute_id}/"
C = T + "expense-claims/{claim_id}/"
DELIVERY_REQUEST = {"summary": "Completed the agreed delivery.", "evidence_urls": ["https://example.com/delivery.jpg"]}
DELIVERY_RESPONSE = dict(DELIVERY_REQUEST, delivery_id=DELIVERY, task_id=TASK, created_at=NOW, status="SUBMITTED")
PROGRESS_REQUEST = {"progress_percent": 75, "description": "Delivery is in progress.", "on_schedule": True}
PROGRESS_RESPONSE = dict(PROGRESS_REQUEST, report_id=REPORT, task_id=TASK, created_at=NOW)
OPEN_REQUEST = {"subject": "Delivery quality issue", "reason_code": "QUALITY", "description": "The delivered work does not meet the agreed criteria."}
APPROVAL = {"task_id": TASK, "reservation_id": RESERVATION, "task_status": "COMPLETED", "escrow_status": "RELEASED", "currency_code": "IRR", "reserved_amount": 55000000, "worker_labor_paid": 47500000, "expenses_reimbursed": 0, "unused_expenses_refunded": 0, "employer_fee_amount": 5000000, "worker_fee_amount": 2500000, "total_platform_fee_amount": 7500000, "worker_total_received": 47500000, "employer_total_paid": 55000000}
EVIDENCE_RESPONSE = {"evidence_id": EVIDENCE, "file_name": "evidence.pdf", "mime_type": "application/pdf", "size_bytes": 2048, "uploaded_by_user_id": EMPLOYER, "created_at": NOW, "url": f"https://example.com/api/tasks/{TASK}/disputes/{DISPUTE}/evidence/{EVIDENCE}/"}
RECEIPT_RESPONSE = {"receipt_id": RECEIPT, "mime_type": "image/jpeg", "size_bytes": 2048, "url": f"https://example.com/api/tasks/{TASK}/expense-claims/{CLAIM}/receipts/{RECEIPT}/"}
CLAIM_REQUEST = {"amount_irr": 5000000, "description": "Materials purchased for this task.", "receipts": ["receipt.jpg"]}
CLAIM_RESPONSE = {"claim_id": CLAIM, "task_id": TASK, "executor_profile_id": PROFILE, "amount_irr": 5000000, "currency_code": "IRR", "description": CLAIM_REQUEST["description"], "status": "PENDING", "created_at": NOW, "reviewed_at": None, "rejection_reason": "", "receipts": [RECEIPT_RESPONSE]}


def history(n, before, after, actor, reason, metadata=None, timestamp=NOW):
    return {"history_id": uid(n), "from_status": before, "to_status": after, "changed_by_user_id": actor, "reason": reason, "metadata": metadata or {}, "created_at": timestamp}


def dispute_example(status="OPEN"):
    data = dict(OPEN_REQUEST, dispute_id=DISPUTE, task_id=TASK, task_title="Example task", task_status="DISPUTED", employer_name="Example Employer", executor_profile_id=PROFILE, executor_name="Example Executor", escrow_reservation_id=RESERVATION, opened_by_user_id=EMPLOYER, status=status, escrow_status="DISPUTED", held_amount=50000000, currency_code="IRR", delivery=dict(DELIVERY_RESPONSE, status="DISPUTED"), purchase_receipt_claims=[], evidence=[], status_history=[history(20, None, "OPEN", EMPLOYER, "Dispute opened.")], decision=None, release_amount=0, refund_amount=0, decision_reason="", decided_by_user_id=None, decided_at=None, closed_at=None, settlement=None, created_at=NOW, updated_at=NOW)
    if status != "OPEN":
        data["status_history"].append(history(21, "OPEN", "UNDER_REVIEW", ARBITER, "Review started."))
    if status in ("DECIDED", "CLOSED"):
        reason = DECISIONS["PartialSettlement"]["decision_reason"]
        data.update(task_status="COMPLETED", escrow_status="PARTIALLY_SETTLED", delivery=dict(DELIVERY_RESPONSE, status="COMPLETED"), decision="PARTIAL_SETTLEMENT", release_amount=30000000, refund_amount=20000000, decision_reason=reason, decided_by_user_id=ARBITER, decided_at=LATER, updated_at=LATER)
        data["settlement"] = {"settlement_id": SETTLEMENT, "strategy": "PARTIAL_SETTLEMENT", "held_amount": 50000000, "released_amount": 30000000, "refunded_amount": 20000000, "worker_credit_amount": 30000000, "platform_fee_amount": 0, "currency_code": "IRR", "reason": reason, "created_at": LATER, "ledger_entries": [ledger(30, "ARBITRATION_RELEASE", "DEBIT", 30000000), ledger(31, "ARBITRATION_AWARD", "CREDIT", 30000000), ledger(32, "ARBITRATION_REFUND", "CREDIT", 20000000)]}
        data["status_history"].append(history(22, "UNDER_REVIEW", "DECIDED", ARBITER, reason, {"settlement_id": SETTLEMENT, "held_amount": 50000000, "released_amount": 30000000, "refunded_amount": 20000000}, LATER))
    if status == "CLOSED":
        data["closed_at"] = LATER
        data["status_history"].append(history(23, "DECIDED", "CLOSED", ARBITER, "Case closed.", timestamp=LATER))
    return data


def ledger(n, kind, direction, amount):
    return {"transaction_id": uid(n), "transaction_type": kind, "direction": direction, "amount": amount, "currency_code": "IRR", "description": "Illustrative arbitration ledger entry", "idempotency_key": "example-ledger-key", "created_at": LATER}


DECISIONS = {
    "FullRelease": {"decision": "FULL_RELEASE", "decision_reason": "The evidence confirms the agreed work was delivered."},
    "FullRefund": {"decision": "FULL_REFUND", "decision_reason": "The agreed work was not delivered."},
    "PartialSettlement": {"decision": "PARTIAL_SETTLEMENT", "release_amount": 30000000, "refund_amount": 20000000, "decision_reason": "The evidence supports a partial award for completed work."},
}


def ruling(request):
    code = request["decision"]
    release, refund, escrow = {"FULL_RELEASE": (50000000, 0, "RELEASED"), "FULL_REFUND": (0, 50000000, "REFUNDED"), "PARTIAL_SETTLEMENT": (30000000, 20000000, "PARTIALLY_SETTLED")}[code]
    return {"dispute_id": DISPUTE, "task_id": TASK, "status": "DECIDED", "decision": code, "escrow_status": escrow, "held_amount": 50000000, "release_amount": release, "refund_amount": refund, "currency_code": "IRR", "settlement_id": SETTLEMENT, "decision_reason": request["decision_reason"], "decided_at": LATER}


def paginated(item, summary=False):
    data = {"count": 1, "next": None, "previous": None, "results": [item]}
    if summary:
        data["summary"] = {"total": 1, "open": 1, "under_review": 0, "decided": 0, "closed": 0}
    return data


def example_map(value):
    return {"Example": {"value": deepcopy(value)}}


def named_map(values):
    return {name: {"value": deepcopy(value)} for name, value in values.items()}


# path, method -> (request examples by media type, success code, response examples)
# Bodyless actions deliberately have no requestBody; the request is path/header only.
OPERATIONS = {
    (T + "start/", "post"): ({}, "200", example_map({"task_id": TASK, "status": "IN_PROGRESS", "version": 4})),
    (E + "progress-reports/", "post"): ({"application/json": example_map(PROGRESS_REQUEST)}, "201", example_map(PROGRESS_RESPONSE)),
    (E + "progress-reports/", "get"): ({}, "200", example_map(paginated(PROGRESS_RESPONSE))),
    (M + "progress-reports/", "get"): ({}, "200", example_map(paginated(PROGRESS_RESPONSE))),
    (E + "delivery/", "post"): ({"application/json": example_map(DELIVERY_REQUEST)}, "201", example_map(DELIVERY_RESPONSE)),
    (E + "delivery/", "get"): ({}, "200", example_map(DELIVERY_RESPONSE)),
    (M + "delivery/", "get"): ({}, "200", example_map(DELIVERY_RESPONSE)),
    (M + "approve-delivery/", "post"): ({}, "200", example_map(APPROVAL)),
    (T + "disputes/", "post"): ({"application/json": example_map(OPEN_REQUEST), "multipart/form-data": example_map(dict(OPEN_REQUEST, evidence=["evidence.pdf"]))}, "201", example_map(dispute_example())),
    (T + "disputes/", "get"): ({}, "200", example_map([dispute_example()])),
    (D, "get"): ({}, "200", example_map(dispute_example())),
    (D + "evidence/", "post"): ({"multipart/form-data": example_map({"evidence": ["evidence.pdf"]})}, "201", example_map([EVIDENCE_RESPONSE])),
    (BASE + "disputes/mine/", "get"): ({}, "200", example_map(paginated(dispute_example(), True))),
    (BASE + "arbiter/disputes/", "get"): ({}, "200", example_map(paginated(dispute_example(), True))),
    (A, "get"): ({}, "200", named_map({"Open": dispute_example(), "Decided": dispute_example("DECIDED")})),
    (A + "start-review/", "post"): ({}, "200", example_map(dispute_example("UNDER_REVIEW"))),
    (A + "decision/", "post"): ({"application/json": named_map(DECISIONS)}, "200", named_map({k: ruling(v) for k, v in DECISIONS.items()})),
    (A + "close/", "post"): ({}, "200", example_map(dispute_example("CLOSED"))),
    (T + "expense-claims/", "get"): ({}, "200", example_map(paginated(CLAIM_RESPONSE))),
    (T + "expense-claims/", "post"): ({"multipart/form-data": example_map(CLAIM_REQUEST)}, "201", example_map(CLAIM_RESPONSE)),
    (C + "approve/", "post"): ({}, "200", example_map(dict(CLAIM_RESPONSE, status="APPROVED", reviewed_at=LATER))),
    (C + "reject/", "post"): ({"application/json": example_map({"reason": "Receipt does not match the purchase."})}, "200", example_map(dict(CLAIM_RESPONSE, status="REJECTED", reviewed_at=LATER, rejection_reason="Receipt does not match the purchase."))),
}
DOWNLOADS = {
    D + "evidence/{evidence_id}/": ("application/pdf", "image/jpeg", "image/png", "image/webp"),
    C + "receipts/{receipt_id}/": ("image/jpeg", "image/png", "image/webp"),
}
ERROR_EXAMPLES = {
    "400": ("validation_error", "The submitted request is invalid."),
    "401": ("not_authenticated", "Authentication is required."),
    "403": ("permission_denied", "You do not have permission to perform this action."),
    "404": ("not_found", "The requested resource was not found."),
    "409": ("conflict", "The requested operation conflicts with the current state."),
}
ERROR_SCHEMA = {"type": "object", "required": ["error"], "properties": {"error": {"type": "object", "required": ["code", "message", "details"], "properties": {"code": {"type": "string"}, "message": {"type": "string"}, "details": {"type": "array", "items": {"type": "object", "required": ["field", "message"], "properties": {"field": {"type": "string"}, "message": {"type": "string"}}}}}}}}


def append_description(operation, extra):
    old = operation.get("description", "")
    if extra not in old:
        operation["description"] = (old + "\n\n" + extra).strip()


def add_examples(media, examples):
    media.pop("example", None)  # OpenAPI forbids example and examples together
    media.setdefault("examples", {}).update(deepcopy(examples))


def add_error_examples(operation):
    for code, response in operation.get("responses", {}).items():
        if code not in ERROR_EXAMPLES or "$ref" in response:
            continue
        error_code, message = ERROR_EXAMPLES[code]
        media = response.setdefault("content", {}).setdefault("application/json", {})
        media.setdefault("schema", deepcopy(ERROR_SCHEMA))
        add_examples(media, example_map({"error": {"code": error_code, "message": message, "details": []}}))


def add_sprint4_examples(result, generator=None, request=None, public=False):
    """Append examples to generated operations, after default enum processing."""
    paths = result.get("paths", {})
    for (path, method), (requests, status, responses) in OPERATIONS.items():
        operation = paths.get(path, {}).get(method)
        if operation is None:  # targeted tests catch unexpected missing paths
            continue
        for param in operation.get("parameters", []):
            if param.get("in") == "path":
                values = {"task_id": TASK, "dispute_id": DISPUTE, "claim_id": CLAIM}
                if param.get("name") in values:
                    param.setdefault("example", values[param["name"]])
            if param.get("name") == "Idempotency-Key" and param.get("in") == "header":
                param.setdefault("example", "sprint4-example-unique-key")
        if method == "post" and path in (T + "expense-claims/", D + "evidence/"):
            content = operation.get("requestBody", {}).get("content", {})
            for media_type in list(content):
                if media_type != "multipart/form-data":
                    del content[media_type]
        if method == "post" and path == T + "disputes/":
            content = operation.get("requestBody", {}).get("content", {})
            if "application/json" in content:
                content["application/json"]["schema"] = {"type": "object", "required": ["subject", "reason_code", "description"], "properties": {"subject": {"type": "string", "minLength": 3, "maxLength": 180}, "reason_code": {"type": "string", "enum": ["QUALITY", "INCOMPLETE", "LATE_DELIVERY", "NOT_AS_DESCRIBED", "COMMUNICATION", "OTHER"]}, "description": {"type": "string", "minLength": 10, "maxLength": 10000}}}
        for content_type, examples in requests.items():
            media = operation.get("requestBody", {}).get("content", {}).get(content_type)
            if media is not None:
                add_examples(media, examples)
        if not requests and method == "post":
            append_description(operation, "Request example: POST with the path UUID, JWT Bearer authentication, and Idempotency-Key when declared; send no request body.")
        elif method == "get":
            append_description(operation, "Request example: GET the path using JWT Bearer authentication; no request body.")
        success = operation.get("responses", {}).get(status, {})
        media = success.get("content", {}).get("application/json")
        if media is not None:
            if path == T + "expense-claims/" and method == "get":
                media["schema"] = {"type": "object", "required": ["count", "next", "previous", "results"], "properties": {"count": {"type": "integer"}, "next": {"type": "string", "format": "uri", "nullable": True}, "previous": {"type": "string", "format": "uri", "nullable": True}, "results": {"type": "array", "items": {"$ref": "#/components/schemas/ExpenseClaimRead"}}}}
            add_examples(media, responses)
        add_error_examples(operation)
    for path, media_types in DOWNLOADS.items():
        operation = paths.get(path, {}).get("get")
        if not operation:
            continue
        for param in operation.get("parameters", []):
            values = {"task_id": TASK, "dispute_id": DISPUTE, "claim_id": CLAIM, "receipt_id": RECEIPT, "evidence_id": EVIDENCE}
            if param.get("in") == "path" and param.get("name") in values:
                param.setdefault("example", values[param["name"]])
        success = operation.get("responses", {}).get("200", {})
        success["content"] = {kind: {"schema": {"type": "string", "format": "binary"}} for kind in media_types}
        append_description(operation, "Request example: authenticated GET with the resource UUIDs. Response is a private file's binary bytes, not JSON or a public storage URL.")
        add_error_examples(operation)
    # Runtime method fields return None before settlement / if no delivery exists.
    # Preserve the generated component refs while adding OpenAPI 3.0 nullability.
    schemas = result.get("components", {}).get("schemas", {})
    for name in ("DisputeRead",):
        props = schemas.get(name, {}).get("properties", {})
        for field in ("delivery", "settlement"):
            original = props.get(field)
            if original and not original.get("nullable"):
                if "$ref" in original:
                    props[field] = {"allOf": [original], "nullable": True, "type": "object"}
                else:
                    original["nullable"] = True
    start = paths.get(T + "start/", {}).get("post")
    if start:
        stale = " Until the finance adapter is implemented, this endpoint rejects attempts to start execution with HTTP 409."
        start["description"] = start.get("description", "").replace(stale, "")
    return result
