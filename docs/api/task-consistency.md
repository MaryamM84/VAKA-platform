# AT-01 — Task consistency API and frontend handoff

The [Adapter pattern](../ARCHITECTURE.md#adapter) connects this API to the configured AI provider.

## Endpoints

| Method and path | Purpose | Success response |
| --- | --- | --- |
| `POST /api/tasks/ai-consistency/` | Analyze form fields before saving a draft or publishing; no task ID required and no task mutation. | 200, advisory outcome at the response root. |
| `POST /api/tasks/` | Create a draft using the existing contract. | 201, existing create response plus `ai_consistency`. |
| `POST /api/tasks/{task_id}/publish/` | Publish an existing draft under normal domain rules. | 200, existing publish response plus `ai_consistency`. |

Use the authenticated employer's existing access token. The frontend must never receive or use the AvalAI API key. Create and publish retain their original request contracts. The preview's OpenAPI operation ID is `tasks_ai_consistency_preview`.

## Preview request

```http
POST /api/tasks/ai-consistency/
Authorization: Bearer <access_token>
Content-Type: application/json
```

```json
{
  "title": "مرتب سازی انبار فروشگاه",
  "description": "شمارش ۲۰۰ محصول و ثبت اطلاعات در اکسل",
  "estimated_duration_minutes": 5
}
```

Only the three specified fields are accepted. Title and description must be nonblank; title has a maximum length of 180 characters. Estimated duration is an integer in minutes, 1–300 inclusive. Send a JSON integer, not a formatted time string. Unexpected fields are rejected.

## Preview response

The following is an observed live AvalAI response through the Django preview endpoint (HTTP 200):

```json
{
  "status": "needs_review",
  "ai_available": true,
  "needs_review": true,
  "is_advisory": true,
  "message": "لطفاً عنوان، توضیحات یا مدت زمان کار را بازبینی کنید.",
  "title_description_consistent": true,
  "duration_is_reasonable": false,
  "suggested_duration_minutes": 180,
  "reason": "عنوان با توضیح هم‌خوان است، اما شمارش ۲۰۰ محصول و ثبت اطلاعات در اکسل معمولاً بیش از ۵ دقیقه زمان می‌برد و برای این حجم کار حدود ۱۸۰ دقیقه منطقی‌تر است."
}
```

The suggested number and reason can vary between live requests. Never hard-code them as expected outputs.

| Field | Type | Meaning |
| --- | --- | --- |
| `status` | enum string | `consistent`, `needs_review`, `unavailable` |
| `ai_available` | boolean | True when a usable analysis is returned. |
| `needs_review` | boolean | True only for the review outcome; false on unavailable does not mean validated. |
| `is_advisory` | boolean | Always true. AI cannot veto a valid create/publish. |
| `message` | string | User-facing outcome message. |
| `title_description_consistent` | boolean or null | Semantic consistency judgment; null means unknown or unavailable. |
| `duration_is_reasonable` | boolean or null | Duration judgment; null means unknown or unavailable. |
| `suggested_duration_minutes` | integer or null | Optional duration suggestion in minutes (1–300). |
| `reason` | string or null | Model explanation, not a machine-readable price or decision. |

An illustrative unavailable response, also observed during live authentication-failure testing:

```json
{
  "status": "unavailable",
  "ai_available": false,
  "needs_review": false,
  "is_advisory": true,
  "message": "بررسی هوشمند در حال حاضر در دسترس نیست. می‌توانید ثبت کار را ادامه دهید.",
  "title_description_consistent": null,
  "duration_is_reasonable": null,
  "suggested_duration_minutes": null,
  "reason": null
}
```

For create/publish, read exactly this outcome shape from `response.ai_consistency`; for preview, read it directly from the response. The analysis is not persisted on the task and is not promised by task GET endpoints.

## Frontend workflow

1. Before creating a draft, collect the three latest form fields and optionally call the preview endpoint. Before publishing a saved draft, the same endpoint can analyze the latest form values without a task ID.
2. Branch on `status` rather than `needs_review` alone. `consistent`: show a positive result; `needs_review`: show the warning, reason and optional duration suggestion; `unavailable`: explain that analysis is temporarily unavailable and allow the user to continue. A null judgment is not a positive judgment.
3. Let the employer edit or explicitly accept the existing values. If adopting a suggested duration, update the form only with user consent. Render model text as plain text, not trusted HTML.
4. Invalidate the displayed analysis when any of the three inputs changes; discard stale responses from earlier requests. Do not treat an old preview as approval of changed content.
5. On confirmation, call the existing create API or save changed draft fields using the existing edit API before calling publish. Preview itself saves nothing. Do not require an AI approval token or successful preview to continue.
6. Display the returned `ai_consistency` from create/publish if useful. At that point the successful write has already occurred; do not present the task as unsaved or unpublished because of an AI warning.

Use an explicit check action or a controlled confirmation step instead of calling the model on every keystroke. Show an in-flight state and allow users to continue without waiting for an optional preview. The backend currently analyzes again on create/publish, even when a preview already ran. There is no result reuse or persisted preview identifier.

## Preview errors and rate limit

| HTTP status | Handling |
| --- | --- |
| 200 | Process the advisory status, including `unavailable`. |
| 400 | Show regular input validation errors and allow corrections. |
| 401 | Authentication required. |
| 403 | Employer permission required. |
| 429 | Preview request limit exceeded; do not repeatedly retry. |

The preview limit is 20 requests per hour per authenticated user, subject to Django's cache configuration. Transport failures or a throttled optional preview should not disable ordinary create/publish actions. Existing task endpoint errors and hard validation still apply.

## Manual verification without frontend

1. Start the local Django backend with `VAKA_AI_PROVIDER=avalai` and a valid server-side API key; keep the key private.
2. Open `http://127.0.0.1:8000/api/docs/`, authorize as an existing local test employer and select `POST /api/tasks/ai-consistency/`.
3. Execute the sample request. Verify HTTP 200 and a usable advisory result. For the inconsistent-duration example, a review outcome is expected, but the exact suggestion is not deterministic.
4. Verify that preview creates no task; automated tests cover this behavior. A real preview request consumes provider credit.
5. For fallback, disable the provider and restart the backend; a valid preview returns HTTP 200 with `unavailable`. Verify that normal valid create/publish operations are still permitted in the test environment. Restore the intended provider setting afterward.

## Handoff checklist

- Backend: endpoint, schemas, advisory semantics, deterministic tests and live preview smoke test delivered locally.
- Frontend team: integrate preview before user confirmation, implement all three statuses, invalidate stale results and preserve the ability to proceed without AI.
- Deployment owner: configure the real provider securely and verify the deployed API; do not expose secrets to the client.
- PR reviewer: verify final regression, documentation and deployment configuration before merge as applicable. No frontend or deployment completion is claimed by this document.
