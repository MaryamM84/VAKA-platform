# VAKA M8 synthetic dataset — v2

Task: T4-W2-06. This fixture supports an offline, repeatable initial rule-based baseline and later hybrid recommendation comparison. It is not a production database dump or a training dataset.

## Provenance and size

`categories.json` and `skills.json` are byte-for-byte copies of the supplied public VAKA API catalog snapshots (`/api/task-categories/`, `/api/skills/`). There are 11 roots, 50 subcategories and 82 skill IDs (36 distinct display names). All 50 subcategories and the root-only `سایر خرده‌کارها` are covered by candidate tasks. All 82 skill IDs appear in worker profiles. All other data are synthetic, including locations, wages, history, ratings, preferences and labels. The evaluation clock is fixed to 2026-12-14 07:00 +03:30. This is a fictional test date, not the current time.

| Item | Count |
|---|---:|
| Workers | 50 |
| Candidate tasks (including eligibility stress cases) | 330 |
| Historical outcomes | 855 (754 completed, 101 cancelled) |
| Worker-task pairs | 16,500 |
| Relevant | 455 |
| Eligible but not relevant | 4,651 |
| Ineligible | 11,394 |
| Workers with at least five relevant candidates | 43 |
| Cold-start workers | 10 |

Task scenarios are authored Persian examples, with repeated scenarios across cities, varied dates, durations, interaction preferences and wages. They are not 330 independently authored unique titles. Workers include 10 cold-start, 10 low-experience, 15 experienced, 10 high-experience, and 5 mixed-outcome profiles. Histories predate the evaluation clock; cancelled work has no fabricated rating or final wage. Wages are integer IRR and not market estimates. IDs such as W001, T0001 and H00001 are fixture identifiers, not production database IDs. Category and skill UUIDs are real snapshot IDs.

## Files

- `categories.json`, `skills.json`: unchanged catalog snapshots.
- `workers.json`: preferences, Persian interests, bio, skills, availability, service area, and history summaries.
- `tasks.json`: candidate task fields, including ownership, status, wage, duration, approximate coordinates and execution window.
- `work_history.json`: previous work outcomes by worker.
- `relevance_labels.json`: per-worker mutually exclusive relevant, eligible non-relevant and ineligible task IDs, including exclusion reasons.
- `label_review.csv`: all pair labels and rationale codes, plus blank reviewer columns. It is an audit/review aid; edits are not automatically imported into the JSON labels. A reviewed revision should be versioned separately.
- `metadata.json`: fixed clock, seed, catalog hashes, counts and worker-level split (10 development, 40 evaluation).
- `generate_dataset.py`, `validate_dataset.py`: deterministic generation and structural checks.

## Reproduction

Run from the `backend/ai` folder:

```cmd
python datasets\m8_v2\validate_dataset.py
```

To regenerate the synthetic fixtures from the two original catalog snapshots:

```cmd
python datasets\m8_v2\generate_dataset.py
python datasets\m8_v2\validate_dataset.py
```

Generation overwrites the synthetic JSONs and review CSV; retain any human-reviewed version separately. No third-party library, API key, network, Docker or Django is needed. The generator is deterministic with its fixed seed and input snapshots.

## Evaluation protocol and limitations

Eligibility is a provisional offline policy: open/non-deleted task, unexpired proposal deadline, not the worker's own task, known location in the service city and radius (unless city-wide coverage), and enough overlap with a same-day availability slot. Project weekday numbering is Saturday=0, Monday=2. This fixture models local tasks, not remote execution; it does not implement all production discovery/bidding rules. Coordinates are latitude then longitude. Missing task location excludes the candidate. A missing history is not a reason to exclude a worker. Skills are matching signals, not hard eligibility gates in this fixture.

Relevance labels are generated from authored persona/scenario acceptance rubrics (including cross-category interests, desired duration and interaction preference), independent of the planned weighted baseline and embeddings. They are **not independently human-annotated**; the rubric shares signals with likely ranking features, which may bias results. The review CSV supports team review before strong quality claims. No label, label reason or reviewer field may be passed to a ranker. Keep histories and candidate tasks separate. Do not tune on the 40 evaluation workers; the split shares the synthetic candidate pool and does not establish real-world generalization.

Use Precision@5 = relevant retrieved in the first five / 5 for each worker, macro-averaged across evaluation workers, even when fewer than five relevant candidates exist. Report per-worker and cohort results, eligible candidate count, oracle ceiling and invalid recommendations separately. Seven workers have fewer than five relevant candidates and therefore an oracle ceiling below 1.0; none have zero. Resolve ties deterministically. Compare non-AI and hybrid on the same frozen evaluation split and identical eligibility policy. A simple baseline is not yet implemented in this package; no baseline metric is claimed. Production integration and human/user validation remain future work.
