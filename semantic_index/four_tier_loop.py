from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class SemanticDocument:
    doc_id: str
    kind: str
    title: str
    gml_id: str | None
    h3_res10: str | None
    horizontal_epsg: int
    vertical_datum: str
    geoid_model: str
    provenance_sha256: str
    source_path: str
    tags: tuple[str, ...]
    summary: str


@dataclass(frozen=True)
class FourTierHit:
    document: SemanticDocument
    matched_tier: int
    score: float
    datum_verified: bool


def _tokenize(text: str) -> list[str]:
    return [tok for tok in re.split(r"[^a-z0-9_:-]+", text.lower()) if len(tok) >= 2]


def _trigrams(text: str) -> set[str]:
    norm = f"  {text.lower()}  "
    return {norm[i : i + 3] for i in range(max(0, len(norm) - 2))}


def is_datum_verified(doc: SemanticDocument) -> bool:
    return (
        doc.horizontal_epsg == 2966
        and doc.vertical_datum == "NAVD88"
        and doc.geoid_model == "GEOID18"
        and bool(re.fullmatch(r"[0-9a-f]{64}", doc.provenance_sha256.lower()))
    )


class FourTierSemanticIndex:
    """4-Tier Loop semantic search index across code, GML IDs, H3 cells, and data fabrics."""

    def __init__(self) -> None:
        self._docs: dict[str, SemanticDocument] = {}
        self._tier1_exact: dict[str, SemanticDocument] = {}
        self._tier2_h3: dict[str, list[SemanticDocument]] = {}
        self._tier3_tokens: dict[str, set[str]] = {}

    def upsert(self, doc: SemanticDocument) -> None:
        self._docs[doc.doc_id] = doc
        self._tier1_exact[doc.doc_id.lower()] = doc
        if doc.gml_id:
            self._tier1_exact[doc.gml_id.lower()] = doc
        if doc.h3_res10:
            bucket = self._tier2_h3.setdefault(doc.h3_res10, [])
            if all(existing.doc_id != doc.doc_id for existing in bucket):
                bucket.append(doc)
        corpus = f"{doc.doc_id} {doc.title} {doc.gml_id or ''} {' '.join(doc.tags)} {doc.summary}"
        for tok in _tokenize(corpus):
            self._tier3_tokens.setdefault(tok, set()).add(doc.doc_id)

    def search(
        self,
        query: str,
        *,
        h3_res10: str | None = None,
        require_verified_datum: bool = False,
        limit: int = 8,
    ) -> list[FourTierHit]:
        q = query.strip()
        q_lower = q.lower()
        hits: dict[str, FourTierHit] = {}

        # Tier 1: Exact ID / GML ID
        exact = self._tier1_exact.get(q_lower)
        if exact is not None:
            verified = is_datum_verified(exact)
            if not require_verified_datum or verified:
                hits[exact.doc_id] = FourTierHit(exact, matched_tier=1, score=1.0, datum_verified=verified)

        # Tier 2: H3 Spatial Neighborhood
        if h3_res10:
            for doc in self._tier2_h3.get(h3_res10, []):
                verified = is_datum_verified(doc)
                if require_verified_datum and not verified:
                    continue
                if doc.doc_id not in hits:
                    hits[doc.doc_id] = FourTierHit(doc, matched_tier=2, score=0.92, datum_verified=verified)

        # Tier 3 & 4: Semantic Token + Trigram Index + Authoritative Datum Gate
        q_tokens = _tokenize(q)
        q_tri = _trigrams(q)
        for doc in self._docs.values():
            if doc.doc_id in hits:
                continue
            verified = is_datum_verified(doc)
            if require_verified_datum and not verified:
                continue
            token_hits = sum(1 for tok in q_tokens if doc.doc_id in self._tier3_tokens.get(tok, set()))
            token_score = (token_hits / len(q_tokens)) if q_tokens else 0.0
            doc_tri = _trigrams(f"{doc.title} {' '.join(doc.tags)} {doc.summary}")
            union_len = len(q_tri | doc_tri)
            jaccard = (len(q_tri & doc_tri) / union_len) if union_len else 0.0
            score = min(0.89, token_score * 0.65 + jaccard * 0.35)
            if score > 0.08 or not q:
                tier = 4 if verified else 3
                hits[doc.doc_id] = FourTierHit(
                    document=doc,
                    matched_tier=tier,
                    score=round(score + (0.05 if verified else 0.0), 4),
                    datum_verified=verified,
                )

        return sorted(hits.values(), key=lambda h: h.score, reverse=True)[:limit]
