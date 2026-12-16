# ReleaseGuard AI

Local-first release risk and test impact analysis with traceable evidence.
FastAPI + React/TypeScript + Ollama + Qdrant + SQLAlchemy.

**Status:** functional single-user portfolio application. The application has
been exercised with real local Ollama, persistent embedded Qdrant, and explicitly
configured SQLite. PostgreSQL schema/migrations and Compose are provided, but
the Docker/PostgreSQL stack has not been executed in the implementation
environment. This is **not** a production-security certification.

## What works

- Upload, validate, index, replace, list, and deactivate documents.
- PDF (extractable text), DOCX, TXT, Markdown, JSON, YAML/YML, CSV.
- Versioned source bytes, metadata, checksums, source downloads, and audit events.
- Dense/lexical hybrid retrieval with pre-fusion cosine acceptance at **0.66**.
- Strict versioned RAG answers with citations and one bounded output-repair attempt.
- Deterministic 0-100 risk scores, factor breakdowns, linked test/requirement
  coverage, deduplicated entities, evidence-backed and inferred recommendations.
- Persisted history, dashboard metrics, search/filtering, and evaluation results.
- A responsive React UI connected to actual backend endpoints.
- Legacy endpoints and their existing response shapes remain available.

Only synthetic payment/refund/authentication data is supplied. Profile/avatar
changes are negative fixtures, not documents silently inserted into the payment KB.

## Architecture

```mermaid
flowchart LR
  UI[React TypeScript UI] --> API[FastAPI /api/v1]
  API --> Docs[Document service]
  Docs --> Parse[Existing loaders and chunker]
  Parse --> Embed[Ollama mxbai-embed-large 1024D]
  Embed --> Q[Qdrant managed collection]
  Docs --> SQL[(PostgreSQL: registry, source versions, audit)]
  API --> Retrieval[Hybrid retrieval]
  SQL --> Active[Active document version IDs]
  Active --> Retrieval
  Q --> Retrieval
  Retrieval --> Gate[Cosine >= 0.66 before RRF]
  Gate --> Risk[Python risk rules]
  Gate --> LLM[Local Llama 3.2 + citation validation]
  Risk --> History[(Persisted analysis snapshots)]
  History --> UI
  LLM --> UI
  Eval[Golden evaluation / optional local DeepEval] --> API
  Eval --> SQL
```

### Decisions

1. **Preserve the prototype:** `/health`, `/release/analyze`, and `/rag/ask`
   retain their legacy contracts. Richer behavior lives under `/api/v1`.
   The UI uses the versioned API, not the legacy prototype risk heuristic.
2. **Local models:** `mxbai-embed-large` embeddings, `llama3.2:latest`
   generation. No paid model or hosted judge is required.
3. **Two stores, distinct responsibilities:** Qdrant stores vectors and
   searchable payloads. SQL stores source bytes, versions, audit, evaluations,
   and immutable analysis snapshots, not vectors.
4. **No distributed transaction assumption:** upload new-version vectors first;
   commit the active version in SQL only after indexing succeeds. Both dense and
   lexical retrieval filter against active SQL version IDs. Failed replacements
   leave the previous version active. Old vector cleanup is retryable; inactive
   vectors cannot affect managed retrieval. A retry clears partial vectors for
   the pending version before indexing. Reconciliation removes orphans.
5. **No invented precision:** RRF is a ranking score, not a probability.
   The 0.66 threshold remains the measured local starting point described in
   [relevance calibration](docs/retrieval-relevance.md). Corpus/model changes need
   more calibration. A semantic match is *potential* impact, not causal proof.
6. **Simple frontend:** React, TypeScript, Vite, ordinary CSS and native
   accessible controls; no paid design system or external font dependencies.

### Managed versus legacy collections

Legacy demos use `releaseguard_knowledge`; managed uploads use
`releaseguard_documents`. This prevents unmanaged/stale legacy chunks from
bypassing active-version checks. Index the synthetic documents through the new
UI or `/api/v1/documents/ingest` before using the dashboard. Existing legacy
vectors are not deleted or migrated automatically.

## Quick start: explicit lightweight local mode

Requirements: Python 3.12, Node 22.18+ (Node 24 tested), and installed local Ollama.
Do not overwrite an existing `.env`. See [.env.example](.env.example) for options.

```bash
# From the project root. Reuse an existing .venv when appropriate.
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
ollama pull mxbai-embed-large
ollama pull llama3.2:latest
# Start Ollama only if it is not already running.
ollama serve
```

In another terminal:

```bash
mkdir -p .local
export DATABASE_URL=sqlite:///./.local/releaseguard.db
export QDRANT_PATH=./.local/qdrant
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8010
```

In a third terminal:

