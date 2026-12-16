from math import isfinite

from app.contracts import Evidence, Factor


SEVERITY = {"low": 0.25, "medium": 0.5, "high": 0.75, "critical": 1.0}


def entity_key(item: Evidence) -> tuple[str, str]:
    field = {"requirements": "requirement_id", "test_cases": "test_case_id",
             "defects": "defect_id", "api_specs": "api_name"}.get(item.category)
    identity = item.metadata.get(field) if field else None
    identity = identity or item.record_id
    if not identity or identity == "document" or str(identity).startswith(("record-", "row-")):
        identity = f"{item.document_id}:{identity or 'document'}"
    return item.category, str(identity)


class RiskScorer:
    def __init__(self, weights: dict[str, float], medium: int = 30, high: int = 65):
        required = {"criticality", "change_severity", "requirements", "apis", "defects", "coverage_gap"}
        if (
            set(weights) != required
            or any(not isfinite(v) or v < 0 for v in weights.values())
            or abs(sum(weights.values()) - 100) > 0.0001
            or not 0 < medium < high <= 100
        ):
            raise ValueError("Risk weights must total 100 and thresholds must be ordered.")
        self.weights = dict(weights)
        self.medium = medium
        self.high = high

    @property
    def policy(self) -> dict:
        return {"version": "1", "weights": self.weights,
                "medium_threshold": self.medium, "high_threshold": self.high}

    def score(self, evidence: list[Evidence], change_severity: str) -> tuple[int | None, str, list[Factor]]:
        if change_severity not in SEVERITY:
            raise ValueError("Unknown change severity.")
        if not evidence:
            return None, "INSUFFICIENT_EVIDENCE", []

        entities: dict[tuple[str, str], list[Evidence]] = {}
        for item in evidence:
            key = entity_key(item)
            entities.setdefault(key, []).append(item)
        requirements = [v for k, v in entities.items() if k[0] == "requirements"]
        apis = [v for k, v in entities.items() if k[0] == "api_specs"]
        tests = [v for k, v in entities.items() if k[0] == "test_cases"]
        defects = [e for e in evidence if e.category == "defects"]
        criticality = max(
            (SEVERITY.get(str(e.metadata.get("criticality", "")).lower(), 0) for e in evidence),
            default=0,
        )
        defect_severity = max(
            (SEVERITY.get(str(e.metadata.get("severity", "")).lower(), 0.5) for e in defects),
            default=0,
        )
        covered = {
            str(e.metadata["requirement_id"]) for group in tests for e in group
            if e.metadata.get("requirement_id")
        }
        uncovered = [
            group for group in requirements
            if str(group[0].metadata.get("requirement_id") or group[0].record_id) not in covered
        ]
        gap = len(uncovered) / len(requirements) if requirements else (0 if tests else 1)
        factors = [
            ("criticality", criticality,
             "Maximum declared business criticality; missing metadata contributes zero.",
             [e.citation for e in evidence if e.metadata.get("criticality")]),
            ("change_severity", SEVERITY[change_severity],
             f"User-declared change severity: {change_severity}; not inferred by the LLM.", []),
            ("requirements", min(len(requirements) / 5, 1),
             f"{len(requirements)} unique retrieved requirements; capped at five.",
             [e.citation for group in requirements for e in group]),
            ("apis", min(len(apis) / 5, 1),
             f"{len(apis)} unique retrieved API entities; capped at five.",
             [e.citation for group in apis for e in group]),
            ("defects", defect_severity,
             "Maximum historical defect severity; unspecified severity treated as medium.",
             [e.citation for e in defects]),
            ("coverage_gap", gap,
             "Missing explicit requirement-to-test links in retrieved evidence; not proof that tests do not exist.",
             [e.citation for group in uncovered for e in group]),
        ]
        breakdown = [
            Factor(factor=name, points=round(value * self.weights[name], 4),
                   max_points=self.weights[name], explanation=reason,
                   citations=sorted(set(citations)))
            for name, value, reason, citations in factors
        ]
        score = min(100, max(0, round(sum(f.points for f in breakdown))))
        level = "HIGH" if score >= self.high else "MEDIUM" if score >= self.medium else "LOW"
        return score, level, breakdown
