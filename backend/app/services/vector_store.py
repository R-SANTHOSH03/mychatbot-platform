"""Qdrant vector store with mandatory tenant filters.

One shared collection. Every point carries organization_id, chatbot_id, document_id and chunk_id
in its payload, and EVERY search/delete filters by organization_id (+ chatbot_id / document_id).
There is deliberately no method that searches without a tenant filter.
"""

import logging
from dataclasses import dataclass

from app.core.config import settings

logger = logging.getLogger("mychatbot.qdrant")


@dataclass
class VectorPoint:
    chunk_id: str
    vector: list[float]
    payload: dict


@dataclass
class VectorHit:
    chunk_id: str
    score: float
    payload: dict


class VectorStore:
    def __init__(self) -> None:
        self._client = None
        self._ready = False

    @property
    def client(self):
        if self._client is None:
            from qdrant_client import QdrantClient

            self._client = QdrantClient(url=settings.QDRANT_URL, api_key=settings.QDRANT_API_KEY or None, timeout=30)
        return self._client

    @property
    def collection(self) -> str:
        return settings.QDRANT_COLLECTION

    def ensure_collection(self) -> None:
        if self._ready:
            return
        from qdrant_client import models

        if not self.client.collection_exists(self.collection):
            self.client.create_collection(
                collection_name=self.collection,
                vectors_config=models.VectorParams(size=settings.EMBEDDING_DIM, distance=models.Distance.COSINE),
            )
            self.client.create_payload_index(
                self.collection, "organization_id",
                field_schema=models.KeywordIndexParams(type="keyword", is_tenant=True),
            )
            for field in ("chatbot_id", "document_id"):
                self.client.create_payload_index(self.collection, field, field_schema=models.PayloadSchemaType.KEYWORD)
            logger.info("Created Qdrant collection %s (dim=%s)", self.collection, settings.EMBEDDING_DIM)
        else:
            vectors = self.client.get_collection(self.collection).config.params.vectors
            size = getattr(vectors, "size", None)
            if size is not None and size != settings.EMBEDDING_DIM:
                raise RuntimeError(
                    f"Qdrant collection '{self.collection}' has dimension {size} but EMBEDDING_DIM={settings.EMBEDDING_DIM}. "
                    "Use a new QDRANT_COLLECTION name and reprocess documents."
                )
        self._ready = True

    @staticmethod
    def _tenant_filter(organization_id: str, chatbot_id: str | None = None, document_id: str | None = None):
        from qdrant_client import models

        if not organization_id:
            raise ValueError("organization_id is required for every vector operation")
        must = [models.FieldCondition(key="organization_id", match=models.MatchValue(value=organization_id))]
        if chatbot_id:
            must.append(models.FieldCondition(key="chatbot_id", match=models.MatchValue(value=chatbot_id)))
        if document_id:
            must.append(models.FieldCondition(key="document_id", match=models.MatchValue(value=document_id)))
        return models.Filter(must=must)

    def upsert(self, points: list[VectorPoint]) -> None:
        from qdrant_client import models

        self.ensure_collection()
        for p in points:
            if not p.payload.get("organization_id") or not p.payload.get("chatbot_id"):
                raise ValueError("Every vector must carry organization_id and chatbot_id")
        for i in range(0, len(points), 256):
            batch = points[i:i + 256]
            self.client.upsert(
                collection_name=self.collection,
                points=[models.PointStruct(id=p.chunk_id, vector=p.vector, payload=p.payload) for p in batch],
                wait=True,
            )

    def search(self, organization_id: str, chatbot_id: str, vector: list[float],
               top_k: int, min_score: float | None = None) -> list[VectorHit]:
        if not chatbot_id:
            raise ValueError("chatbot_id is required for search")
        self.ensure_collection()
        result = self.client.query_points(
            collection_name=self.collection,
            query=vector,
            query_filter=self._tenant_filter(organization_id, chatbot_id),
            limit=top_k,
            with_payload=True,
            score_threshold=min_score or None,
        )
        hits = []
        for point in result.points:
            payload = point.payload or {}
            # Defence in depth: never return a point from another tenant/chatbot.
            if payload.get("organization_id") != organization_id or payload.get("chatbot_id") != chatbot_id:
                logger.error("Tenant filter mismatch on point %s - dropped", point.id)
                continue
            hits.append(VectorHit(chunk_id=str(point.id), score=float(point.score), payload=payload))
        return hits

    def delete(self, organization_id: str, chatbot_id: str | None = None, document_id: str | None = None) -> None:
        from qdrant_client import models

        self.ensure_collection()
        self.client.delete(
            collection_name=self.collection,
            points_selector=models.FilterSelector(filter=self._tenant_filter(organization_id, chatbot_id, document_id)),
            wait=True,
        )


vector_store = VectorStore()
