from evaluation.run import deterministic_metrics


def test_evaluation_flags_hallucinated_citation_and_irrelevant_context():
    case = {"expected_records": ["REQ-1"], "expected_terms": ["409"], "expect_evidence": True}
    result = {"answer": "Returns 409 [S99].", "sources": [{"citation": "S1", "record_id": "UNRELATED"}]}
    metrics = deterministic_metrics(case, result)
    assert not metrics["citations_valid"]
    assert metrics["retrieval_precision_at_k"] == 0


def test_evaluation_checks_missing_evidence_without_inventing_precision():
    case = {"expected_records": [], "expected_terms": [], "expect_evidence": False}
    metrics = deterministic_metrics(case, {"answer": "Insufficient evidence.", "sources": []})
    assert metrics["evidence_outcome_correct"] and metrics["citations_valid"]
    assert metrics["retrieval_precision_at_k"] is None


def test_retrieval_precision_uses_all_accepted_context_not_only_cited_subset():
    case = {"expected_records": ["REQ-1"], "expected_terms": ["409"], "expect_evidence": True}
    source = {"citation": "S1", "record_id": "REQ-1"}
    result = {
        "answer": "Returns 409 [S1].", "sources": [source],
        "retrieved_evidence": [source, {"citation": "S2", "record_id": "UNRELATED"}],
    }
    assert deterministic_metrics(case, result)["retrieval_precision_at_k"] == 0.5
