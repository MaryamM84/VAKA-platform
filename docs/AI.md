# AI features in VAKA

An employer has two decisions to make before publishing a task: whether the description and duration give the executor a realistic brief, and what to offer for the work. An executor has a different problem: finding a suitable task among the open listings. VAKA provides a separate advisory service for each decision.

| Feature | Where a user can try it | Decision it supports |
| --- | --- | --- |
| Task consistency (AT-01) | Employer task wizard at `/employer/tasks/create`, under **بررسی هوشمند مأموریت** | Revise a conflicting description or an implausible duration before workers bid. |
| Wage range | Authenticated employer in Swagger at `/api/docs/`, using `POST /api/tasks/price-suggestion/` | Set a labor budget using comparable work, with a range, source, sample count and explanation. The wizard's budget card currently shows a fixed demo amount. |
| Personalized tasks (M8) | Approved active executor at `/marketplace`, under **مأموریت‌های پیشنهادی برای شما** | Compare up to five feasible tasks by fit, see why each matched and open its details. |

## 1. Review a task before publication

In the wizard, enter a title, description and duration, then select the smart check. For example, use «شمارش موجودی فروشگاه», «۲۰۰ محصول را بشمارید و تعداد هر کدام را در اکسل وارد کنید» and five minutes. The title may match the description while the duration needs review. The employer sees the reason and any suggested duration, and can edit the form or continue with the original values. Changing the inputs clears the displayed check. [Wizard component](../frontend/src/components/task-creation/TaskConsistency.tsx)

An active employer can run the same read-only check with `POST /api/tasks/ai-consistency/`. Send only the three fields below. The title is limited to 180 characters, both text fields must be nonblank, and duration is 1–300 minutes.

```json
{
  "title": "شمارش موجودی فروشگاه",
  "description": "۲۰۰ محصول را بشمارید و تعداد هر کدام را در اکسل وارد کنید",
  "estimated_duration_minutes": 5
}
```

AvalAI returns structured judgments for `title_description_consistent` and `duration_is_reasonable`, plus a reason and an optional `suggested_duration_minutes`. Both judgments must be true for `consistent`. A false or uncertain judgment gives `needs_review`. When the provider is disabled, times out or returns unusable output, the service returns HTTP 200 with `status=unavailable`, `ai_available=false` and null analysis fields. Branch on `status` to distinguish this case from a successful check. [Service](../backend/ai/services/task_consistency.py) · [Preview contract](../backend/tasks/ai_preview.py)

Preview writes nothing. Creating a draft with `POST /api/tasks/` (201) and publishing it with `POST /api/tasks/{task_id}/publish/` (200) each run a fresh synchronous check after the domain write and return the outcome under `ai_consistency`. A provider failure leaves the successful write intact. Normal authorization, duration and lifecycle rules still apply. The task does not store the analysis. [Create and publish views](../backend/tasks/views.py) · [Integration tests](../backend/tests/test_ai_task_integration.py)

## 2. Estimate the labor budget

For an employer pricing an unfamiliar errand, a range shows how comparable wages vary and leaves room to choose the final offer. Goods, reimbursements and platform fees are outside the estimate. On the current frontend, the budget card displays a hardcoded 250,000 toman and a “۷۹٪” badge. Neither value comes from the pricing service. Use the endpoint below to demonstrate a calculated estimate. [Budget step](../frontend/src/components/task-creation/steps/Step4Budget.tsx) · [Pricing API](../backend/tasks/ai_pricing.py)

**Try a repeatable example.** Set `VAKA_PRICE_DATA_SOURCE=synthetic` and `VAKA_AI_PROVIDER=disabled`, restart the backend, and authorize in Swagger as an active employer. From `GET /api/task-categories/`, take the active category ID for «خرید گل و هدیه» under «خرید و تهیه اقلام». The example uses the UUID in the repository catalog snapshot. Substitute the ID from your database if it differs. Submit this body to `POST /api/tasks/price-suggestion/`.

```json
{
  "category_id": "2208e536-60f3-4dd6-980d-62bf7b103941",
  "title": "خرید و تحویل گل",
  "description": "یک دسته گل بخرید و به مقصد برسانید",
  "city": "تهران",
  "estimated_duration_minutes": 60,
  "urgency": "NORMAL",
  "skill_ids": []
}
```

With the matching catalog and fixture this selects 15 samples and returns `status=available`, `estimation_method=baseline` and a range of **2,500,000–3,500,000 IRR** (250,000–350,000 toman). Synthetic wages are fictional. For a model-generated range on the same inputs, select the configured AvalAI provider. The API accepts a title up to 180 characters, description up to 4,000, city up to 100, and duration of 1–300 minutes. Urgency defaults to `NORMAL`. An optional list accepts up to 50 distinct skill IDs belonging to the category or to no category. [Demo samples](../backend/ai/datasets/price_samples.json) · [Request and response tests](../backend/tests/test_ai_price_api.py)

