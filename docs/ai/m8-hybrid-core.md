# M8 hybrid recommender — offline core

S5-05. The selected ranker is `m8-hybrid-multi-interest`, formerly experimental v4. Only this hybrid implementation is retained; the frozen Python baseline remains unchanged for evaluation and fallback. The embedding capability is separate from text generation and pricing. This document preserves the offline experiment design; runtime integration is documented in [the recommendation API guide](../api/task-recommendations.md).

## Ranking and fallback

1. Apply the frozen baseline eligibility and four scores (category/skills 30%, distance 25%, availability 20%, history 15%). Ineligible tasks are never sent for semantic ranking.
2. Encode up to 12 distinct nonempty declared work interests separately. If there are no interests, encode the combined preferred category and skill names instead. Task inputs are title, description, category name and required skill names. Explicit identity, geography, finance, bio and historical text fields are excluded; location, availability, category, skills and history are handled by Python. Free text can itself contain private information; real user data requires a separate privacy policy before enabling external embedding requests.
3. The semantic component is the maximum clipped cosine similarity across the interest vectors, in [0, 1], not a probability. The hybrid score is 0.30 category + 0.25 distance + 0.20 availability + 0.15 history + 0.10 semantic. Ties use task ID. Profiles with more interests may have more opportunities for high matches.
4. On missing profile text or invalid/unavailable embeddings, return the exact normalized baseline ranking for the entire worker. Never mix scoring scales within one ranking. Persian match reasons are generated from observed components, not a new LLM call.

Embedding batches are limited to 32 inputs and 2,000 characters per input. The bounded request-local cache deduplicates text by SHA-256. The offline evaluator remains process-local; the runtime has optional shared synthetic caching documented in the API guide. AvalAI uses `text-embedding-3-small` and validates 1536-dimensional vectors, indices, lengths, finite values and nonzero norms. Mock uses deterministic hashed tokens, not semantic AI evidence.

## Reproduce (from backend with existing virtualenv)

```cmd
python -m pytest tests/test_ai_hybrid_recommender.py -q
python -m ai.experiments.evaluate_hybrid --provider mock --split development
python -m ai.experiments.evaluate_hybrid --provider avalai --split development
python -m ai.experiments.evaluate_hybrid --provider avalai --split evaluation --allow-seen-evaluation
```

The AvalAI commands explicitly opt in to paid calls using `backend/.env` and existing process variables (process values take priority). The default dataset is `backend/ai/datasets`; `--dataset PATH` may point to an identical fixture. All seven frozen SHA-256 hashes are checked, accepting equivalent CRLF checkout bytes. `--provider disabled` runs baseline-only. The evaluator writes default or bare filenames to `backend/ai/experiments/results/`; explicit directory paths work with `--output`. Existing reports are not overwritten. No keys are printed or embedded in reports. Repeated live runs may incur charges. A provider run with incomplete coverage exits nonzero while retaining the report. The observed evaluation split always requires explicit opt-in and is marked `previously_observed_comparison`.

## Experiment history (reported live results before cleanup)

| Profile | Development P@5 (10 workers) | Previously observed evaluation P@5 (40 workers) |
|---|---:|---:|
| Frozen baseline | 74% | 68% |
| v1: single vector | 76% | 68% |
| v2: history text | 76% | not run |
| v3: bio and duration | 76% | not run |
| v4: multi-interest | 78% | 71.5% |
| v5: semantic normalization | 76% | not run |
| v6: full-profile multi-vector | 76% | not run |

The selected v4 improved development by 4 percentage points (37 to 39 relevant results out of 50) and the previously observed evaluation by 3.5 points (136 to 143 out of 200), with zero invalid top-five results and zero eligibility mismatches. Semantic coverage was 100% on development and 95% on evaluation (two workers fell back to baseline); v6 development coverage was 90%. These are user-reported live synthetic-fixture measurements. After cleanup the user reran AvalAI on development and confirmed 78% P@5, 100% coverage and zero eligibility violations (mean latency 1.971 s). Preserve original JSON reports as evidence. The experimental selection and reused evaluation do not establish independent improvement; a newly frozen, disjoint, labeled evaluation is required for independent AT-12 evidence. The fixture is synthetic and rubric-labeled, not real-user evidence. Django integration, runtime source selection and Swagger are implemented separately. Production privacy approval and an independent evaluation remain outstanding.

## Live input preparation (integration stage)

`ai.recommendations.live_inputs.load_live_inputs(user, as_of)` reads the active,
approved executor's profile, interests, skills, categories, recurring availability,
and published open tasks. It reads only approximate location coordinates via
PostGIS, not exact addresses or exact points. This is an internal input adapter used by the authorized recommendation API.

For real execution windows, availability is interpreted in the executor's stored
time zone, clipped to future time and the optional task deadline, and a single
contiguous feasible local-day window is selected (weekly recurring availability
is examined across up to 15 dates). All task stops must match the service city
and, unless city-wide service is selected, the configured radius. Distance
scoring uses the farthest stop. Missing or invalid coordinates/time zones fail
closed; city-wide service still requires a center for distance scoring.
Disjoint availability slots are not summed. Offset-changing or ambiguous slots
are conservatively skipped. These are live-input policies only; the frozen
synthetic fixture and selected offline ranker are unchanged.

No real text is sent to a provider by this module. Runtime permissions, history,
accepted-work conflicts, request limits and source selection are implemented in
the service and API. The user confirmed 75 focused tests, including seeded
Django/PostGIS integration, before the persistent-cache patch. Swagger on synthetic
AvalAI returned five results for W001 from 106 eligible candidates. Production
marketplace data are unavailable, and external live AI is off by default.

## Independent evaluation protocol (outstanding)

Do not reuse the 40 observed evaluation workers as an independent holdout.
Before any further tuning, prepare a separate labeled dataset with new worker
profiles and task scenarios (not just renamed IDs), freeze the selected ranker
commit, record dataset hashes and label provenance, and keep the labels separate
from ranking inputs. Have reviewers label relevance and eligibility without
seeing model rankings. Use the same P@5 denominator (five), all workers including
fallbacks, report semantic coverage, per-worker outcomes, latency, and all four
eligibility violation metrics. Run baseline and selected hybrid on exactly the
same new inputs; do not change the weights after seeing the results. The current
CLI deliberately verifies the original frozen fixture only; a new dataset
requires its own validated manifest/evaluation runner. Until then, the observed
68% to 71.5% comparison is exploratory evidence, not an independent AT-12 pass.