```bash
cd frontend
npm ci
API_PROXY_TARGET=http://127.0.0.1:8010 npm run dev -- --port 5173 --strictPort
```

- UI: <http://localhost:5173>
- API: <http://localhost:8010/api/v1>
- Swagger: <http://localhost:8010/docs>
- Readiness: <http://localhost:8010/api/v1/ready>

Port 8010 avoids the pre-existing process on port 8000 in the implementation
environment. Do not stop unrelated processes to free a port.

Choose **Knowledge Base -> Index synthetic demo knowledge**, then analyze:

```text
Update refund API duplicate-request handling to prevent multiple refunds
for the same transaction.
```

Compare with:

```text
Change avatar image cropping in user profile UI
```

The latter should return `INSUFFICIENT_EVIDENCE`, a null score, no impact
entities, no citations, and an explicit recommendation to obtain evidence.

SQLite mode is explicit, never a silent fallback when PostgreSQL fails. Use a
single backend process with embedded Qdrant. Persistent local state lives in
`.local/`, which is ignored by Git. Stop these terminal processes with Ctrl+C.

## Docker Compose: PostgreSQL deployment

Install Docker Desktop or a compatible Docker/Compose runtime first. Set a new
local development-only `POSTGRES_PASSWORD` in your shell or untracked `.env`.
Do not commit it. For the URL interpolation used here, avoid URL-reserved
characters or percent-encode the database password in the connection URL.

```bash
docker compose up --build
```

Services:

| Service | Local address |
| --- | --- |
| Frontend/Nginx | http://localhost:8080 |
| Backend/Swagger | http://localhost:8000/docs |
| PostgreSQL | localhost:5432, database/user `releaseguard` |
| Qdrant | http://localhost:6333 |
| Ollama | Host installation, reached through `host.docker.internal:11434` |

Backend startup runs `alembic upgrade head`. PostgreSQL has a readiness check;
backend readiness validates schema access, managed Qdrant collection, and both
Ollama models. Qdrant readiness is observed through the backend check.
Named volumes persist SQL and vector data.

Ollama must be reachable from containers. macOS Docker may require configuring
its listen address; do so only on a trusted local network with appropriate
firewall controls. Keep published application/database ports bound to loopback.
Use `docker compose logs backend` and the readiness endpoint to diagnose issues.

**Not yet verified here:** Docker builds, Compose startup, network access from
containers to Ollama, and live PostgreSQL migrations/queries. Do not interpret
SQLite tests or PostgreSQL SQL compilation as proof of these integrations.

## Deterministic risk formula

```text
score = round(sum(weight[factor] * normalized_factor)), clamped to [0, 100]
LOW: score < 30
MEDIUM: 30 <= score < 65
HIGH: score >= 65
INSUFFICIENT_EVIDENCE: no accepted evidence; score = null
```

| Factor | Weight | Normalization |
| --- | ---: | --- |
| Business criticality | 25 | Maximum declared criticality in accepted metadata; missing = 0 |
| Change severity | 15 | User-declared low=.25, medium=.5, high=.75, critical=1 |
| Impacted requirements | 10 | Unique requirements / 5, capped at 1 |
| Impacted APIs | 10 | Unique API entities / 5, capped at 1 |
| Historical defects | 25 | Maximum declared severity; unknown defect severity=.5; none=0 |
| Coverage gap | 15 | Fraction of accepted requirements without retrieved linked tests; when no requirements, 0 if tests exist, otherwise 1 |

Criticality uses the same .25/.5/.75/1 levels. Weights and thresholds are
configured through `RISK_WEIGHTS` (JSON), `RISK_MEDIUM_THRESHOLD`, and
`RISK_HIGH_THRESHOLD`. Weights must sum to 100 and thresholds must be ordered.
The report persists the exact policy and factor contributions used.

Repeated chunks and repeated explicit entity IDs do not increase entity counts.
Unidentified records remain scoped to their source document. Test-case identity
is distinct from its linked requirement ID.

Evidence confidence is used as an **acceptance gate**, not a probability
multiplier. Missing metadata and incomplete retrieval can understate risk;
coverage gaps are review prompts, not proof that no tests exist. Factors are
transparent portfolio rules, not an empirically validated release-failure model.
The LLM never calculates the score or changes the impact list.

## API reference

All new routes below have prefix `/api/v1`. Swagger provides detailed schemas.