| Stage | How the estimate is produced |
| --- | --- |
| Choose the source | `synthetic` uses 300 fictional samples across six categories in Tehran and Karaj. `historical` reads only the requesting employer's approved, completed IRR settlements in the past 90 days. It considers up to 200 recent rows, matches the city of the first stop, and uses gross labor and accepted bid duration. Each task contributes at most once. The server selects one source per request. |
| Establish a baseline | Match category, city and durations within a factor of two. Prefer shared skills, matching urgency and closer durations. Take up to 30 samples and require at least five. Scale each wage to the requested duration and take the 25th and 75th percentiles. |
| Ask the model | AvalAI receives the current task and selected sample attributes. It estimates its own range and can explain difficulty (1–5). Both bounds must pass validation against the normalized sample wages. Disabled AI, mock pricing, invalid output or provider failure yields the available baseline pair. |
| Return and record | Read `ai_min_amount` and `ai_max_amount` for method `ai`, or the two `baseline_*_amount` fields for `baseline`. Show `data_source`, `sample_count`, currency and reason with the range. A successful estimate saves a separate `PriceEstimate` with provenance and a null task reference. A failed estimate write leaves the range available with `persistence_status=unavailable` and no ID. |

Too few matches gives `insufficient_data`, an inactive source gives `disabled`, and a source read failure gives `unavailable`. These advisory outcomes let the employer enter a wage manually. The service leaves the task budget, bids and wallet balances under their existing workflows. [History selection](../backend/ai/services/django_price_history.py) · [Baseline calculation](../backend/ai/services/historical_pricing.py) · [Model selection and fallback](../backend/ai/services/price_suggestion.py)

## 3. Discover tasks that fit the executor

Sign in as an active user with the EXECUTOR role and an approved, active executor profile. With the server set to `VAKA_RECOMMENDER_DATA_SOURCE=historical`, visit the marketplace. The panel requests `GET /api/discovery/recommendations/` for the signed-in executor and shows each task's title, match score, distance, Persian reasons and a details link. For a live-data demo, configure service area and recurring availability and provide an open task that fits both. An empty eligible set gives an empty list. Opening a recommendation leaves the decision to bid with the executor. [Marketplace panel](../frontend/src/components/home/RecommendedTasks.tsx) · [API permissions and schema](../backend/tasks/ai_recommendations.py)

1. **Filter for feasibility.** Exclude the executor's own tasks, expired or non-open tasks, prior bids, conflicts with accepted work and tasks outside the service area or available time. Live matching checks all stops using approximate locations and scores distance using the farthest stop. The schedule must contain a contiguous feasible interval in the executor's time zone.
2. **Score the eligible tasks.** The rule-based baseline combines category/skill fit (30), distance (25), availability (20) and history (15), dividing by 90. Live history uses accepted completed/cancelled tasks and visible employer-to-executor ratings where available. Missing history has a neutral score.
3. **Match interests by meaning.** The hybrid ranker embeds up to 12 distinct interests, using preferred category and skill names if there are no interests. It compares them with the task title, description, category and skills. The best clipped cosine similarity supplies the remaining 10% of the hybrid score. The other four signals keep their weights as percentages. Ties resolve by task ID. Reasons come from the scoring components.
4. **Return the top five.** Read `ranking_method`, `ai_available`, `eligible_count`, and each result's `components` and `match_reasons`. The 0–1 score measures fit. If required embeddings are unavailable, or a live request exceeds 192 eligible candidates, the entire eligible set uses the normalized baseline. The bidding endpoint checks eligibility again when the executor submits a bid.

[Live input preparation](../backend/ai/recommendations/live_inputs.py) · [Runtime, history and fallback](../backend/ai/recommendations/service.py) · [Hybrid ranker](../backend/ai/recommendations/hybrid.py)

**Demo without marketplace history.** Set `VAKA_RECOMMENDER_DATA_SOURCE=synthetic`, restart and call `GET /api/discovery/recommendations/?demo_worker_id=W001` in Swagger with an approved executor's token. The response uses the fixture clock and marks the IDs with `is_demo=true`. The marketplace panel sends no fixture ID and displays only real tasks. The live endpoint derives the worker from the token and rejects a demo ID. Responses carry `Cache-Control: private, no-store`. [API tests](../backend/tests/test_ai_recommendation_api.py)

## Backend setup and provider boundaries

Use the project's [local setup](README.md#local-development-windows--powershell) and a migrated PostgreSQL/PostGIS database. Set the variables in the backend environment and restart Django. In Swagger at `/api/docs/`, authorize with the appropriate user's access token. The three standalone advice endpoints each throttle at 20 requests per hour per authenticated user through DRF's cache. Invalid input, missing credentials, insufficient permissions and throttling use the usual 400, 401, 403 and 429 responses.

