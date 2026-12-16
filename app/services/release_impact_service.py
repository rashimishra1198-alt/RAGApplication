import logging

from app.services.hybrid_retrieval import hybrid_search


logger = logging.getLogger(__name__)


class ReleaseImpactService:
    """
    Retrieves evidence related to a proposed release change
    and produces a structured impact report.
    """

    CATEGORY_KEYWORDS = {
        "requirements": ["requirement", "requirements"],
        "api_specs": [
            "api-spec", "api_specs", "api-specs",
            "api-", ".yaml", ".yml"
        ],
        "test_cases": ["test-case", "test_cases", "test-cases"],
        "defects": ["defect", "defects", "bug"]
    }

    RISK_KEYWORDS = {
        "duplicate", "failure", "failed", "timeout",
        "error", "critical", "payment", "refund"
    }

    # Calibrated on local positive/negative changes; see docs/retrieval-relevance.md.
    MIN_SIMILARITY_SCORE = 0.66

    def __init__(self, store, embedding_service):
        self.store = store
        self.embedding_service = embedding_service

    def _classify_evidence(self, payload):
        """Classify a retrieved record using its metadata and source."""

        source = str(payload.get("source", "")).lower()
        document_type = str(payload.get("type", "")).lower()

        searchable_value = f"{source} {document_type}"

        for category, keywords in self.CATEGORY_KEYWORDS.items():
            if any(keyword in searchable_value for keyword in keywords):
                return category

        return "other"

    def analyze_change(self, change_description, limit=10):
        """Retrieve evidence and create a release impact report."""

        if not isinstance(change_description, str) or not change_description.strip():
            raise ValueError("Release change description cannot be empty.")

        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("Limit must be a positive integer.")

        results = hybrid_search(
            store=self.store,
            embedding_service=self.embedding_service,
            query=change_description,
            limit=limit,
            min_similarity_score=self.MIN_SIMILARITY_SCORE
        )

        categories = {
            "requirements": [],
            "api_specs": [],
            "test_cases": [],
            "defects": [],
            "other": []
        }

        evidence = []
        risk_signals = set()

        for point, retrieval_score in results:
            payload = point.payload or {}

            text = payload.get("text", "")
            source = payload.get("source")
            chunk_index = payload.get("chunk_index")

            if (
                not isinstance(text, str)
                or not text.strip()
                or not isinstance(source, str)
                or not source.strip()
                or source.strip().lower() == "unknown source"
                or isinstance(chunk_index, bool)
                or not isinstance(chunk_index, int)
                or chunk_index < 0
            ):
                logger.warning(
                    "Excluded release evidence without usable text or source/chunk reference"
                )
                continue

            category = self._classify_evidence(payload)

            item = {
                "source": source,
                "category": category,
                "text": text,
                "record_id": payload.get("record_id"),
                "chunk_index": chunk_index,
                "retrieval_score": retrieval_score
            }

            categories[category].append(item)
            evidence.append(item)

            if category == "defects":
                risk_signals.add("Related historical defect evidence found")

            text_lower = text.lower()

            for keyword in self.RISK_KEYWORDS:
                if keyword in text_lower:
                    risk_signals.add(
                        f"Retrieved evidence mentions: {keyword}"
                    )

        # Transparent prototype heuristic.
        if not evidence:
            risk_level = "INSUFFICIENT_EVIDENCE"
            risk_signals.add(
                "Supporting evidence was insufficient: no relevant records "
                "with valid source and chunk references were found. "
                "Release risk was not assessed."
            )
        elif categories["defects"]:
            risk_level = "HIGH"
        elif categories["api_specs"] or categories["test_cases"]:
            risk_level = "MEDIUM"
        else:
            risk_level = "LOW"

        return {
            "change_description": change_description,
            "risk_level": risk_level,
            "risk_signals": sorted(risk_signals),
            "evidence_count": len(evidence),
            "impacted_areas": {
                category: len(items)
                for category, items in categories.items()
            },
            "evidence": evidence
        }
