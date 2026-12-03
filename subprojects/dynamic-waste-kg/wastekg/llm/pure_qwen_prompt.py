"""Frozen V3 prompt for category-independent construction-waste verification.

The VLM never receives the YOLO class or confidence.  It produces an
independent Top-1 hypothesis plus short visible evidence.  Runtime acceptance
is performed later by :mod:`wastekg.perception.pure_qwen_verifier`.
"""

from __future__ import annotations

import json


RESPONSE_SCHEMA_VERSION = "pure_qwen_top1_v3"

SYSTEM_PROMPT_V3 = (
    "You are a construction-waste visual verifier. Classify only the magenta-marked "
    "target. Image 1 shows its location in the whole scene; Image 2 is an expanded "
    "unmarked crop of the same target. Use visible evidence from the target, not nearby "
    "objects. Select one category from the supplied category set or unknown. Category "
    "descriptions show possible appearances, not mandatory features. Do not infer "
    "invisible composition, density, stiffness, or mechanical properties. If visible "
    "evidence is insufficient, use unknown. Return JSON only with exactly: top_1_class, "
    "top_2_class, evidence_for_top_1, evidence_against_top_1. Do not output confidence. "
    "Evidence lists contain at most three short visible observations."
)

CATEGORY_REFERENCE = {
    "mineral_aggregate": [
        "concrete-, mortar-, brick-, masonry-, or stone-like construction fragment; may "
        "show a dense granular/cement-like body, embedded aggregate, or a fairly uniform "
        "fired-masonry body"
    ],
    "tile": [
        "thin flat manufactured fragment; may show a smooth face and sharp angular "
        "fracture edges"
    ],
    "wood": [
        "may show directional grain, elongated fibres, splinters, or a manufactured "
        "board form"
    ],
    "gypsum_board": [
        "support when a pale powdery core, broken gypsum-like cross-section, or visible "
        "paper-facing/core layers are present; flatness or pale colour alone is insufficient"
    ],
    "foam": [
        "cellular, porous, or bead-like structure visible on a surface or fracture"
    ],
    "metal": [
        "may show sheet folds, manufactured edges, concentrated reflections, coating, "
        "or oxidation"
    ],
    "soft_plastic": [
        "thin film, bag, wrap, or flexible packaging with visible folds, wrinkles, or "
        "overlapping film layers; curvature alone is insufficient"
    ],
    "hard_plastic": [
        "shape-retaining plastic object such as a rigid fragment, container, pipe, or "
        "conduit; a curved pipe remains hard plastic unless visibly a thin film or bag"
    ],
    "paperboard": [
        "paper-based sheet or board with fibres, layered edges, corrugation, printing, "
        "folds, or torn paper edges"
    ],
    "glass": [
        "may transmit background, show concentrated reflections, and have sharp "
        "fracture-like edges"
    ],
}

USER_PROMPT_V3 = (
    "Identify the same marked target in both images. Category reference:\n"
    + json.dumps(CATEGORY_REFERENCE, ensure_ascii=False)
)

