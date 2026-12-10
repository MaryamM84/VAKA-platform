# AI Spike and M8 Recommendation Baseline

**Task:** T4-W2-06 — AvalAI Spike & M8 Recommendation Baseline Preparation  
**Verification date:** 2026-12-10  
**Related items:** M8, AT-01, AT-12, AI Preparation  
**Status:** Sprint 4 technical spike and offline baseline completed; Sprint 5 production integration pending.

## 1. Purpose and Scope

This technical spike evaluates AvalAI for VAKA's AI-assisted task creation, wage suggestion and task recommendation features. It investigates API access, structured responses, semantic similarity, latency and failure handling before Sprint 5 integration. AI is advisory: task validation, final pricing and other business decisions remain under application and user control.

## 2. Test Environment

| Item | Configuration |
|---|---|
| Provider | AvalAI |
| Base URL | `https://api.avalai.ir/v1` |
| APIs | Responses, Embeddings and Models |
| Local environment | Windows, Python 3.14.7, isolated `.venv` |
| Libraries | `openai`, `python-dotenv` |
| Text model | `gpt-5.4-mini` |
| Embedding model | `text-embedding-3-small` |
| Request settings | 30-second timeout; automatic retries disabled; default service tier |
| Test data | Synthetic Persian tasks and worker profiles |

The project Dockerfile uses Python 3.12; compatibility with that runtime has not yet been tested. API credentials are stored locally in `.env` and must not be committed. SDK versions should be recorded and pinned for reproducibility.

## 3. Account and Credit Verification

- The AvalAI account and API key were verified through successful authenticated requests.
- Three active OpenAI Special credit packages were observed in the account panel.
- Package expiration dates: 17 Dey 1405 (two packages) and 18 Dey 1405 (one package), Solar Hijri calendar.
- The general account balance was zero at verification time. Successful test requests were nevertheless observed.
- The package guidance recommends a general balance of at least 100,000 Toman. Flex service-tier usage is not covered by these packages; the experiments did not request Flex.
- Exact package balances and credentials are omitted because the repository is public. Billing attribution and actual per-request charges were not independently verified.