| Method/path | Purpose |
| --- | --- |
| GET `/ready` | Dependency/model/schema readiness; 503 if unavailable |
| GET `/dashboard` | Actual stored metrics and recent reports |
| GET `/documents?offset=0&limit=20` | Paginated registry |
| POST `/documents` | Multipart `file`, `document_type`; 201 |
| PUT `/documents/{id}` | Replace same-named file, new version |
| DELETE `/documents/{id}` | Deactivate and remove vectors; 204 |
| GET `/documents/{id}/versions/{version}` | Download original cited source version |
| POST `/documents/ingest` | Index/reindex supplied synthetic demo corpus |
| POST `/documents/reconcile` | Remove inactive/orphan vectors |
| POST `/rag/ask` | Relevance-gated, citation-validated local RAG |
| POST `/releases/analyze` | Score, persist, and return an analysis; 201 |
| GET `/releases` | History; `search`, `risk_level`, `offset`, `limit` |
| GET `/releases/{analysis_id}` | Stored report |
| GET `/releases/{analysis_id}/impact` | Stored impact, tests, requirements, factors |
| GET `/evaluations` | Paginated persisted local evaluation reports |

An analysis ID identifies a snapshot. Multiple analyses can share a release ID.
There is no public endpoint that lets callers inject a fabricated risk score.
The scoring result is part of the analysis workflow.

```bash
curl -X POST http://localhost:8010/api/v1/documents \
  -F document_type=requirements \
  -F file=@knowledge-base/requirements/payment-requirements.json

curl -X POST http://localhost:8010/api/v1/releases/analyze \
  -H 'Content-Type: application/json' \
  -d '{"release_id":"REL-001","change_description":"Change duplicate refund validation","change_severity":"high"}'

curl -X POST http://localhost:8010/api/v1/rag/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"What happens when the same refund is submitted twice?"}'
```

Abbreviated insufficient-evidence response:

```json
{
  "release_id": "REL-UI",
  "risk_score": null,
  "risk_level": "INSUFFICIENT_EVIDENCE",
  "score_breakdown": [],
  "evidence": [],
  "impacted_requirements": [],
  "impacted_test_cases": []
}
```

Strict RAG returns `{answer, sources, retrieved_evidence, status}`. Sources are
the cited subset; `retrieved_evidence` is the accepted retrieval context used for
evaluation. Source objects include original
text, document/version IDs, source file, chunk, entity ID, cosine score, and RRF.
Invalid/empty generation is rejected after one repair attempt, never replaced
with a fabricated successful answer. Valid citation labels do not prove semantic
faithfulness: local evaluation and human review remain necessary.

## Persistence schema

- `documents`: unique filename, domain category, active version/status, timestamp.
- `document_versions`: unique document/version, SHA-256, original bytes, chunk
  count, timestamp. Old source bytes are retained for historical citations.
- `analyses`: release ID, score/category, complete JSON report/policy/evidence
  snapshot, timestamp.
- `audit_events`: upload/replacement/deactivation/analysis event and details.
- `evaluation_runs`: locally measured report and timestamp.

Delete means **deactivate from retrieval**, not privacy erasure: historical
source versions and analysis snapshots remain downloadable. Do not upload
personal/confidential data. A separately designed retention/erasure policy is
required before use with real enterprise data.

## Tests, builds, and evaluation

```bash
# Baseline + new unit/component/API tests; no model/server requirement.
.venv/bin/python -m pytest -q

# Optional coverage
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest --cov=app --cov-report=term-missing --cov-report=xml

# Frontend type checking and production build
cd frontend && npm run build
```

The optional PostgreSQL test is skipped without `TEST_POSTGRES_URL`. The CI
PostgreSQL job provisions an isolated database, migrates it, and runs the JSON
round-trip test. CI files are supplied, not claimed to have run on GitHub.

### Golden evaluation

Run the real backend, index synthetic knowledge, and use the **same**
`DATABASE_URL` for evaluation persistence:

```bash
DATABASE_URL=sqlite:///./.local/releaseguard.db \
  .venv/bin/python -m evaluation.run --base-url http://localhost:8010/api/v1

# Optional judge dependency; ordinary tests do not import DeepEval.
.venv/bin/python -m pip install -r requirements-eval.txt
DATABASE_URL=sqlite:///./.local/releaseguard.db DEEPEVAL_TELEMETRY_OPT_OUT=YES \
  .venv/bin/python -m evaluation.run --base-url http://localhost:8010/api/v1 \
  --deepeval --case duplicate-refund

# Compare saved reports
DATABASE_URL=sqlite:///./.local/releaseguard.db \
  .venv/bin/python -m evaluation.run --base-url http://localhost:8010/api/v1 \
  --compare evaluation/results/<previous-run-id>.json
```

Reports are saved under `evaluation/results/` and in SQL. The UI displays them.
Deterministic checks measure abstention, citation validity, expected answer
terms, and expected-record precision. These are not substitutes for semantic
faithfulness.

