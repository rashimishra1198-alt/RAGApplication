import re
from math import isfinite

from qdrant_client import models

STOP_WORDS = {
    "the", "is", "are", "a", "an", "and",
    "or", "to", "of", "in", "on", "what",
    "how", "does", "do", "when", "for"
}


def tokenize(text: str) -> set[str]:
    """Convert text into searchable lowercase tokens."""

    if not isinstance(text, str):
        raise ValueError("Text must be a string.")

    words = re.findall(r"[a-z0-9]+", text.lower())

    return {
        word for word in words
        if word not in STOP_WORDS
    }


def keyword_search(
    client,
    collection_name: str,
    query: str,
    limit: int = 5,
    source: str | None = None,
    query_filter: models.Filter | None = None
):
    """Retrieve chunks using simple keyword overlap."""

    if not query.strip():
        raise ValueError("Query cannot be empty.")

    if limit < 1:
        raise ValueError("Limit must be positive.")

    query_terms = tokenize(query)

    if not query_terms:
        return []

    offset = None
    matches = []

    # Read Qdrant points in batches.
    while True:

        scroll_options = {"scroll_filter": query_filter} if query_filter is not None else {}
        points, next_offset = client.scroll(
            collection_name=collection_name,
            limit=256,
            offset=offset,
            with_payload=True,
            with_vectors=False,
            **scroll_options
        )

        for point in points:

            payload = point.payload or {}

            # Apply the Day 4 source filter if requested.
            if source and payload.get("source") != source:
                continue

            document_text = payload.get("text", "")
            document_terms = tokenize(document_text)

            overlap = len(query_terms & document_terms)

            if overlap > 0:
                matches.append((overlap, point))

        if next_offset is None:
            break

        offset = next_offset

    # Highest keyword overlap first.
    matches.sort(
        key=lambda item: (item[0], str(item[1].id)),
        reverse=True
    )

    return [point for _, point in matches[:limit]]


def reciprocal_rank_fusion(
    rankings: list,
    k: int = 60
):
    """
    Merge multiple ranked lists using RRF.

    A document appearing high in both lists
    receives a stronger combined ranking.
    """

    scores = {}
    point_lookup = {}

    for ranking in rankings:

        for rank, point in enumerate(ranking):

            point_id = str(point.id)

            scores[point_id] = (
                scores.get(point_id, 0)
                + 1 / (k + rank + 1)
            )

            point_lookup[point_id] = point

    ranked_ids = sorted(
        scores,
        key=lambda point_id: scores[point_id],
        reverse=True
    )

    return [
        (point_lookup[point_id], scores[point_id])
        for point_id in ranked_ids
    ]


def hybrid_search(
    store,
    embedding_service,
    query: str,
    limit: int = 5,
    source: str | None = None,
    *,
    min_similarity_score: float | None = None,
    query_filter: models.Filter | None = None
):
    """Combine rankings, optionally requiring dense cosine relevance."""

    if not query.strip():
        raise ValueError("Query cannot be empty.")

    if limit < 1:
        raise ValueError("Limit must be positive.")

    if min_similarity_score is not None:
        if (
            isinstance(min_similarity_score, bool)
            or not isinstance(min_similarity_score, (int, float))
            or not isfinite(min_similarity_score)
            or not -1 <= min_similarity_score <= 1
        ):
            raise ValueError(
                "Minimum similarity score must be finite and between -1 and 1."
            )

    # Retrieve more candidates than the final result count.
    candidate_limit = max(limit * 4, 20)

    # Retriever 1: existing embedding-based search.
    filter_options = {"query_filter": query_filter} if query_filter is not None else {}
    dense_results = store.search(
        query=query,
        embedding_service=embedding_service,
        limit=candidate_limit,
        source=source,
        **filter_options
    )

    if min_similarity_score is not None:
        if any(not isfinite(point.score) for point in dense_results):
            raise RuntimeError("Retrieval returned a non-finite similarity score.")

        dense_results = [
            point for point in dense_results
            if point.score >= min_similarity_score
        ]

        if not dense_results:
            return []

    # Retriever 2: exact keyword overlap.
    keyword_results = keyword_search(
        client=store.client,
        collection_name=store.collection_name,
        query=query,
        limit=candidate_limit,
        source=source,
        **filter_options
    )

    if min_similarity_score is not None:
        # Lexical matches may rerank accepted evidence, not bypass acceptance.
        accepted = {str(point.id): point for point in dense_results}
        keyword_results = [
            accepted[str(point.id)]
            for point in keyword_results
            if str(point.id) in accepted
        ]

    # Combine both rankings.
    fused_results = reciprocal_rank_fusion(
        [dense_results, keyword_results]
    )

    return fused_results[:limit]