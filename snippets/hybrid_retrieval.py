# SPDX-License-Identifier: MIT
"""Hybrid retrieval (dense + sparse) over Postgres/pgvector, fused with Reciprocal Rank Fusion.

Illustrative / sanitized — mirrors the pattern from the production system without any client data,
prompts, or criteria. The point being demonstrated:

  * dense vector search (semantic meaning) catches paraphrases;
  * sparse full-text search catches exact identifiers (claim refs, clause numbers) that embeddings miss;
  * RRF fuses the two ranked lists robustly, with no fragile weight tuning;
  * every query is filtered by a PARTITION KEY *before* ranking — the invariant that prevents one
    tenant's data leaking into another's results.
"""
from __future__ import annotations

from dataclasses import dataclass
from sqlalchemy import text


@dataclass
class Hit:
    id: int
    label: str
    text: str
    score: float


def hybrid_search(session, *, tenant: str, query_text: str, query_vec: list[float],
                  k: int = 6, min_similarity: float = 0.35) -> list[Hit]:
    """Return the top passages for one query, fused across a dense and a sparse arm.

    `tenant` is the partition key and is applied in the WHERE clause of BOTH arms — never post-filtered.
    A vector search that forgets this still returns plausible results... from the wrong tenant.
    """
    qv = "[" + ",".join(f"{x:.6f}" for x in query_vec) + "]"

    # Dense arm: pgvector cosine distance (`<=>`); similarity = 1 - distance, gated by a threshold so a
    # weak match contributes nothing (the caller can then honestly report "no evidence found").
    dense = session.execute(text(
        "SELECT id, label, text, 1 - (embedding <=> CAST(:qv AS vector)) AS sim "
        "FROM chunks WHERE tenant = :t AND embedding IS NOT NULL "
        "ORDER BY embedding <=> CAST(:qv AS vector) ASC LIMIT :k"
    ), {"qv": qv, "t": tenant, "k": k}).mappings().all()

    # Sparse arm: OR the query terms (not AND) so a chunk matches on ANY shared term, ranked by ts_rank.
    # AND-semantics would miss a row-sized chunk holding only some of a multi-term query.
    orq = " | ".join(dict.fromkeys(t for t in _tokens(query_text)))
    sparse = session.execute(text(
        "SELECT id, label, text FROM chunks WHERE tenant = :t "
        "AND to_tsvector('english', text) @@ to_tsquery('english', :orq) "
        "ORDER BY ts_rank(to_tsvector('english', text), to_tsquery('english', :orq)) DESC LIMIT :k"
    ), {"t": tenant, "orq": orq, "k": k}).mappings().all() if orq else []

    # Reciprocal Rank Fusion: each result scores 1/(K+rank) in each list; sum across lists.
    K = 60
    keep = {r["id"] for r in dense if r["sim"] is not None and r["sim"] >= min_similarity}
    fused: dict[int, dict] = {}
    for rank, r in enumerate(dense):
        if r["id"] in keep:  # dense contributes only above the similarity threshold
            fused.setdefault(r["id"], {"row": r, "s": 0.0})["s"] += 1 / (K + rank)
    for rank, r in enumerate(sparse):  # sparse always contributes (exact-term matches)
        fused.setdefault(r["id"], {"row": r, "s": 0.0})["s"] += 1 / (K + rank)

    ranked = sorted(fused.values(), key=lambda e: e["s"], reverse=True)
    return [Hit(id=e["row"]["id"], label=e["row"]["label"], text=e["row"]["text"], score=round(e["s"], 5))
            for e in ranked]


import re
_WORD = re.compile(r"[a-z0-9]+")
_STOP = {"the", "and", "of", "to", "a", "in", "for", "is", "are", "on", "with", "by"}


def _tokens(q: str) -> list[str]:
    return [t for t in _WORD.findall(q.lower()) if len(t) > 2 and t not in _STOP]
