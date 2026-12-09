# SPDX-License-Identifier: MIT
"""Dark-launch pattern: ship a risky capability to production switched OFF, with graceful fallback.

Illustrative / sanitized. Every AI slice in the platform shipped this way — deployed live but inert
behind a flag, so the rollout carried zero behaviour change until deliberately switched on (and the
flag is the instant rollback). The two habits worth stealing:

  1. A three-way source of truth: explicit input > new capability (flagged) > always-safe fallback.
  2. A `None`-vs-empty contract: `None` means "the new path is UNAVAILABLE, fall back", while `[]`
     means "it ran and legitimately found nothing" — the caller must treat those differently, or a
     misconfigured feature silently empties real results.
"""
from __future__ import annotations

import os


def _enabled(flag: str) -> bool:
    return os.getenv(flag, "").lower() in ("1", "true", "yes", "on")


def assemble_evidence(section, tenant, provided, *, retrieve, whole_doc_fallback):
    """Choose what the model sees, and record which path was taken (for the glass-box trace).

    `retrieve` returns a dict (semantic result) or None (unavailable). `whole_doc_fallback` is the
    pre-existing, always-safe behaviour. With the flag off, this is byte-for-byte the old behaviour —
    which is what makes deploying the new code safe.
    """
    if provided:                                    # 1. an explicit, human-picked input always wins
        return provided, {"mode": "provided", "n": len(provided)}

    if _enabled("RETRIEVAL_ENABLED"):               # 2. the new capability, only when switched on
        result = retrieve(section, tenant)          #    None => unavailable (embeddings down / not PG)
        if result is not None:                      #    a dict (even with 0 items) => it genuinely ran
            return result["items"], {"mode": "semantic", "n": len(result["items"]),
                                     "provenance": result.get("provenance", [])}

    docs = whole_doc_fallback(section, tenant)       # 3. always-safe fallback (today's behaviour)
    return docs, {"mode": "whole-doc", "n": len(docs)}
