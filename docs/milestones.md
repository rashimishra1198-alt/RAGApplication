# ReleaseGuard milestones

## Repository audit: 2026-11-19

- Existing local RAG prototype inspected without replacing its architecture.
- Python 3.12.16, 35 pytest tests passing.
- Local Ollama embeddings and Llama generation verified.
- Root issue reproduced: unrelated avatar changes inherited HIGH payment risk.

## Relevance acceptance: 2026-11-19

- Original change text used instead of generic expanded retrieval instructions.
- Release-only cosine >= 0.66 acceptance before RRF; lexical results cannot bypass.
- Source/chunk reference validation and explicit insufficient-evidence explanation.
- Legacy API response contracts preserved.
- **58 pytest tests passed**, including 23 new regressions.
- Six relevant and eight unrelated live local-model checks passed.
- This milestone's [calibration record](retrieval-relevance.md) remains available.

## Versioned portfolio application

- Added `/api/v1` rather than breaking the legacy endpoints.
- Managed document lifecycle, SQL persistence/migration, numeric Python scoring,
  strict RAG, history, evaluation, and a real React dashboard.
- SQLite + embedded Qdrant verification is explicitly distinct from the supplied
  but locally unverified PostgreSQL/Compose deployment.
- Existing Playwright framework integration is a documented external blocker;
  no replacement framework was created.
- See [README](../README.md) and [validation record](validation.md) for setup,
  evidence, limitations, and remaining acceptance gates.
- Final verification: **98 passed, 1 PostgreSQL test skipped**, 82% application
  coverage, frontend build passed, and 4/4 local golden checks passed.
- All four local DeepEval metrics executed on the duplicate-refund case.
  Answer relevancy was 0.50 (below 0.70), so that evaluation is explicitly
  reported as failed rather than treated as a passed benchmark.
