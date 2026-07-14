"""PINNED regulation-text constants — an HONEST stand-in for RAG retrieval.

These are short, illustrative excerpts pinned as Python constants. In a later task
they would be replaced by a real retrieval layer (pgvector + source documents).
Each entry is labelled with its real-world source so a human can trace provenance.

This module is pure data + a lookup helper. NO LLM imports.
"""
from __future__ import annotations

from typing import Dict

# key -> {"source": <human-readable provenance>, "text": <pinned excerpt>}
CORPUS: Dict[str, Dict[str, str]] = {
    "HTS_8517_HEADING": {
        "source": "US Harmonized Tariff Schedule (2024), heading 8517 (illustrative excerpt)",
        "text": (
            "8517 — Telephone sets, including smartphones and other telephones for "
            "cellular networks or for other wireless networks; other apparatus for the "
            "transmission or reception of voice, images or other data, including apparatus "
            "for communication in a wired or wireless network (such as a local or wide area "
            "network), other than transmission or reception apparatus of heading 8443, "
            "8525, 8527 or 8528."
        ),
    },
    "HTS_8517_62": {
        "source": "US HTS (2024), subheading 8517.62 (illustrative excerpt)",
        "text": (
            "8517.62 — Machines for the reception, conversion and transmission or "
            "regeneration of voice, images or other data, including switching and routing "
            "apparatus. This subheading covers low-power short-range wireless data "
            "transceivers, including devices communicating over Bluetooth and other "
            "personal-area wireless networks."
        ),
    },
    "HTS_8517_13": {
        "source": "US HTS (2024), subheading 8517.13 (illustrative excerpt)",
        "text": (
            "8517.13 — Smartphones. This subheading is reserved for telephones for "
            "cellular networks that are smartphones; it does not cover devices that are "
            "not telephones for cellular networks."
        ),
    },
    "CROSS_BLE_WEARABLE": {
        "source": "CBP CROSS ruling database — BLE wearable classification (illustrative snippet)",
        "text": (
            "A wearable electronic pendant whose sole communication function is Bluetooth "
            "Low Energy (BLE) data transmission to a paired host, and which is not a "
            "telephone for a cellular network, is classified as other apparatus for the "
            "transmission or reception of data in a wireless network under subheading "
            "8517.62. Such a device is not classifiable as a smartphone (8517.13) because "
            "it is not a telephone for a cellular network."
        ),
    },
    "IATA_PI967": {
        "source": "IATA DGR / ICAO Technical Instructions — Packing Instruction 967, UN3481 (illustrative excerpt)",
        "text": (
            "Packing Instruction 967 applies to lithium ion cells and batteries "
            "(UN 3481) contained in equipment. Section II applies where cells do not "
            "exceed 20 Wh and batteries do not exceed 100 Wh. Equipment containing "
            "lithium ion batteries must bear the lithium battery mark, and the cells or "
            "batteries must have passed the UN Manual of Tests and Criteria, Part III, "
            "sub-section 38.3 (UN 38.3 test summary required)."
        ),
    },
    "IATA_PI965": {
        "source": "IATA DGR / ICAO Technical Instructions — Packing Instruction 965, UN3480 (illustrative excerpt)",
        "text": (
            "Packing Instruction 965 applies to lithium ion cells and batteries "
            "(UN 3480) shipped by themselves (not contained in, nor packed with, "
            "equipment). Cells and batteries must be offered for transport at a state of "
            "charge (SOC) not exceeding 30% of their rated capacity. Consignments "
            "exceeding this state-of-charge limit are forbidden for transport by air "
            "under Section IA/IB/II of PI965."
        ),
    },
    "SCREENING_LIST": {
        "source": "Restricted-party screening list (task-1 deterministic stub; task-3 replaces with CRAFT NL->SQL)",
        "text": (
            "Denied/restricted parties are screened by name. Any consignee matching a "
            "listed restricted entity must be escalated to a human compliance officer "
            "and may not be auto-cleared."
        ),
    },
}


def get_source_text(source_ref: str) -> str:
    """Return the pinned text for a corpus key, or empty string if unknown."""
    entry = CORPUS.get(source_ref)
    return entry["text"] if entry else ""


def get_source_label(source_ref: str) -> str:
    entry = CORPUS.get(source_ref)
    return entry["source"] if entry else source_ref


def corpus_for_prompt() -> str:
    """Render the whole corpus as a labelled block for injection into a prompt."""
    blocks = []
    for key, entry in CORPUS.items():
        blocks.append(f"[{key}] (source: {entry['source']})\n{entry['text']}")
    return "\n\n".join(blocks)