| Setting | Behavior |
| --- | --- |
| `VAKA_AI_PROVIDER` | Defaults to `disabled`. Use `avalai` for external inference or `mock` with Django debug enabled for deterministic development checks. |
| `AVALAI_API_KEY`, `AVALAI_BASE_URL`, `AVALAI_MODEL`, `AVALAI_TIMEOUT_SECONDS` | Configure credentials on the backend only. The default endpoint is `https://api.avalai.ir/v1`, the text model is `gpt-5.4-mini`, and the SDK timeout defaults to 8 seconds with zero SDK retries. External inference uses provider credit. |
| `VAKA_PRICE_DATA_SOURCE` | `disabled` (default), `synthetic` or `historical`. An active source with enough samples supports pricing even with AI disabled. |
| `VAKA_RECOMMENDER_DATA_SOURCE` | `disabled` (default), `synthetic` or `historical`. An active source supports baseline ranking even with AI disabled. |
| `VAKA_RECOMMENDER_ALLOW_LIVE_AI` | Defaults to false. Historical AvalAI ranking requires an explicit opt-in to sending real task and interest text after deployment privacy review. This flag is specific to recommendations. |
| `VAKA_RECOMMENDER_PERSIST_CACHE` | Defaults to false. For shared caching of synthetic AvalAI embeddings, enable it and provision the dedicated table with `python manage.py createcachetable m8_embedding_cache`. The cache stores validated vectors for 24 hours, with a 4,096-entry culling target. Live embeddings remain request-local. |

The adapter factory isolates Django services from the AvalAI SDK. Text analysis uses structured responses, validates fields locally and normalizes provider errors. The embedding adapter uses `text-embedding-3-small`, checks 1,536-dimensional vectors and batches up to 32 texts of at most 2,000 characters each. Consistency sends the employer's task text and duration. Pricing also sends city, category, skills, urgency and comparable wage attributes. Ranking sends task and interest text as described above. Free-text fields can contain personal details. Keep keys server-side and use fictional text for demonstrations. [Adapter factory](../backend/ai/adapters/factory.py) · [Text adapter](../backend/ai/adapters/avalai.py) · [Embeddings](../backend/ai/adapters/embeddings.py) · [Django settings](../backend/config/settings.py)

## Evaluation and verification

**What the ranking experiment measured.** The frozen fixture contains 50 synthetic workers, 330 candidate tasks, 855 history records and 16,500 worker–task labels. Category and skill IDs come from catalog snapshots. Relevance labels come from authored persona/scenario rules. The evaluator reads labels separately from ranking inputs. Precision@5 counts relevant tasks in the top five for each worker, divides by five even when fewer results exist, then averages across workers. [Dataset manifest](../backend/ai/datasets/metadata.json) · [Label review sheet](../backend/ai/datasets/label_review.csv) · [Evaluator](../backend/ai/experiments/evaluate_hybrid.py)

| Recorded split | Baseline P@5 | Selected multi-interest hybrid P@5 | Workers using semantic ranking |
| --- | ---: | ---: | ---: |
| Development, 10 workers | 74% (37/50) | 78% (39/50) | 10/10 |
| Previously observed evaluation, 40 workers | 68% (136/200) | 71.5% (143/200) | 38/40 |

The hybrid returned seven more relevant tasks in the 200 evaluation slots, with zero ineligible top-five results. Two workers used baseline fallback and remain in the metric. The profiles share a synthetic candidate pool, and the evaluation split had already been observed. An independent quality estimate requires new profiles and tasks with independently reviewed labels. These runs measure ranking relevance only. Wage accuracy, hours saved and production user outcomes have not been measured here. [Development report](../backend/ai/experiments/results/m8-avalai-final-development.json) · [Evaluation report](../backend/ai/experiments/results/m8-avalai-v4-evaluation.json)

Earlier AvalAI experiments exercised structured Persian output and semantic matching. Five synthetic calls per feature averaged 2.006 seconds for price suggestion and 1.310 seconds for semantic recommendation in that spike. These timings cover the experiment workload. The saved JSON reports preserve individual runs and alternative ranker versions. [Latency report](../backend/ai/experiments/latency_results.json) · [Experiment reports](../backend/ai/experiments/results/)

**Reproduce locally.** From `backend/` with the project environment active, run the following PowerShell commands. The first two use synthetic inputs and need no provider key. Use a fresh output filename for each evaluator run. The final command uses the project's configured Django test database and exercises the AI services and HTTP integration with test doubles.

```powershell
python ai/datasets/validate_dataset.py
python -m ai.experiments.evaluate_hybrid --provider mock --split development --output m8-local-check.json
$env:VAKA_AI_PROVIDER = "disabled"
python -m pytest (Get-ChildItem tests/test_ai_*.py).FullName -q
```

For a paid synthetic comparison, select `--provider avalai`. The observed evaluation split also requires `--split evaluation --allow-seen-evaluation`. The evaluator validates the frozen dataset hashes, refuses to overwrite reports and flags incomplete semantic coverage. Keep original reports alongside their experiment data. [Consistency preview tests](../backend/tests/test_ai_task_preview.py) · [Pricing service tests](../backend/tests/test_ai_price_suggestion.py) · [Hybrid ranking tests](../backend/tests/test_ai_hybrid_recommender.py)
