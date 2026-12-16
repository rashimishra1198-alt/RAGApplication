# Validation record

This records observed results, not a claim of complete production readiness.

## Verified baseline and intermediate milestones

- Original suite: 58 passed before the versioned application work.
- Final complete suite: **98 passed, 1 skipped**; **82% measured application
  coverage**, including legacy demos. The skip is the unavailable PostgreSQL
  integration test, not a suppressed failure.
- Managed backend focused run: 37 passed.
- Initial full versioned backend suite: 90 passed.
- Entity identity/generation repair run: 92 passed.
- Additional partial-write recovery and restore tests: 34 managed tests passed;
  PostgreSQL test skipped because no isolated PostgreSQL service was configured.
- React TypeScript check and Vite production build succeeded.
- `pip check`: no broken installed requirements.
- Alembic initial migration applied successfully to an isolated SQLite database.
- All five table definitions compile for the PostgreSQL dialect. **Compilation
  does not verify a running PostgreSQL server.**

## Real local application

Validation used:

- Backend bound to 127.0.0.1:8010 because port 8000 was already occupied.
- React/Vite on 127.0.0.1:5173, proxying to that backend.
- Explicit SQLite database under `.local/`.
- Persistent embedded Qdrant under `.local/`.
- Real local `mxbai-embed-large` embeddings and `llama3.2:latest`.

Observed:

- Readiness reported SQLite, Qdrant, and Ollama ready.
- Five synthetic files indexed as eleven records/chunks.
- Refund change: HIGH, score 75, nine evidence chunks in the initial live report.
- Avatar-image change: INSUFFICIENT_EVIDENCE, null score, zero evidence.
- Saved reports were retrieved by ID and counted by the dashboard.
- Browser investigation displayed persisted metrics, risk factors, evidence,
  and an insufficient-evidence report submitted through the UI.
- Browser RAG returned the duplicate-refund HTTP 409 answer with valid source
  labels and versioned references.
- Browser document upload/deactivation was exercised with a named synthetic
  fixture; it is distinct from running an automated Playwright suite.

## Golden evaluation

Initial run `e52b9aa4-3b4e-4e1c-b295-fccaaa468b78`:

- 4 cases, 2 errors: local model omitted citations on the two positive answers.
- Strict generation rejected these outputs instead of inventing citations.

After structured-output instructions and one bounded validation repair:

- Run `517d8f83-e516-4141-bd90-73ba9383a99c`.
- **4 cases, 0 failed/error cases.**
- Both positive payment questions returned cited expected responses.
- Both unrelated/missing-evidence cases abstained without sources.
- Comparison and individual outputs are saved locally in `evaluation/results/`
  and in SQL. These are small smoke cases, not broad RAG accuracy benchmarks.

Final post-restart golden run `8d3db4d5-b350-404f-8aa6-02a46ae15489` also passed
**4/4 cases**. Persisted history survived restart. The corrected final refund
report scored **75/HIGH** and identified real `TC-*` test IDs; the avatar
report again returned a null score and no evidence.

### Local DeepEval observations

- First attempt (`3998c046-0515-4323-96e8-5415da1559e7`) timed out.
- Bounded attempt (`79f571f7-6232-4f10-b7a5-e0313e1089d9`) measured answer
  relevancy **0.50**, faithfulness **0.667**, and contextual precision **1.00**;
  contextual relevancy returned truncated invalid JSON.
- Judge explanations were not consistently aligned with their scores. These
  are measured limitations of this small local judge, not reasons to weaken
  acceptance criteria or fabricate passing metric results.

The final bounded run `49d510a1-0349-4908-8e45-20012d602ea6` completed **all four
metrics without execution errors**:

| Metric | Score |
| --- | ---: |
| Answer relevancy | 0.50 |
| Faithfulness | 1.00 |
| Contextual relevancy | 0.7143 |
| Contextual precision | 1.00 |

The evaluation command correctly exited with failure because answer relevancy
was below the configured 0.70 acceptance threshold. The deterministic checks
for this case passed; precision over the complete accepted retrieval context was
0.80. Judge scores are reported as measured, not replaced with passing values.

## Outstanding acceptance gates

1. Install/enable Docker and run the Compose PostgreSQL/Qdrant deployment.
   No Docker CLI, `postgres`, or `psql` was available here.
2. Run the supplied PostgreSQL migration and integration test against an isolated
   real PostgreSQL service; the CI job is configured but not executed on GitHub.
3. Provide the separate TypeScript Playwright repository and adapt the handoff
   specs into its real fixtures/page objects/reporting. No suite results exist
   for that unavailable framework.
4. Review local DeepEval scores and judge limitations separately from deterministic
   golden checks. Installing/importing the adapter is not sufficient proof of
   metric quality.
5. Authentication, authorization, document ACL, retention/erasure, multi-tenant
   deployment, load testing, and adversarial document handling are not complete.
   Keep the application local and use synthetic data only.

## Files delivered

Modified existing files:

- `app/config.py`, `app/main.py`, `app/ingestion/loader.py`
- `app/services/qdrant_store.py`, `app/services/hybrid_retrieval.py`,
  `app/services/rag_service.py`
- `requirements.txt`, `.gitignore`

New backend files:

- `app/api.py`, `app/contracts.py`, `app/http_support.py`, `app/persistence.py`,
  `app/runtime.py`
- `app/services/documents.py`, `app/services/analysis.py`,
  `app/services/risk_scoring.py`
- `alembic.ini`, `migrations/env.py`, `migrations/versions/0001_initial.py`

New frontend files:

- `frontend/package.json`, `frontend/package-lock.json`, `frontend/tsconfig.json`,
  `frontend/vite.config.ts`, `frontend/index.html`
- `frontend/src/App.tsx`, `frontend/src/api.ts`, `frontend/src/components.tsx`,
  `frontend/src/main.tsx`, `frontend/src/styles.css`
- `frontend/Dockerfile`, `frontend/nginx.conf`, `frontend/.dockerignore`

New validation, fixture, and delivery files:

- `tests/test_managed_application.py`, `tests/test_evaluation.py`,
  `tests/test_postgresql.py`, `tests/synthetic_server.py`,
  `tests/fixtures/browser-refund.txt`
- `evaluation/golden.json`, `evaluation/unrelated-profile.json`,
  `evaluation/run.py`, `evaluation/ollama_judge.py`
- `knowledge-base/requirements/payment-requirements.json`,
  `knowledge-base/test-cases/payment-auth-tests.json`
- `automation-integration/releaseguard.api.spec.ts`,
  `automation-integration/releaseguard.ui.spec.ts`,
  `automation-integration/README.md`
- `Dockerfile`, `.dockerignore`, `compose.yaml`, `.env.example`,
  `requirements-dev.txt`, `requirements-eval.txt`, `.github/workflows/ci.yml`
- `README.md`, `docs/milestones.md`, `docs/validation.md`

Existing tests were retained. The session's original implementation audit is a
historical snapshot, not overwritten to conceal its earlier findings.
