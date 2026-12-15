# AI Client Adapter Pattern — S5-04 / AT-01

## Purpose and scope

VAKA uses the Adapter pattern to isolate external AI calls from the Django task domain. S5-04 delivers a replaceable AvalAI client, a deterministic mock for automated tests, advisory title/description/duration validation and graceful degradation. It builds on T4-W2-06 (AvalAI spike). Price suggestion and the M8 hybrid recommender are separate capabilities, not part of this delivery.

## Design patterns in VAKA

| Pattern | Responsibility | Relationship to AT-01 |
| --- | --- | --- |
| State | Enforce task lifecycle transitions, such as DRAFT to OPEN. | AI does not decide whether a transition is legal. |
| Strategy | Encapsulate interchangeable domain algorithms or policies. | Algorithm selection is independent of external AI protocol integration. |
| Adapter | Translate a stable application interface to an external provider's protocol. | The consistency service does not depend on OpenAI SDK types or AvalAI response formats. |

The Adapter complements the State and Strategy patterns; this change does not replace or reimplement them. The three patterns address different responsibilities.

## Architecture

```mermaid
flowchart TD
    P[Preview API] --> S[TaskConsistencyService]
    C[Create API] --> D[Create draft using domain rules]
    D --> S
    U[Publish API] --> O[Publish using domain rules]
    O --> S
    S --> F[get_ai_adapter factory]
    F --> A[AIAdapter interface]
    A --> V[AvalAIAdapter]
    A --> M[MockAIAdapter]
    V --> E[AvalAI Responses API]
    S --> R[Advisory outcome]
```

| Component | Source | Responsibility |
| --- | --- | --- |
| Target interface | `backend/ai/adapters/base.py` | `AIAdapter.analyze_task(TaskAnalysisInput) -> TaskAnalysisResult`; provider-neutral input, result and `AIAdapterError`. |
| Real adapter | `backend/ai/adapters/avalai.py` | Translate the input to an OpenAI-compatible Responses API request, validate structured output and normalize provider failures. |
| Test adapter | `backend/ai/adapters/mock.py` | Deterministic success, configurable analysis result and simulated failure without network access. |
| Factory | `backend/ai/adapters/factory.py` | Select and configure the adapter; reject disabled, invalid or unsafe configuration through the adapter error contract. |
| Application service | `backend/ai/services/task_consistency.py` | Validate the service input, call the adapter and return an advisory consistency outcome; an injected adapter permits isolated tests. |
| HTTP integration | `backend/tasks/ai_preview.py`, `backend/tasks/ai_serializers.py`, `backend/tasks/views.py`, `backend/tasks/urls.py` | Expose preview and additive create/publish response fields, enforce normal permissions and describe schemas. |

The domain input contains `title`, `description` and `estimated_duration_minutes`. The provider result contains `title_description_consistent`, `duration_is_reasonable`, `suggested_duration_minutes` and `reason`. The two judgments may be null when uncertain; a suggested duration, when provided, is an integer from 1 to 300 minutes. A result requires review if either judgment is not explicitly true. The application adds status, availability, advisory flag and a user-facing message. No price estimate is included.

## External provider and failure isolation

The default real model is `gpt-5.4-mini` through `https://api.avalai.ir/v1`. The adapter uses strict structured JSON output, checks result shape and values, sets `store=False`, and configures an 8-second SDK timeout by default and zero SDK retries. The timeout is an SDK/HTTP timeout, not a guaranteed end-to-end wall-clock deadline. Task fields are untrusted content, not instructions to the model. No user credentials are included in the task analysis input. The reason is advisory, not an authoritative measurement.

Expected provider failures (e.g. SDK authentication, connection, timeout or rate-limit errors; invalid output) are translated into `AIAdapterError`. The service catches this error, logs a generic warning and returns `status=unavailable`, `ai_available=false`, with null analysis fields. Provider details and credentials are not exposed through the public outcome. Unexpected programming errors are not represented as tested provider failures.

Hard input, authorization, database and lifecycle rules continue to apply independently. In particular, a duration above 300 minutes is not accepted even if AI is disabled. An AI warning does not reject a valid task or change its fields automatically.

Create and publish perform the domain write before the synchronous advisory analysis. A normal AI failure does not roll back the successful write; the HTTP response may still wait for the provider. Preview has no task mutation and is the intended pre-write review interface. There is no persisted analysis or result cache in this delivery. Multiple calls with the same input can result in multiple paid requests and different estimates.

## Configuration and deployment

Use server-side environment configuration only. The Django settings load `backend/.env` for local development; existing process environment variables take precedence. Set production secrets in the deployment environment rather than committing them or exposing them to the frontend.

