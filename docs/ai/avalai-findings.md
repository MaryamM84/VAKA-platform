# AvalAI Spike Findings

**Task:** T4-W2-06 — AvalAI Spike & M8 Recommendation Baseline Preparation  
**Verification date:** 2026-12-10  
**Related items:** M8, AT-01, AT-12, AI Preparation  
**Status:** AvalAI experiments completed to date; M8 non-AI baseline and final Sprint 5 integration plan pending.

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

All four relevant tasks ranked above both irrelevant tasks. Precision@5 = 4/5 = 0.80, the maximum possible for this sample. This is a semantic-only smoke test, not the final hybrid M8 result or a non-AI baseline. Similarity is not a probability. A separate repeatable labeled dataset with multiple workers and a non-AI baseline is required for meaningful comparison.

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

Proposed fallback policy: when AI is unavailable or its output is invalid, omit the AI price suggestion and allow manual task creation subject to normal backend validation. When historical data is missing, do not fabricate a price. When embeddings are unavailable, use the non-AI ranking baseline once implemented.

The current tests verify experiment-level behavior only. They do not prove that Django task creation or the frontend remains available during an AI failure. The non-AI recommendation fallback and end-to-end integration tests are pending.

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

## 10. Initial Sprint 5 Integration Direction

- Keep AvalAI calls in a dedicated backend AI module, with a shared provider interface and controlled timeouts.
- Use `gpt-5.4-mini` for advisory task analysis and price suggestions grounded in eligible historical wage data. Map validated output to the existing `PriceEstimate` model where appropriate.
- Build M8 using the FS initial weights: category/interests 30%, distance 25%, availability 20%, successful history/rating 15%, semantic similarity 10%. Use `text-embedding-3-small` for the semantic component; validate eligibility in application code.
- Keep manual task creation independent of AI availability; use rule-based ranking when semantic enrichment fails. Validate structured outputs locally and avoid sending sensitive personal data to the external provider.
- Confirm runtime compatibility, dependency versions, credit validity and end-to-end fallback tests before deployment. Finalize the integration plan after baseline evaluation.

## 11. Acceptance Criteria Status

| Criterion | Status |
|---|---|
| Account, credit expiration, available models, latency and structured JSON tested | Completed within spike scope |
| Fallback behavior for missing data or unavailable external AI analyzed without blocking task creation | Analyzed and experiment-level tests passed; Django end-to-end behavior not verified |
| Repeatable labeled sample dataset and non-AI baseline for M8 Precision@5 | Pending |
| Findings, limitations and Sprint 5 integration plan documented | In progress; findings recorded, final integration plan pending |

## 12. Next Steps

Prepare the repeatable labeled dataset, implement and evaluate the non-AI baseline, record per-worker and aggregate Precision@5, and finalize the Sprint 5 integration plan. Do not claim a quality improvement over the baseline until both approaches have been evaluated on the same labeled dataset.

## References

- VAKA Feasibility Study, sections 6, 8.2 and 12 (M8, AI price suggestion, AT-01 and AT-12).
- [VAKA backend task models](https://github.com/MaryamM84/VAKA-platform/blob/main/backend/tasks/models.py).
- [AvalAI documentation](https://docs.avalai.ir/).
