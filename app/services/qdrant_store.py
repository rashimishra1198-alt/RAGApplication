from uuid import uuid5, NAMESPACE_URL

from qdrant_client import QdrantClient, models

from app.ingestion.chunker import Chunk


class QdrantVectorStore:

    def __init__(
        self,
        client: QdrantClient,
        collection_name: str = "releaseguard_knowledge",
        vector_size: int = 1024
    ):
        

        self.client = client
        self.collection_name = collection_name
        self.vector_size = vector_size

    def ensure_source_index(self) -> None:

        try:
            self.client.create_payload_index(
                collection_name=self.collection_name,
                field_name="source",
                field_schema=models.PayloadSchemaType.KEYWORD,
                wait=True
            )

            print("Source payload index is ready.")

        except Exception as exc:
            raise RuntimeError(
                f"Unable to create source payload index: {exc}"
            ) from exc

    def ensure_collection(self):
        """
        Create the collection if it doesn't exist.
        Never silently replace an existing collection.
        """

        if self.client.collection_exists(self.collection_name):

            info = self.client.get_collection(
                self.collection_name
            )

            vector_config = info.config.params.vectors
            actual_size = getattr(vector_config, "size", None)

            if actual_size != self.vector_size:
                raise ValueError(
                    f"Collection dimension mismatch: "
                    f"expected {self.vector_size}, "
                    f"found {actual_size}"
                )

            return

        self.client.create_collection(
            collection_name=self.collection_name,
            vectors_config=models.VectorParams(
                size=self.vector_size,
                distance=models.Distance.COSINE
            )
        )

    def upsert_chunks(self, chunks, embedding_service):

        if not chunks:
            return 0

        texts = [chunk.text for chunk in chunks]

        # Generate embeddings using our existing Ollama service.
        vectors = embedding_service.embed_many(texts)

        if len(vectors) != len(chunks):
            raise ValueError(
                "Embedding count does not match chunk count"
            )

        points = []

        for chunk, vector in zip(chunks, vectors):

            if len(vector) != self.vector_size:
                raise ValueError(
                    f"Expected {self.vector_size} dimensions, "
                    f"received {len(vector)}"
                )

            metadata = chunk.metadata

            # Stable IDs make repeated ingestion of the same
            # source and chunk position an upsert, not duplication.
            stable_key = (
                f"{metadata.get('source', '')}|"
                f"{metadata.get('record_id', '')}|"
                f"{metadata.get('chunk_index', 0)}"
            )
            if metadata.get("version_id"):
                stable_key = f"{metadata['version_id']}|{stable_key}"

            point_id = str(
                uuid5(NAMESPACE_URL, stable_key)
            )

            payload = {
                **metadata,
                "text": chunk.text,
                "embedding_dimensions": len(vector)
            }

            points.append(
                models.PointStruct(
                    id=point_id,
                    vector=vector,
                    payload=payload
                )
            )

        self.client.upsert(
            collection_name=self.collection_name,
            points=points,
            wait=True
        )

        return len(points)

    def search(
        self,
        query: str,
        embedding_service,
        limit: int = 5,
        source: str | None = None,
        query_filter: models.Filter | None = None
    ):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Search query cannot be empty.")

        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("Limit must be a positive integer.")

        if source is not None:
            if not isinstance(source, str) or not source.strip():
                raise ValueError("Source cannot be empty.")

        # 2. Convert the question into an embedding
        try:
            query_vector = embedding_service.embed(query)

            if not query_vector:
                raise ValueError("Embedding service returned an empty vector.")

        except Exception as exc:
            raise RuntimeError(
                f"Unable to generate query embedding: {exc}"
            ) from exc

        if len(query_vector) != self.vector_size:
            raise ValueError("Query embedding dimension mismatch")

        # 3. Build an optional metadata filter
        if source is not None:
            must = list(query_filter.must or []) if query_filter else []
            query_filter = models.Filter(must=must + [
                    models.FieldCondition(
                        key="source",
                        match=models.MatchValue(value=source)
                    )
                ])

        # 4. Search Qdrant
        try:
            response = self.client.query_points(
                collection_name=self.collection_name,
                query=query_vector,
                query_filter=query_filter,
                limit=limit,
                with_payload=True
            )

            return response.points

        except Exception as exc:
            raise RuntimeError(
                f"Qdrant search failed: {exc}"
            ) from exc