```dotenv
VAKA_AI_PROVIDER=disabled
AVALAI_API_KEY=
AVALAI_BASE_URL=https://api.avalai.ir/v1
AVALAI_MODEL=gpt-5.4-mini
AVALAI_TIMEOUT_SECONDS=8
```

| Provider | Behavior |
| --- | --- |
| `disabled` (default) | No external request; advisory unavailable outcome. Safe for normal automated tests. |
| `avalai` | Real provider, requires a valid key, base URL and model. Set explicitly in the intended runtime environment. |
| `mock` | Deterministic mock; factory selection requires `DEBUG=True`. Tests may inject a mock directly without enabling it in production. |

`AVALAI_EMBEDDING_MODEL` is separate configuration for embedding work; AT-01 does not call the embedding API. The factory validates the timeout as a finite positive number no greater than 30 seconds. Do not change dotenv precedence globally to repair a local key mismatch. Check only boolean presence/equality when diagnosing configuration; never print keys or include them in logs, test evidence or commits.

Production enablement requires the backend OpenAI SDK dependency in the runtime image, environment configuration, and an authenticated preview smoke test in the target deployment. These checks must not be inferred from the local smoke test. The deployment pipeline is not changed by this documentation.

## Test evidence and acceptance mapping

See [API contract and frontend handoff](../api/task-consistency.md) for request/response examples and integration rules.

Run from `backend/` with the existing local Django/PostgreSQL test configuration and the Python environment activated. For PowerShell:

```powershell
$env:VAKA_AI_PROVIDER = "disabled"
python -m pytest tests/test_ai_adapters.py tests/test_ai_adapter_factory.py tests/test_ai_avalai_adapter.py tests/test_ai_task_consistency.py tests/test_ai_task_integration.py tests/test_ai_task_preview.py --ds=config.settings --reuse-db -v
python manage.py test tests --keepdb -v 1
python manage.py makemigrations --check --dry-run
python -m pip check
```

The pytest invocation requires pytest and pytest-django in the development environment. It deliberately selects the six test modules rather than collecting live AI experiments. Automated AI tests use deterministic doubles, not paid calls. The suite covers the adapter contract, factory selection/configuration, real-adapter request/response handling using SDK doubles, service outcomes, create/publish integration and preview validation/permissions/throttling.

Local evidence reported during implementation:

- All 82 targeted AI tests passed under pytest; earlier Django runner executions passed the 80-test suite and the factory suite after adding two mock-guard tests.
- The full backend regression passed 717 tests before the two additional mock-guard tests; rerun the full suite on the final branch before merging. Do not treat the expected new count as a recorded result.
- Dependency and migration checks previously passed; no model/schema change was introduced by this feature.
- Live preview through Django and AvalAI returned HTTP 200, `needs_review`, title/description consistent, duration unreasonable, and a suggested 180 minutes for counting 200 products and recording them in Excel with an input of five minutes. This is a single observed model result, not a fixed expectation or an accuracy benchmark.
- A real invalid-key error (HTTP 401 at the provider) was converted to HTTP 200 `unavailable` by the preview service. Correcting local environment precedence restored real inference. Automated integration tests separately exercise successful task operations when AI fails.
- Swagger endpoint visibility was checked locally by the developer. Frontend rendering and deployed-runtime verification are separate pending handoff checks.

| S5-04 acceptance criterion | Evidence / status |
| --- | --- |
| Clean replaceable AI interface, AvalAI and deterministic mock | Adapter modules and targeted automated tests. |
| Check title, description and duration on create/publish and flag mismatches | Service + create/publish response `ai_consistency`; preview permits review before either write. Frontend rendering is a separate team handoff. |
| Timeout/outage must not block valid task creation | Adapter error normalization, service fallback, mocked integration tests and observed live preview fallback. Synchronous latency remains possible. |
| Document Adapter alongside State and Strategy | This architecture document. |

The final PR link, reviewer approval, final regression result and target deployment evidence must be recorded when available. A local pass is not a CI or merged-PR claim.

## Known limitations and follow-up

- No automatic frontend implementation in this backend task; the frontend team owns showing advisory outcomes before confirmation.
- Preview is limited to 20 requests/hour per authenticated employer using the configured Django cache. This does not impose the same rate limit on create/publish or guarantee a distributed quota. Shared production caching and cost controls are follow-up concerns.
- No semantic accuracy claim or SLA is established by the smoke test. AI may be uncertain or incorrect; users retain control.
- No persisted analysis, deduplication, price estimation, or M8 ranking is implemented here.
