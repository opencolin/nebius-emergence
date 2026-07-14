"""Verifier agent (DeepSeek-V3, a third model family on purpose).

For EACH citation, given (claim, the exact pinned source text), returns
{supported: bool, reason}. The verifier does NOT see the classifier's reasoning —
only the claim and the literal source text — so it is an independent check.
"""
from __future__ import annotations

from typing import List

from models import Citation, CitationCheck
from nebius_client import VERIFIER_MODEL, chat, parse_json
from pinned_corpus import get_source_text

SYSTEM = """You are an independent citation VERIFIER. You are given a CLAIM and the exact
SOURCE TEXT it is attributed to. Decide whether the source text SUPPORTS the claim.

Return a SINGLE JSON object:
{ "supported": boolean, "reason": string }

RULES:
- "supported" is true ONLY if the source text, on its own, substantiates the claim.
- If the claim adds facts not present in the source, or contradicts it, set supported=false.
- Be strict but fair: a faithful paraphrase of what the source says IS supported.
- Output ONLY the JSON object, no prose.
"""


def verify_one(citation: Citation) -> CitationCheck:
    source_text = get_source_text(citation.source_ref)
    if not source_text:
        return CitationCheck(
            claim=citation.claim,
            source_ref=citation.source_ref,
            supported=False,
            reason=f"Unknown source_ref '{citation.source_ref}' — no pinned text to verify against.",
        )
    user = (
        f"CLAIM:\n{citation.claim}\n\n"
        f"SOURCE TEXT (ref {citation.source_ref}):\n{source_text}\n\n"
        "Does the source text support the claim? Return the JSON object."
    )
    raw = chat(
        VERIFIER_MODEL,
        [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": user},
        ],
        json_mode=True,
    )
    data = parse_json(raw)
    return CitationCheck(
        claim=citation.claim,
        source_ref=citation.source_ref,
        supported=bool(data["supported"]),
        reason=str(data.get("reason", "")),
    )


def verify_all(citations: List[Citation]) -> List[CitationCheck]:
    return [verify_one(c) for c in citations]
