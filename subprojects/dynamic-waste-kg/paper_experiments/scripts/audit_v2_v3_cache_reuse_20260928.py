"""Offline audit for the proposed V2/V3 paired prompt experiment.

This script never calls an API.  It freezes the proposed V2 prompt, verifies
that V3 is byte-for-byte identical to the production prompt, and finds only
response records whose model and complete request hash can be reused.
"""
from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES  # noqa: E402
from wastekg.llm.pure_qwen_prompt import (  # noqa: E402
    RESPONSE_SCHEMA_VERSION,
    SYSTEM_PROMPT_V3,
    USER_PROMPT_V3,
)


CURRENT = ROOT / "artifacts/v3_eligibility_validation_sample_20260928/manifest.json"
V3_BRIDGE = ROOT / "artifacts/pure_qwen_v3_prompt_bridge_val_20260927/manifest.json"
V3_RESPONSES = ROOT / "artifacts/pure_qwen_v3_prompt_bridge_val_20260927/run/responses_qwen"
OUT = ROOT / "artifacts/v2_v3_prompt_review_20260928/cache_reuse_audit.json"
MODEL = "qwen3.8-max"


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def sha_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def request_hash(system: str, user: str, paths: list[str], mime: str) -> str:
    content = [{"type": "text", "text": user}]
    for path in paths:
        data = base64.b64encode(Path(path).read_bytes()).decode()
        content.append(
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{data}"}}
        )
    payload = {
        "model": MODEL,
        "temperature": 0,
        "enable_thinking": False,
        "max_tokens": 1536,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": content},
        ],
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def main() -> None:
    current = load(CURRENT)
    bridge = load(V3_BRIDGE)
    names_only = {name: [] for name in KNOWN_VISUAL_CLASSES}
    user_v2 = (
        "Identify the same marked target in both images. Category reference:\n"
        + json.dumps(names_only, ensure_ascii=False)
    )

    if current["response_schema_version"] != RESPONSE_SCHEMA_VERSION:
        raise ValueError("Current manifest schema is not the frozen V3 schema")
    if current["system"] != SYSTEM_PROMPT_V3 or current["user"] != USER_PROMPT_V3:
        raise ValueError("Current manifest does not contain the frozen V3 prompt")
    if bridge["system"] != SYSTEM_PROMPT_V3 or bridge["user"] != USER_PROMPT_V3:
        raise ValueError("Historical bridge does not contain the frozen V3 prompt")

    bridge_by_hashes = {tuple(item["hashes"]): item for item in bridge["items"]}
    reusable_v3 = []
    for item in current["items"]:
        old = bridge_by_hashes.get(tuple(item["hashes"]))
        if old is None:
            continue
        response_path = V3_RESPONSES / f"{old['id']}.json"
        if not response_path.exists():
            continue
        response = load(response_path)
        valid_request_hashes = {
            request_hash(SYSTEM_PROMPT_V3, USER_PROMPT_V3, item["paths"], "image/jpeg"),
            # Historical runner labeled JPEG bytes as PNG.  The production replay
            # code explicitly accepts this exact legacy request hash as well.
            request_hash(SYSTEM_PROMPT_V3, USER_PROMPT_V3, item["paths"], "image/png"),
        }
        if response.get("model") != MODEL or response.get("request_sha256") not in valid_request_hashes:
            continue
        reusable_v3.append(
            {
                "current_id": item["id"],
                "historical_id": old["id"],
                "image": item["image"],
                "candidate": item["candidate"],
                "response_state": response.get("state"),
                "response_sha256": hashlib.sha256(response_path.read_bytes()).hexdigest(),
            }
        )

    result = {
        "status": "offline_only_no_api_calls",
        "current_sample": len(current["items"]),
        "model": MODEL,
        "shared_system_prompt_sha256": sha_text(SYSTEM_PROMPT_V3),
        "v2": {
            "definition": "same V3 system and four-field schema; category arrays are empty",
            "user_prompt": user_v2,
            "user_prompt_sha256": sha_text(user_v2),
            "verified_reusable_calls": 0,
            "new_calls_if_approved": len(current["items"]),
            "reason": "No earlier cache uses this exact 10-class four-field V2 request protocol.",
        },
        "v3": {
            "response_schema_version": RESPONSE_SCHEMA_VERSION,
            "user_prompt_sha256": sha_text(USER_PROMPT_V3),
            "verified_reusable_calls": len(reusable_v3),
            "new_calls_if_approved": len(current["items"]) - len(reusable_v3),
            "reusable": reusable_v3,
        },
        "recommended_staged_plan": {
            "stage_1_prompt_ablation": {
                "paired_candidates": len(bridge["items"]),
                "confidence_interval": bridge["selection"]["confidence_interval"],
                "v3_historical_calls_reused": len(bridge["items"]),
                "v2_new_calls": len(bridge["items"]),
                "note": (
                    "Use the frozen 100-candidate bridge to select the prompt. "
                    "Its 100 V3 first attempts, including failures, are preserved."
                ),
            },
            "stage_2_v3_threshold_sample": {
                "candidates": len(current["items"]),
                "v3_exact_reuse": len(reusable_v3),
                "v3_new_calls": len(current["items"]) - len(reusable_v3),
            },
            "planned_new_calls_total": (
                len(bridge["items"]) + len(current["items"]) - len(reusable_v3)
            ),
        },
        "optional_full_700_paired_ablation_new_calls": (
            2 * len(current["items"]) - len(reusable_v3)
        ),
        "reuse_rule": (
            "Reuse only when model, full prompt, response schema, ordered image bytes, "
            "generation parameters, and complete request SHA-256 match. Preserve failed "
            "first attempts as failures; do not selectively retry them."
        ),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
