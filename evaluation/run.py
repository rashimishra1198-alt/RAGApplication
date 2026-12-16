"""Run local retrieval/citation checks, optionally adding DeepEval judge metrics."""
import argparse
import json
import os
import re
from pathlib import Path
from uuid import uuid4

import httpx

from app.config import settings
from app.persistence import Database, EvaluationRun, utcnow


def deterministic_metrics(case: dict, result: dict) -> dict:
    sources = result["sources"]
    retrieved = result.get("retrieved_evidence", sources)
    citations = {s["citation"] for s in sources}
    used = set(re.findall(r"\[(S\d+)\]", result["answer"]))
    expected = set(case["expected_records"])
    relevant = [s.get("record_id") in expected for s in retrieved]
    precision = sum(relevant) / len(relevant) if relevant else None
    return {
        "evidence_outcome_correct": bool(sources) == case["expect_evidence"],
        "citations_valid": bool(used) and used <= citations if sources else not used,
        "retrieval_precision_at_k": precision,
        "expected_terms_present": all(t.lower() in result["answer"].lower() for t in case["expected_terms"]),
    }


def judge_metrics(case: dict, result: dict) -> dict:
    # Disable optional telemetry/cloud reporting before importing DeepEval.
    os.environ["DEEPEVAL_TELEMETRY_OPT_OUT"] = "YES"
    os.environ["CONFIDENT_METRIC_LOGGING_VERBOSE"] = "0"
    from deepeval.metrics import (
        AnswerRelevancyMetric, FaithfulnessMetric, ContextualRelevancyMetric,
        ContextualPrecisionMetric,
    )
    from deepeval.test_case import LLMTestCase
    from evaluation.ollama_judge import OllamaJudge
    judge = OllamaJudge(model=settings.ollama_model, host=settings.ollama_host)
    test = LLMTestCase(
        input=case["question"], actual_output=result["answer"],
        expected_output=case["expected_answer"],
        retrieval_context=[s["text"] for s in result.get("retrieved_evidence", result["sources"])],
    )
    results = {}
    for metric_type in (AnswerRelevancyMetric, FaithfulnessMetric, ContextualRelevancyMetric, ContextualPrecisionMetric):
        metric = metric_type(model=judge, threshold=0.7, async_mode=False)
        try:
            metric.measure(test)
            results[metric_type.__name__] = {"score": metric.score, "reason": metric.reason}
        except Exception as exc:
            results[metric_type.__name__] = {"error": f"{type(exc).__name__}: {exc}"}
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000/api/v1")
    parser.add_argument("--dataset", type=Path, default=Path(__file__).with_name("golden.json"))
    parser.add_argument("--output-dir", type=Path, default=Path("evaluation/results"))
    parser.add_argument("--deepeval", action="store_true")
    parser.add_argument("--case", help="Run one named golden case")
    parser.add_argument("--compare", type=Path, help="Previous saved report")
    args = parser.parse_args()
    cases = json.loads(args.dataset.read_text())
    if args.case:
        cases = [c for c in cases if c["id"] == args.case]
        if not cases:
            parser.error("Unknown golden case.")
    report = {"id": str(uuid4()), "created_at": utcnow().isoformat(),
              "model": settings.ollama_model, "embedding_model": settings.embedding_model,
              "threshold": 0.66, "cases": [], "judge_enabled": args.deepeval}
    with httpx.Client(timeout=180, trust_env=False) as client:
        for case in cases:
            entry = {"id": case["id"]}
            try:
                response = client.post(args.base_url + "/rag/ask", json={"question": case["question"]})
                response.raise_for_status()
                result = response.json()
                entry.update({"output": result, "metrics": deterministic_metrics(case, result)})
                if args.deepeval and result["sources"]:
                    entry["deepeval"] = judge_metrics(case, result)
                elif args.deepeval:
                    entry["deepeval"] = {"status": "not_applicable", "reason": "No context; deterministic abstention check used."}
            except Exception as exc:
                entry["error"] = f"{type(exc).__name__}: {exc}"
            report["cases"].append(entry)
    if args.compare:
        previous = json.loads(args.compare.read_text())
        report["comparison"] = {
            "previous_id": previous["id"],
            "previous_metrics": {c["id"]: c.get("metrics", {}) for c in previous["cases"]},
            "current_metrics": {c["id"]: c.get("metrics", {}) for c in report["cases"]},
        }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    output = args.output_dir / f"{report['id']}.json"
    output.write_text(json.dumps(report, indent=2))
    database = Database(settings.database_url)
    try:
        with database.sessions() as session:
            session.add(EvaluationRun(id=report["id"], report=report))
            session.commit()
    finally:
        database.engine.dispose()
    print(f"Saved evaluation report: {output}")
    failures = [c for c in report["cases"] if "error" in c or not all(
        c.get("metrics", {}).get(k, False)
        for k in ("evidence_outcome_correct", "citations_valid", "expected_terms_present")
    ) or any(
        isinstance(metric, dict) and ("error" in metric or
            (metric.get("score") is not None and metric["score"] < 0.7))
        for metric in c.get("deepeval", {}).values()
    )]
    print(f"{len(report['cases'])} cases; {len(failures)} failed/error cases.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
