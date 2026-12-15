# M8 task recommendations API

`GET /api/discovery/recommendations/` requires authentication, the EXECUTOR role,
and an approved, active executor profile. It returns at most five advisory
recommendations (task ID, title, score in [0,1], component scores, distance and
Persian match reasons). Scores are not probabilities. No task, bid, or payment
is created or modified. The response is private/no-store; a per-user 20/hour
DRF throttle limits requests (subject to the application's cache deployment).

## Server configuration

`VAKA_RECOMMENDER_DATA_SOURCE=disabled` (default) returns an empty disabled
response; an unrecognized mode also disables the service.

`VAKA_RECOMMENDER_DATA_SOURCE=synthetic` explicitly selects the frozen M8 JSON
with either DEBUG=True or DEBUG=False and requires a query parameter
`demo_worker_id=W001`. This explicit fixture ID
is not the authenticated user's ID and the output is marked `is_demo=true`.
Use the fixture clock and never attempt to bid on synthetic task IDs. No live
task/history queries are made. Authentication and permission checks still use
the real account database. No client can select a data source or another real
worker ID. The source setting is server-side only and defaults to disabled;
production deployments serving real users must use historical or disabled,
not synthetic.

`VAKA_RECOMMENDER_DATA_SOURCE=historical` reads the authenticated executor's
actual profile, recurring availability, published open tasks and accepted bid
history from the DB. Prior bids are excluded (the bidding API rejects duplicate
bids); full execution windows of non-terminal accepted work are conservatively
reserved. Terminal timestamps come from task status history; only accepted
COMPLETED/CANCELLED records are counted. Cancellation is an outcome proxy, not
a finding of worker fault. No ratings model exists on the integration base,
so rating is null (neutral quality component). No financial history is read.
The historical mode does not read synthetic fixtures.

`VAKA_AI_PROVIDER=disabled|mock|avalai` controls the embedding capability.
Mock is debug-only and not a quality measurement. Historical AvalAI calls are
**off by default** even when AvalAI is selected: do not enable
`VAKA_RECOMMENDER_ALLOW_LIVE_AI=true` before an explicit deployment privacy review
of free text. Coordinates, identities, schedules, ratings and money are not sent
as structured fields, but user-written descriptions and interests may contain
private details. The opt-in sends those texts to AvalAI. Historical requests
with >192 eligible candidates use full baseline (no silent truncation); other
provider failures also fall back to baseline if required vectors cannot be
resolved. Warm cache hits may produce a hybrid ranking without a new provider
request; `ai_available` indicates that semantic ranking was used, not a live
provider health check.

## Persistent synthetic embedding cache

Optional `VAKA_RECOMMENDER_PERSIST_CACHE=true` uses a dedicated PostgreSQL
Django database-cache alias `m8_embeddings`, separate from the default cache
and request throttles. Run `python manage.py createcachetable m8_embedding_cache`
once with this option enabled (ordinary development DB, not production without
approval). TTL is 24 hours; Django's culling target is 4,096 entries, not a
strict concurrency-safe storage quota. Keys include hashes of input text,
provider endpoint, model, dimensions and format revision. Values contain
validated vectors, not raw text. A cache miss or unavailable cache falls back
to provider calls; a provider failure on any required uncached vector falls
back to the full baseline. Disabling the provider bypasses cached semantics.
Concurrent misses can still result in duplicate requests. Only synthetic
AvalAI vectors are persisted; historical requests retain request-local caching,
even with live AI opt-in, pending an explicit retention/privacy policy.
Keep cache table access restricted to the application; Django's DB cache
serializes values and should be treated as trusted storage. To purge the
synthetic cache run `python manage.py shell -c "from django.core.cache import caches; caches['m8_embeddings'].clear()"`
with the cache option enabled. This clears only the dedicated cache alias.

Example local demo `.env`:

```env
DEBUG=False
VAKA_AI_PROVIDER=avalai
VAKA_RECOMMENDER_DATA_SOURCE=synthetic
VAKA_RECOMMENDER_ALLOW_LIVE_AI=false
VAKA_RECOMMENDER_PERSIST_CACHE=true
```

Try `GET /api/discovery/recommendations/?demo_worker_id=W001` with an approved
executor JWT. For historical mode remove the query parameter. The response
includes `data_source`, `is_demo`, `ranker_version`, `ranking_method` (`hybrid`
or `baseline`), `ai_available`, `as_of`, `eligible_count` and `recommendations`.
A valid request with no eligible tasks returns an empty list. Real task
eligibility must still be checked by the bidding endpoint at submission time.


## Verification checklist (local, synthetic data)

1. Enable the cache and provision its table using the command above. Restart
   the server. Request W001 twice using the same authorized executor. Both
   responses should have the same ordered IDs and scores. Warm requests should
   need no embedding calls while cached entries remain valid (timing is not proof).
2. Set `VAKA_AI_PROVIDER=disabled` and restart. W001 should return five baseline
   recommendations, `ranking_method=baseline`, `ai_available=false`, and no
   semantic component. Restore AvalAI afterwards. Automated tests simulate an
   actual embedding outage independently of the disabled-provider check.
3. Run the focused tests and the whole backend suite (`python -m pytest --reuse-db -q`)
   and validate the schema (`python manage.py spectacular --file ai/experiments/results/m8-schema.yaml --validate`).
   Inspect any warnings; do not commit the generated schema unless the project
   requires it. No real user data is needed for these checks.
4. Historical mode is covered by seeded integration tests only until actual
   marketplace data are available. Do not claim real-world accuracy or live
   production readiness. External live AI and persistent personal embeddings
   remain subject to privacy approval.