Reference: [AvalAI credit packages](https://docs.avalai.ir/fa/credit-packages).

## 4. API Connectivity and Model Availability

The first connection attempt returned HTTP 401 (`AuthenticationError`). A subsequent request succeeded; the exact cause of the initial failure was not independently established.

| Connectivity metric | Observed result |
|---|---|
| Model | `gpt-5.4-mini` |
| Response status | Completed |
| Persian text generation | Passed |
| Latency | 1.87 s |
| Input / output / total tokens | 23 / 16 / 39 |

The Models API returned 369 model IDs in 2.62 seconds. All 19 model IDs from the supplied OpenAI Special package list were present, including both selected VAKA models. Successful inference was verified only for `gpt-5.4-mini` and `text-embedding-3-small`; listing does not establish inference access or billing coverage for every model.

Evidence: `backend/ai/experiments/test_avalai.py`, `backend/ai/experiments/list_models.py`.

## 5. Structured JSON Output (AT-01 Preparation)

A Persian flower-purchase and delivery task with an estimated duration of 60 minutes was submitted using a strict JSON Schema via the Responses API.

| Metric | Observed result |
|---|---|
| Model | `gpt-5.4-mini` |
| Response status | Completed |
| Latency | 2.88 s |
| Total tokens | 376 |
| JSON parsing | Passed |
| Suggested category | خرید و تحویل کالا |
| Suggested duration | 60 minutes |
| Duration considered reasonable | True |
| Needs review | False |

The response included category, required skills, suggested duration, duration assessment, review flag and an explanation in Persian. This establishes initial structured-output feasibility; category mapping and full local schema validation for this experiment are still pending. The 1–300 minute rule must remain enforced independently by the backend.

Evidence: `backend/ai/experiments/test_structured_output.py`.

## 6. AI Price Suggestion

The experiment supplied a 60-minute, normal-urgency flower purchase/delivery task in Tehran with three synthetic historical wages: 2,500,000, 3,000,000 and 3,500,000 IRR. Only labor wages were considered, excluding the cost of goods.

| Metric | Observed result |
|---|---|
| Model | `gpt-5.4-mini` |
| Response status | Completed |
| Latency | 2.17 s |
| Input / output / total tokens | 459 / 180 / 639 |
| Suggested minimum | 2,500,000 IRR (250,000 Toman) |
| Suggested maximum | 3,500,000 IRR (350,000 Toman) |
| Difficulty level | 2/5 |
| Local JSON and price-rule validation | Passed |

The response used the supplied price range and included a Persian explanation. The experiment checks integer amounts, ordered bounds, historical bounds, currency, difficulty and non-empty explanation. The 1–5 difficulty scale and historical bounds are provisional experiment rules, not approved production pricing rules. Synthetic prices do not establish market accuracy. The output is advisory and the user retains manual price entry.

Evidence: `backend/ai/experiments/test_price_suggestion.py`.

## 7. Embedding and Semantic Recommendation (M8 Preparation)

One synthetic worker profile (interests, skills and completed tasks) and six candidate tasks were embedded in a single request. Candidates were ranked by cosine similarity.

| Metric | Observed result |
|---|---|
| Model | `text-embedding-3-small` |
| Embedding dimensions | 1536 |
| Latency | 1.14 s |
| Total tokens | 314 |
| Relevant tasks in top five | 4 |
| Precision@5 | 0.80 |

| Rank | Task ID | Task | Cosine similarity | Relevant |
|---:|---|---|---:|---|
| 1 | T001 | خرید و تحویل دسته گل | 0.5190 | Yes |
| 2 | T003 | تهیه هدیه تولد | 0.4648 | Yes |
| 3 | T002 | دریافت بسته پستی | 0.3724 | Yes |
| 4 | T004 | خرید اقلام فروشگاهی | 0.3543 | Yes |
| 5 | T006 | مرتب‌سازی و نظافت منزل | 0.2949 | No |
| 6 | T005 | شست‌وشوی خودرو | 0.2638 | No |

All four relevant tasks ranked above both irrelevant tasks. Precision@5 = 4/5 = 0.80, the maximum possible for this sample. This is a semantic-only smoke test, not the final hybrid M8 result or a non-AI baseline. Similarity is not a probability. The separate V2 dataset and non-AI baseline are described in Sections 10–12.

Evidence: `backend/ai/experiments/test_embeddings.py`.

## 8. Fallback and Error Handling

Five automated unit tests were executed with mocked responses and no live API calls during the tests.

| Scenario | Observed behavior | Result |
|---|---|---|
| External API failure | Price experiment returns failure and reports manual price entry remains available | Pass |
| Missing historical data | Skips API call and reports manual price entry remains available | Pass |
| Invalid JSON | Rejects malformed output | Pass |
| Invalid price range | Rejects invalid bounds | Pass |
| Duration of 301 minutes | Rejects invalid duration before calling AI | Pass |

**Total:** 5/5 passed in 0.075 seconds.

Proposed fallback policy: when AI is unavailable or its output is invalid, omit the AI price suggestion and allow manual task creation subject to normal backend validation. When historical data is missing, do not fabricate a price. When embeddings are unavailable, use the offline non-AI ranking baseline described below as the proposed fallback.

The current tests verify experiment-level behavior only. They do not prove that Django task creation or the frontend remains available during an AI failure. The offline ranker is now implemented; automatic fallback orchestration and end-to-end integration tests remain pending.

Evidence: `backend/ai/experiments/test_price_fallback.py`.

## 9. Latency Benchmark

Each capability was executed five times sequentially with the same synthetic input and a one-second pause between runs within each benchmark. The measured times are the API request durations printed by the experiment scripts, rounded to two decimals before summary calculation; they do not represent full Django or frontend latency.

| Run | Price suggestion (s) | Semantic recommendation (s) |
|---:|---:|---:|
| 1 | 1.97 | 1.87 |
| 2 | 1.95 | 0.62 |
| 3 | 1.97 | 0.72 |
| 4 | 2.16 | 1.45 |
| 5 | 1.98 | 1.89 |
| Mean | 2.006 | 1.310 |
| Median | 1.97 | 1.45 |
| Minimum | 1.95 | 0.62 |
| Maximum | 2.16 | 1.89 |
| Successful runs | 5/5 | 5/5 |
| Observed success rate | 100% | 100% |

All ten benchmark requests passed the experiment checks. These results support preliminary feasibility, not a production SLA, load-test result or pricing/recommendation accuracy guarantee. Five repeated requests per capability are insufficient to establish reliable tail latency or long-term availability.

Evidence: `backend/ai/experiments/benchmark_latency.py`, `backend/ai/experiments/latency_results.json`.

## 10. M8 Dataset V2

The primary evaluation fixture is `vaka-m8-synthetic-v2`, generated from the supplied VAKA public category and skill catalog snapshots. The original small V1 fixture is retained for smoke testing only. V2 is evaluation data, not a training dataset.

| Item | Count |
|---|---:|
| Main categories / subcategories | 11 / 50 |
| Catalog skill IDs / distinct names | 82 / 36 |
| Synthetic workers / tasks | 50 / 330 |
| Workers with no history / with history | 10 / 40 |
| Historical outcomes | 855 (754 completed, 101 cancelled) |
| Labeled worker-task pairs | 16,500 |
| Relevant / eligible non-relevant / ineligible | 455 / 4,651 / 11,394 |
| Development / evaluation workers | 10 / 40 |

The generator uses seed 406 and a fixed fictional evaluation clock of 2026-12-14 07:00 +03:30. All 50 subcategories and the root-only miscellaneous category have candidate tasks. All 82 skill IDs occur in worker profiles. All user/task/history data and labels are synthetic. Scenario variants repeat across cities; 330 tasks does not mean 330 unique authored scenarios. The user's local validation reported success. The dataset README documents generation, review and limitations.

Labels are deterministic persona/scenario judgments, not independent human annotations. They share signals with ranking features, which may bias results. The review CSV supports independent review; edits must be applied through a separately versioned label revision, not assumed to update JSON automatically. Development and evaluation have disjoint worker IDs but share candidate tasks. Preserve the frozen V2 and its data hashes in result reports for reproducible comparisons.

Evidence: `backend/ai/datasets/` (or `datasets/m8_v2/`), including `metadata.json`, catalog snapshots, `workers.json`, `tasks.json`, `work_history.json`, `relevance_labels.json`, `label_review.csv`, `generate_dataset.py`, `validate_dataset.py`, and `README.md`.

## 11. Non-AI Baseline Design

Ranker version: `m8-baseline-v1`. Eligibility is evaluated before ranking. The offline implementation uses active/verified worker status, open/non-deleted tasks, proposal deadline, ownership, valid duration, city/service area and feasible availability overlap. This is a provisional fixture-specific policy, not the complete production authorization or discovery contract.

The FS initial non-semantic weights are normalized by their total of 90:

| Component | Raw weight | Normalized weight |
|---|---:|---:|
| Category and preferences (including explicit skill coverage) | 30 | 33.33% |
| Distance | 25 | 27.78% |
| Availability | 20 | 22.22% |
| Successful history and rating | 15 | 16.67% |

`score = (30*C + 25*D + 20*A + 15*H) / 90`, each component in [0,1].

Category fit is 1 for selected leaf/root, 0.5 for a sibling of a selected leaf, otherwise 0; explicit required skills use 80% category fit plus 20% exact skill-ID coverage. Distance uses Haversine and `1/(1+distance_km/radius_km)` with a default 10 km and minimum denominator radius 1 km. Availability uses `min(1, maximum same-day overlap / (2 * duration))`. History uses 70% completion fraction plus 30% mean completed rating divided by five, exact category where possible, otherwise root; missing history receives neutral 0.5. Cancelled work is not necessarily the worker's fault. Ties resolve by ascending task ID. Free-text interests are not scored directly by this baseline. The ranker does not read relevance labels; the evaluator loads them after ranking.

These component formulas are experimental implementation choices, not FS-mandated formulas. Confirm location, remote-task handling, timezone, skill matching, cancellation attribution and verification rules with the backend team before production integration. Ten baseline unit tests passed in the reference environment; the user's local unit-test output has not yet been supplied.

Evidence: `backend/ai/recommendations/baseline.py`, `backend/ai/experiments/test_baseline.py`, `backend/ai/experiments/evaluate_baseline.py`, `backend/ai/BASELINE_SETUP.md`.

## 12. Baseline Evaluation Results (AT-12 Preparation)

Precision@5 is the number of relevant tasks in the first five divided by five per worker, macro-averaged across workers. The denominator remains five even if fewer than five relevant candidates exist. Oracle ceiling is the mean of `min(5, relevant_count)/5`. Weights were fixed before the evaluation run; no tuning was performed on the evaluation set.

Both local user runs and the reference execution produced the following results:

| Metric | Development | Evaluation |
|---|---:|---:|
| Workers | 10 | 40 |
| Relevant recommendations / top-five slots | 37/50 | 136/200 |
| Macro Precision@5 | 74.00% | **68.00%** |
| Oracle ceiling | 100.00% | 94.50% |
| Mean eligible candidates | 105.00 | 101.40 |
| Invalid top-five recommendations | 0 | 0 |
| Eligibility mismatches | 0 | 0 |
| Exclusion reason mismatches | 0 | 0 |

| Experience cohort | Development (n) | Evaluation (n) |
|---|---:|---:|
| Cold start | 80.00% (2) | 77.50% (8) |
| Low experience | 70.00% (2) | 65.00% (8) |
| Experienced | 80.00% (3) | 58.33% (12) |
| High experience | 70.00% (2) | 72.50% (8) |
| Mixed outcomes | 60.00% (1) | 75.00% (4) |

Combined descriptive result: 173/250 = 69.20%; do not use this pooled value as the held-out comparison metric. The frozen evaluation reference is **0.68**. The cohort findings are exploratory given small sample sizes. The gap to the oracle is 26.5 percentage points, not a guaranteed achievable gain from AI. The zero mismatches show agreement with fixture eligibility judgments, not proof of production safety or correctness. No hybrid improvement is claimed; the earlier 80% embedding smoke test is a different dataset and cannot be compared directly to 68%.

Reproduce from `backend/ai` (Windows CMD):

```cmd
python datasets\validate_dataset.py
python experiments\test_baseline.py
python experiments\evaluate_baseline.py --split development
python experiments\evaluate_baseline.py --split evaluation
```

If the dataset is nested, use `datasets\m8_v2\validate_dataset.py` instead. The evaluator detects either layout. It uses standard-library Python only, without AI credentials, API calls or Django. Reports contain dataset hashes, scoring weights, per-worker top five and component scores.

Evidence: `backend/ai/experiments/baseline_development_results.json` and `backend/ai/experiments/baseline_evaluation_results.json`.

## 13. Sprint 5 Integration Plan

The following is a proposed plan; it is not evidence that production endpoints, UI or deployment are complete.

| Workstream | Implementation direction | Verification / exit evidence |
|---|---|---|
| Provider and configuration | Centralize AvalAI Responses and Embeddings calls; use environment secrets, bounded timeouts, error mapping and validated responses. Pin compatible dependencies and test in Python 3.12. Confirm credit expiry and service tier. | Provider unit tests, deployment configuration review, successful controlled integration calls. |
| AT-01 task analysis | Keep the 1–300 minute hard constraint in application/database validation. Use structured AI output only to flag possible duration/title/description inconsistency. Validate locally and map catalog IDs rather than accepting arbitrary AI categories. | 301-minute request rejected without AI dependency; malformed output handled; advisory UI behavior verified. |
| Price suggestion | Retrieve authorized comparable historical wages; account for category, duration, difficulty, geography, skills and urgency when available. Exclude goods cost. Use `gpt-5.4-mini` for an advisory range and explanation; validate currency, amounts and model output before mapping to `PriceEstimate`. Confirm difficulty semantics and historical filtering with team. | Valid range, manual edit, missing history, timeout, invalid JSON/range and full task creation without AI. |
| M8 input adapter and eligibility | Map real Django tasks, executor preferences, skills, availability and histories into a ranker input. Reuse production discovery/authorization rules; confirm timezones, locations and remote handling. | Integration tests for open/expired/own/assigned tasks, missing inputs, cold start and citywide coverage. |
| M8 hybrid ranker | Build bounded semantic similarity from `text-embedding-3-small`; combine with FS initial weights 30/25/20/15/10. Use the same non-semantic signals and eligibility for controlled comparison. Define cosine-to-score mapping on development data; batch/cache embeddings with model/version and input invalidation. Do not send unnecessary personal information. | Unit tests for vector validation, deterministic ranking, cache invalidation and score explanations. |
| Fallback and UI | Return the non-AI baseline when semantic enrichment fails; do not silently replace missing price history with invented prices. Keep task creation and user-selected wage independent of AI success. Expose concise advisory explanations; coordinate endpoint contracts with frontend/backend owners. | End-to-end outage/timeout tests, manual task submission, usable recommendations without AI. |
| AT-12 evaluation | Freeze baseline, dataset hashes, split, eligibility, and metric. Tune only on development workers, then evaluate hybrid on the same 40 workers. Compare with 68%, report absolute percentage-point difference, cohort results, invalid recommendations, latency and coverage. Review labels independently; if labels change, version them and rerun both methods. | Reproducible baseline/hybrid reports, documented limitations and results even if no improvement. |

Hybrid formula proposal: `0.30*C + 0.25*D + 0.20*A + 0.15*H + 0.10*S`. `S` is a validated bounded semantic score; a raw cosine is not a probability. On semantic-service failure use the normalized four-component baseline instead. Do not tune against the held-out evaluation results. No fine-tuning or model training is required for this initial approach.

Dependencies: confirm production category/skill IDs, historical wage availability, real executor data and discovery rules; coordinate with backend, frontend and deployment owners. Keep credentials and billing information private. Record model/SDK versions, monitor failures and latency, avoid logging sensitive request content, and re-check credits before release. Production latency targets, caching lifetime and API routes are to be agreed with the team rather than treated as existing requirements.

## 14. Acceptance Criteria and Remaining Risks

| T4-W2-06 acceptance criterion | Status and evidence |
|---|---|
| Account, credit expiration, models, latency and structured JSON tested | Completed within spike scope; Sections 2–9 and experiment scripts. |
| Missing data / unavailable AI fallback analyzed without blocking task creation | Analysis and five mock experiment tests completed; Section 8. Actual Django/UI fallback remains Sprint 5 work. |
| Repeatable sample dataset and simple non-AI baseline prepared for M8 Precision@5 | Completed; Sections 10–12, dataset generator/validator and locally reproduced evaluation reports. |
| Findings, limitations and Sprint 5 integration plan documented | Documented in this report; production integration and team review are not yet completed. |

Remaining risks: synthetic relevance bias, repeated scenarios, shared task pool, small cohort sample sizes, limited live API benchmarks, provisional location/time/skill/history rules, unverified production Python compatibility, unknown exact initial 401 cause, credit expiration, no validated real-world price accuracy, and no end-to-end AI fallback or hybrid result yet. These do not invalidate the technical spike, but constrain the claims that can be made from it.

Before closing the card: save this report under `docs/ai/ai-spike-and-baseline.md`, confirm local baseline unit tests, check that `.env`, `.venv`, and other local secrets/artifacts are excluded, then review Git changes, commit the intended evidence and open a PR according to team workflow. Do not mark production AI or AT-12 improvement as achieved merely because this preparation task is complete.

## References

- VAKA Feasibility Study: M8, initial recommendation weights, AI price suggestion, AT-01 and AT-12.
- [VAKA backend task models](https://github.com/MaryamM84/VAKA-platform/blob/main/backend/tasks/models.py) and [executor models](https://github.com/MaryamM84/VAKA-platform/blob/main/backend/accounts/models.py).
- VAKA public catalog snapshots supplied by project member: `/api/task-categories/`, `/api/skills/`.
- [AvalAI documentation](https://docs.avalai.ir/).
