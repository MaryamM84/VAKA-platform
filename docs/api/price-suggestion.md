# Advisory task price suggestion

Independent of AT-01 task consistency and M8 recommendations. No changes to task creation, publication, wallet balances, bids, or payment state. Uses the existing `PriceEstimate` model; no new schema is required.

## Server configuration

`backend/.env` (never commit secrets):

```dotenv
VAKA_PRICE_DATA_SOURCE=synthetic
```

- `disabled` (default and unknown values): no estimate, no historical or AI calls.
- `synthetic`: exclusively the fictional demo dataset `vaka-pricing-demo-v2` (`backend/ai/datasets/price_samples.json`; 300 scenarios, six supported leaf categories, Tehran and Karaj, limited duration coverage). These are not market prices. The JSON preserves the prior six-category demo scenarios; it is not the M8 task-budget or completed-work-history dataset. No historical/payment ORM reads occur. Synthetic samples are never inserted into tasks, offers, wallets or payments.
- `historical`: explicit server opt-in only. A lazy read-only loader uses the requesting employer's own normally completed, employer-approved settled tasks in the last 90 days, same category, first-stop city (case-insensitive exact database match), IRR, accepted bid duration and positive gross labor amount. No other employer's payment data is used. Up to 200 recent candidate rows, deduplicated by task. The initial restriction to own history is intentional for privacy and may be insufficient for early users. There is no automatic fallback to synthetic mode. A future platform-wide anonymized history source needs a separately reviewed authorization and privacy policy.

`VAKA_AI_PROVIDER` is independent of the source selector: `avalai` uses the existing provider configuration; `disabled` or provider failure gives a deterministic baseline when enough data exist. `mock` is restricted to debug through the existing factory. Do not expose the source or provider flag as a user-controlled field. Restart the server after changing `.env`; process environment variables can override dotenv values.

The API still needs normal Django authentication/catalog reads and writes a separate estimate row on success, including in synthetic mode. The synthetic flag disables *historical financial data access*, not all database access. No real production data is needed for tests.

## Endpoint

`POST /api/tasks/price-suggestion/` — authenticated active EMPLOYER, 20 requests/hour per user (existing DRF cache-backed throttling; shared cache recommended for multi-process production).

```json
{
  "category_id": "<active leaf category UUID from the task catalog>",
  "title": "خرید گل",
  "description": "خرید و تحویل یک دسته گل",
  "city": "تهران",
  "estimated_duration_minutes": 60,
  "urgency": "NORMAL",
  "skill_ids": []
}
```

Title max 180, description max 4000, city max 100, integer duration 1–300; optional urgency defaults to NORMAL; optional skill IDs max 50, unique, existing, in selected category or uncategorized. Send only city, not exact address/coordinates. Do not include names, contact details, secrets or other personal information in task text; title and description are passed to the external AI when enabled. No task ID or wage budget is accepted. Invalid inputs receive 400, authentication/authorization 401/403, rate limit 429. Advisory results use HTTP 200.

Example (fictional demo, deterministic fallback):

```json
{
  "status": "available",
  "data_source": "synthetic",
  "sample_count": 15,
  "historical_sample_count": 0,
  "ai_min_amount": null,
  "ai_max_amount": null,
  "baseline_min_amount": 2500000,
  "baseline_max_amount": 3500000,
  "difficulty_level": null,
  "ai_available": false,
  "estimation_method": "baseline",
  "model_version": "vaka-price-baseline-v1",
  "dataset_version": "vaka-pricing-demo-v2",
  "reason": "این تخمین بر اساس داده‌های مصنوعی دمو است و قیمت واقعی بازار نیست.",
  "currency_code": "IRR",
  "is_advisory": true,
  "price_estimate_id": "<UUID when saved>",
  "persistence_status": "saved"
}
```

Select both `ai_min_amount` and `ai_max_amount` when `estimation_method == "ai"`; otherwise use both baseline amounts when available. The old `suggested_*` response fields are removed; the database fields retain their names and store the selected pair. The exact reason may differ. Display IRR consistently or convert to toman for presentation only (10 IRR = 1 toman). Do not include goods costs or fees. Never overwrite employer-entered wage automatically. If form inputs change, invalidate the displayed estimate. `status`: `available` (range present), `insufficient_data` (no grounded range), `disabled`, or `unavailable` (source failure). On nonavailable outcomes amounts/ID are null. `estimation_method`: `ai`, `baseline`, or null. Mock is not live AI and uses the baseline. Difficulty is optional 1–5 (initial implementation scale, not calibrated). `persistence_status`: `saved`, `not_applicable`, `unavailable`; if a separate estimate write fails, the advisory range remains available with null ID. Synthetic source must be visibly labeled by the frontend regardless of AI explanation. `PriceEstimate.task` remains null until any future explicit association workflow; current API never modifies an existing task.

## Algorithm and architecture

`historical_pricing.py` is a provider-independent deterministic engine. Match exact category and city, duration within factor two, rank by skill coverage, urgency and duration proximity. Require five samples, cap at 30, normalize wages linearly by duration and take interpolated 25th/75th percentiles. These are prototype parameters, not validated market rates. Synthetic fixtures use fixed profiles and do not simulate skill/urgency differences. AI receives the current task and the same selected samples (gross wage, duration, urgency, matching skill count), without the Python IQR or history identities. `analyze_price` estimates independently. Both AI amounts must be valid or both are null; no blending. A broad prototype guard allows amounts between half the minimum and twice the maximum duration-normalized sample wages, capped at BIGINT_MAX; this is not calibrated. Timeout, null or malformed/out-of-guard output uses the baseline. JSON fixture read failure returns `unavailable`, never queries history. No claim of real market accuracy or calibrated uncertainty is made.

`synthetic_pricing.py` chooses one source; `django_price_history.py` is lazy and gated; `price_suggestion.py` orchestrates; `tasks/ai_pricing.py` validates and persists advisory provenance. The existing Adapter/Factory and AT-01 contract are preserved.

## Verification before merge

From `backend` in PowerShell, with venv active and the project's test database configured:

```powershell
$env:VAKA_AI_PROVIDER = 'disabled'
$env:VAKA_PRICE_DATA_SOURCE = 'disabled'
python -m pytest --reuse-db -q
python manage.py makemigrations --check --dry-run
python -m pip check
```

The integration tests override source mode and mock AI. They include test-only settlement rows in Django's test DB, not in the configured application DB. Check Swagger `/api/docs/` and verify manual wage entry remains independent. For an optional single paid synthetic provider smoke, use a valid configured key:

```powershell
$env:VAKA_AI_PROVIDER = 'avalai'
$env:VAKA_RUN_LIVE_PRICE_SMOKE = '1'
python -m ai.experiments.smoke_price_suggestion
Remove-Item Env:VAKA_RUN_LIVE_PRICE_SMOKE -ErrorAction SilentlyContinue
$env:VAKA_AI_PROVIDER = 'disabled'
```

Record actual test and smoke results in the PR, including failures or limitations; do not claim the integration or provider has passed until verified.