Optional DeepEval measures answer relevancy, faithfulness, contextual relevancy,
and contextual precision through a **custom local Ollama adapter**. No default
hosted judge is used, and telemetry is disabled before importing DeepEval.
Empty-context cases use deterministic abstention checks instead of undefined
context metrics. Judge validation errors are recorded explicitly. Llama 3.2 is
a small judge; scores are noisy and must not be marketed as an accuracy guarantee.

See [validation results](docs/validation.md) for actual runs and limitations.

### Existing Playwright framework

See [integration handoff](automation-integration/README.md). The external
framework was not available, so no replacement framework/configuration was
created. Two API/UI spec files and an isolated synthetic backend are provided
for adaptation into its existing fixtures and CI. **No external Playwright
suite execution is claimed.** Browser-tool investigation is separate.

## Engineering controls and limitations

- Request body limit plus bounded file reads, extension validation, basename
  validation, PDF encryption/page checks, DOCX decompressed-size limit, and
  extracted-text limit. Scanned PDFs need OCR; arbitrary hostile documents still
  require stronger sandboxing/malware controls.
- Environment-based settings, no checked-in secrets, bounded local HTTP/model
  timeouts, explicit dependency failures, request IDs, latency logs, and ORM
  parameterized queries.
- Explicit CORS origins; Compose ports bind to loopback. React renders source
  text as text, not raw HTML. Nginx applies a restrictive UI CSP.
- Single-user/single-writer portfolio scope. **No auth, RBAC, document ACL, rate
  limiting, tenant isolation, or production-grade prompt-injection guarantee.**
  Do not expose it publicly or use confidential data.
- Prompt instructions and citation/ID validation are defense layers, not proof
  of claim support. Unsupported output fails visibly.
- Lexical retrieval scans the collection; active version lists and source bytes
  in SQL are suitable for a small portfolio corpus, not massive production scale.
- SQLite/embedded Qdrant must use one backend process. Reconciliation and document
  lifecycle operations are designed for the documented single-writer deployment.
- Configuration/schema/algorithm changes may require reindexing. Existing
  snapshots remain historical and are not silently rescored.

## Source map

```text
app/
  main.py, api.py, config.py, contracts.py, schemas.py, http_support.py
  persistence.py, runtime.py
  ingestion/               existing loaders, chunker, legacy indexing/demo
  services/
    embedding_service.py, qdrant_store.py, hybrid_retrieval.py
    release_impact_service.py   legacy compatible report
    documents.py, analysis.py, risk_scoring.py, rag_service.py
frontend/
  src/{App.tsx,api.ts,components.tsx,main.tsx,styles.css}
  package.json, package-lock.json, tsconfig.json, vite.config.ts
  Dockerfile, nginx.conf
migrations/
  env.py, versions/0001_initial.py
knowledge-base/
  api-specs/, defects/, requirements/, test-cases/
evaluation/
  golden.json, unrelated-profile.json, run.py, ollama_judge.py
tests/
  existing regression suites
  test_managed_application.py, test_evaluation.py, test_postgresql.py
  synthetic_server.py, fixtures/
automation-integration/      handoff specs; not a replacement framework
docs/                       calibration, milestones, validation
Dockerfile, compose.yaml, alembic.ini, .env.example
requirements.txt, requirements-dev.txt, requirements-eval.txt
.github/workflows/ci.yml
```

Empty legacy placeholder folders remain untouched.

## Screenshots and demonstration

Start the local application and index demo data. Capture:

1. Dashboard with real totals after refund and unrelated analyses.
2. Refund report showing score/factors, linked tests, and expanded evidence.
3. Avatar report showing no score and explicit insufficient evidence.
4. RAG answer with source/version downloads.
5. Document registry and evaluation/history views.

Use browser screenshots or the existing Playwright framework's screenshot
utility after integration. Do not populate fake metrics just for screenshots.

## Interview preparation

**Why separate generation and scoring?**  
Python rules are reproducible and auditable. The model explains retrieved
context; it cannot choose risk weights, scores, or test impact entities.

**Why does top-K retrieval need a relevance gate?**  
The nearest documents may all be unrelated. Apply the calibrated cosine gate
before RRF so lexical matches cannot resurrect rejected evidence.

**How are stale chunks prevented during replacement?**  
Vectors carry document-version IDs. SQL switches the active version only after
indexing succeeds, and both retrieval branches filter active IDs. Old vector
cleanup can fail without exposing inactive versions.

**Does a valid citation guarantee faithfulness?**  
No. It guarantees a reference exists. Claim support needs semantic evaluation
and human review; the local judge itself has limitations.

**Why keep the existing Playwright framework?**  
It preserves established fixtures, page objects, reporting and CI. Backend
pytest covers isolated logic; TypeScript API/UI workflows complement it rather
than replace it.
