# Release evidence acceptance

Release analysis must not treat the nearest available documents as proof that a
change affects them. Previously, every hybrid result influenced the report, and
any retrieved defect forced HIGH risk, even for an unrelated change.

## Acceptance policy

1. Search using the original change description, without generic API/test/defect
   instructions that can bias retrieval toward the knowledge base.
2. For release analysis only, require a dense **cosine similarity >= 0.66**.
   Apply this before reciprocal-rank fusion (RRF) and the final result limit.
3. Lexical retrieval can rerank accepted dense candidates. Low-scoring and
   lexical-only candidates cannot re-enter through fusion.
4. Require nonempty evidence text, a nonempty named source (not the legacy
   `Unknown source` placeholder), and a nonnegative integer chunk index.
   Boolean chunk indexes are invalid.
5. Only accepted, referenceable evidence contributes to category counts, risk
   signals, or the existing risk heuristic.

`source`, optional `record_id`, and `chunk_index` are the existing release
response's citation locator. This check establishes referenceability, not the
truth of a document or claim-level entailment. Release analysis does not invoke
the LLM or create generated `[S1]` citations.

When nothing qualifies, the existing response returns:

- `risk_level: "INSUFFICIENT_EVIDENCE"`
- `evidence_count: 0`
- `evidence: []`
- All `impacted_areas` counts zero
- An explanatory entry in `risk_signals`, stating that risk was not assessed

No request fields, response fields, or nested evidence fields have changed.
`retrieval_score` remains an RRF ranking score, **not** cosine similarity or
confidence. No numeric risk scoring is introduced.

## Why 0.66?

Measured on 2026-11-19 using local `mxbai-embed-large`, 1024-dimensional vectors,
the current six synthetic payment chunks, and in-memory Qdrant cosine search.
Each value below is the highest raw dense score against those six chunks.

| Change description | Expected relation to payment KB | Best cosine score |
| --- | --- | ---: |
| Change duplicate refund validation | Related | 0.7879 |
| Update refund API duplicate-request handling to prevent multiple refunds for the same transaction. | Related | 0.8064 |
| Change refund timeout behavior | Related domain | 0.7041 |
| Reject reimbursement amounts larger than the original transaction | Related paraphrase | 0.7543 |
| Fix pending repayment status after processing | Related paraphrase | 0.6835 |
| Update payment-not-found response for the refund endpoint | Related | 0.7666 |
| Change avatar image cropping in user profile UI | Unrelated | 0.3751 |
| Update profile image upload validation and error handling | Unrelated | 0.5540 |
| Fix duplicate avatar upload requests returning an error | Unrelated | 0.6422 |
| Change login session timeout behavior | Unrelated | 0.4601 |
| Update inventory stock reservation validation | Unrelated | 0.5650 |
| Change shipping address validation in checkout | Unrelated | 0.5258 |
| Fix report export failures and duplicate rows | Unrelated | 0.6133 |
| Update notification delivery retry policy | Unrelated | 0.5890 |

The highest observed unrelated score was 0.6422; the weakest positive query's
best score was 0.6835. Their midpoint is approximately 0.6629. Choosing 0.66
within this observed separation retains at least one candidate for each positive
query and excludes every candidate for these negatives.

The earlier expanded avatar query scored as high as 0.5118 instead of 0.3751,
supporting removal of the generic search instructions.

This is a **small local calibration**, not a universally valid threshold,
probability, or evaluated accuracy claim. Some related chunks are intentionally
excluded: for duplicate-refund validation, the API chunk scored 0.6454 while the
duplicate-refund test and defect scored 0.7879 and 0.7524. Semantic similarity
alone also cannot prove a causal impact or support every detail of a change.

Recalibrate on representative positive, unrelated, and near-domain hard-negative
examples when the corpus, model, or chunking changes. Measure raw `store.search`
scores using the same original query text; do not tune against RRF scores.
The release-specific policy is named
`ReleaseImpactService.MIN_SIMILARITY_SCORE`. The shared `hybrid_search` accepts
an optional keyword-only `min_similarity_score`; its default is `None`.

## Compatibility and failure behavior

- Ordinary RAG question answering and the indexing demo remain ungated, preserving
  their existing behavior. This change does not claim to fix generation grounding.
- Existing ingestion, model selection, Qdrant storage, and collection settings are
  unchanged. No reindexing or Docker process is required for unit tests.
- Source filtering and the existing top-K candidate budget remain in effect.
- Unsupported thresholds raise `ValueError`; non-finite dense scores raise
  `RuntimeError`. Retrieval/embedding failures propagate, rather than being
  reported as insufficient evidence.
- Unreferenceable evidence is excluded with a warning.
- HIGH remains the existing prototype heuristic for an accepted historical
  defect; it is not a new assertion that every related defect is causally impacted.

## Deterministic regression tests

From the project root:

```bash
# New tests, including threshold boundaries, citations, and API compatibility
.venv/bin/python -B -m pytest -q -p no:cacheprovider \
  tests/test_hybrid_retrieval.py tests/test_release_impact.py \
  tests/test_rag_service.py -k relevance

# Relevant existing and new tests
.venv/bin/python -B -m pytest -q -p no:cacheprovider \
  tests/test_hybrid_retrieval.py tests/test_release_impact.py \
  tests/test_rag_service.py tests/test_filtered_retrieval.py \
  tests/test_qdrant_store.py

# Full suite
.venv/bin/python -B -m pytest -q -p no:cacheprovider
```

Tests use synthetic payloads, mocked services, and the existing in-memory Qdrant
tests. They require neither Docker nor a running Ollama server.
