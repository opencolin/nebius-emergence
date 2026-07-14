"""Classifier agent (Qwen2.5-72B): ProductProfile + pinned corpus -> ClassificationResult.

Performs an EXPLICIT General Rules of Interpretation (GRI) walk and returns
{code, confidence, gri_path[], citations[]} where each citation = {claim, source_ref}
and every source_ref is a key into pinned_corpus.CORPUS.
"""
from __future__ import annotations

from models import Citation, ClassificationResult, ProductProfile
from nebius_client import CLASSIFIER_MODEL, chat, parse_json
from pinned_corpus import CORPUS, corpus_for_prompt

_VALID_REFS = ", ".join(CORPUS.keys())

SYSTEM = f"""You are a customs CLASSIFIER. Assign the correct HTS subheading using an
EXPLICIT General Rules of Interpretation (GRI) walk, grounded ONLY in the pinned
regulation text provided.

You are given PINNED SOURCES, each tagged with a [KEY]. You may cite ONLY these keys.
Valid source_ref keys: {_VALID_REFS}

Return a SINGLE JSON object:
{{
  "code": string,                 // HTS subheading, e.g. "8517.62.00"
  "confidence": number,           // 0.0 - 1.0
  "gri_path": [string, ...],      // ordered GRI reasoning steps you actually applied
  "citations": [                  // every material claim must be backed by a pinned source
    {{ "claim": string, "source_ref": string }}
  ],
  "primary_source_ref": string    // the ONE decisive citation (see below)
}}

RULES:
- Walk the GRI explicitly (GRI 1 first: terms of the headings and any relative section/
  chapter notes; only move on if GRI 1 does not resolve it).
- Each citation.claim must be DIRECTLY and LITERALLY supported by the text of the pinned
  source it references — do not overstate.
- source_ref MUST be one of the valid keys above.
- "primary_source_ref" MUST be the source_ref of the SINGLE citation that is the DECISIVE
  legal basis for `code` — the ruling or subheading text that most directly places these
  goods in that code. Choose the citation you would defend the classification on if only
  one were allowed. It MUST be one of your own citations' source_ref. A downstream verifier
  checks every citation against its exact source text; if the PRIMARY citation is
  unsupported the classification is escalated to a human, so make sure your primary claim is
  literally grounded. Incidental supporting citations are checked too but are not decisive.
- Set confidence >= 0.80 only when the pinned sources clearly support the code.
- Output ONLY the JSON object, no prose.
"""


def classify(profile: ProductProfile) -> ClassificationResult:
    user = (
        "PINNED SOURCES:\n"
        + corpus_for_prompt()
        + "\n\nPRODUCT PROFILE (JSON):\n"
        + profile.model_dump_json(indent=2)
        + "\n\nClassify this product. Return the JSON object as specified."
    )
    raw = chat(
        CLASSIFIER_MODEL,
        [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": user},
        ],
        json_mode=True,
        max_tokens=3000,
    )
    data = parse_json(raw)
    citations = [Citation(**c) for c in data.get("citations", [])]

    # Determine the decisive citation. Trust the model's declared primary_source_ref only
    # if it actually matches one of the citations; otherwise fall back to the lead citation.
    valid_refs = {c.source_ref for c in citations}
    primary = data.get("primary_source_ref")
    if primary not in valid_refs:
        primary = citations[0].source_ref if citations else None

    return ClassificationResult(
        code=str(data["code"]),
        confidence=float(data["confidence"]),
        gri_path=[str(s) for s in data.get("gri_path", [])],
        citations=citations,
        primary_source_ref=primary,
    )
