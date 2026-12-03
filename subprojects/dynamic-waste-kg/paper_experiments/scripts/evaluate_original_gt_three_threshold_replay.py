"""Evaluate the frozen three-threshold baseline against original labels only.

Human class revisions and human eligibility fields are ignored. Existing
model-C predictions, fixed geometry matching and cached Qwen responses are
reused; no inference or API call is performed.
"""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "artifacts" / "current_c_lowconf_fullval_max300_20260916" / "cache.json"
SOURCE = ROOT / "artifacts" / "val_pure_qwen_unweighted_20260916_v2"
OUT = ROOT / "artifacts" / "original_gt_three_threshold_replay_20260921"
TP, TR, TA = 0.10, 0.20, 0.80
LEGACY_NAMES = (
    "concrete", "brick", "tile", "wood", "gypsum_board", "foam",
    "metal", "soft_plastic", "hard_plastic", "paperboard", "glass",
)


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def collapse(category: str | None, schema: str) -> str | None:
    if schema == "mineral10" and category in {"brick", "concrete"}:
        return "mineral_aggregate"
    return category


def response(item_id: str) -> dict | None:
    path = SOURCE / "responses_qwen" / f"{item_id}.json"
    if not path.is_file():
        return None
    record = load(path)
    result = record.get("result") if record.get("state") == "completed" else None
    return result if isinstance(result, dict) else None


def qwen_agrees(item: dict, schema: str) -> bool:
    result = response(item["id"])
    return bool(
        result
        and result.get("decision") == "supported"
        and collapse(result.get("top_1_class"), schema) == collapse(item["yolo_class"], schema)
    )


def qwen_supported_class(item: dict, schema: str) -> str | None:
    result = response(item["id"])
    if not result or result.get("decision") != "supported":
        return None
    top_1 = collapse(result.get("top_1_class"), schema)
    return top_1 if top_1 not in {None, "unknown"} else None


def route(item: dict, schema: str) -> tuple[str, bool]:
    confidence = float(item["confidence"])
    if confidence < TP:
        return "discarded", False
    if confidence < TR:
        return "review_required", False
    if confidence < TA:
        return ("accepted" if qwen_agrees(item, schema) else "review_required"), True
    return "accepted", False


def replacement_route(item: dict, schema: str) -> tuple[str, str | None, bool]:
    confidence = float(item["confidence"])
    yolo_class = collapse(item["yolo_class"], schema)
    if confidence < TP:
        return "discarded", None, False
    if confidence < TR:
        return "review_required", None, False
    if confidence < TA:
        replacement = qwen_supported_class(item, schema)
        return (
            ("accepted", replacement, True)
            if replacement is not None
            else ("review_required", None, True)
        )
    return "accepted", yolo_class, False


def metrics(items: list[dict], truths: list[list[str]], total_gt: int, schema: str) -> dict:
    def correct(item: dict) -> bool:
        gt_index = item["gt_index"]
        if gt_index is None:
            return False
        return collapse(item["yolo_class"], schema) == collapse(
            truths[item["image_index"]][gt_index], schema
        )

    routed = [(item, *route(item, schema)) for item in items]
    candidate_pool = [item for item in items if item["confidence"] >= TP]
    accepted_items = [item for item, status, _ in routed if status == "accepted"]
    accepted_correct = sum(correct(item) for item in accepted_items)
    yolo_all_correct = sum(correct(item) for item in candidate_pool)
    same_count = sorted(items, key=lambda item: (-item["confidence"], item["id"]))[: len(accepted_items)]
    same_count_correct = sum(correct(item) for item in same_count)
    medium = [item for item in items if TR <= item["confidence"] < TA]
    medium_confirmed = [item for item in medium if qwen_agrees(item, schema)]
    medium_confirmed_correct = sum(correct(item) for item in medium_confirmed)
    medium_matched = [item for item in medium if item["gt_index"] is not None]
    medium_confirmed_matched = [item for item in medium_confirmed if item["gt_index"] is not None]
    replacement_routed = [(item, *replacement_route(item, schema)) for item in items]
    replacement_accepted = [
        (item, final_class)
        for item, status, final_class, _ in replacement_routed
        if status == "accepted"
    ]

    def final_correct(item: dict, final_class: str | None) -> bool:
        gt_index = item["gt_index"]
        if gt_index is None or final_class is None:
            return False
        return final_class == collapse(truths[item["image_index"]][gt_index], schema)

    replacement_correct = sum(final_correct(item, final_class) for item, final_class in replacement_accepted)
    replacement_same_count = sorted(
        items, key=lambda item: (-item["confidence"], item["id"])
    )[: len(replacement_accepted)]
    replacement_same_count_correct = sum(correct(item) for item in replacement_same_count)
    medium_supported = [item for item in medium if qwen_supported_class(item, schema) is not None]
    corrected = sum(
        not correct(item) and final_correct(item, qwen_supported_class(item, schema))
        for item in medium_supported
    )
    damaged = sum(
        correct(item) and not final_correct(item, qwen_supported_class(item, schema))
        for item in medium_supported
    )
    return {
        "candidate_pool_at_tp": len(candidate_pool),
        "yolo_accept_all_at_tp": {
            "accepted": len(candidate_pool),
            "correct": yolo_all_correct,
            "precision": yolo_all_correct / len(candidate_pool),
            "correct_recall_over_actionable_gt": yolo_all_correct / total_gt,
        },
        "three_threshold": {
            "accepted": len(accepted_items),
            "correct": accepted_correct,
            "precision": accepted_correct / len(accepted_items),
            "correct_recall_over_actionable_gt": accepted_correct / total_gt,
            "automatic_coverage_of_tp_pool": len(accepted_items) / len(candidate_pool),
            "vlm_calls": sum(called for _, _, called in routed),
            "review_required": sum(status == "review_required" for _, status, _ in routed),
            "discarded": sum(status == "discarded" for _, status, _ in routed),
        },
        "yolo_same_accept_count": {
            "accepted": len(same_count),
            "correct": same_count_correct,
            "precision": same_count_correct / len(same_count),
        },
        "three_threshold_minus_same_count_yolo": {
            "net_correct": accepted_correct - same_count_correct,
            "precision_points": 100 * (accepted_correct - same_count_correct) / len(accepted_items),
        },
        "vlm_supported_replacement": {
            "rule": "Within [Tr, Ta), accept Qwen Top-1 when decision=supported; otherwise review.",
            "accepted": len(replacement_accepted),
            "correct": replacement_correct,
            "precision": replacement_correct / len(replacement_accepted),
            "correct_recall_over_actionable_gt": replacement_correct / total_gt,
            "automatic_coverage_of_tp_pool": len(replacement_accepted) / len(candidate_pool),
            "review_required": sum(
                status == "review_required" for _, status, _, _ in replacement_routed
            ),
            "medium_supported": len(medium_supported),
            "medium_corrected": corrected,
            "medium_damaged": damaged,
            "medium_net_change": corrected - damaged,
            "yolo_same_accept_count": {
                "accepted": len(replacement_same_count),
                "correct": replacement_same_count_correct,
                "precision": replacement_same_count_correct / len(replacement_same_count),
            },
            "minus_same_count_yolo": {
                "net_correct": replacement_correct - replacement_same_count_correct,
                "precision_points": 100 * (
                    replacement_correct - replacement_same_count_correct
                ) / len(replacement_accepted),
            },
        },
        "medium_band": {
            "candidates": len(medium),
            "yolo_correct": sum(correct(item) for item in medium),
            "geometry_matched": len(medium_matched),
            "yolo_semantic_accuracy_given_match": (
                sum(correct(item) for item in medium_matched) / len(medium_matched)
                if medium_matched else None
            ),
            "qwen_confirmed": len(medium_confirmed),
            "confirmed_correct": medium_confirmed_correct,
            "confirmation_precision": medium_confirmed_correct / len(medium_confirmed),
            "confirmation_coverage": len(medium_confirmed) / len(medium),
            "qwen_confirmed_geometry_matched": len(medium_confirmed_matched),
            "confirmation_semantic_precision_given_match": (
                sum(correct(item) for item in medium_confirmed_matched) / len(medium_confirmed_matched)
                if medium_confirmed_matched else None
            ),
            "qwen_confirmed_unmatched": len(medium_confirmed) - len(medium_confirmed_matched),
        },
    }


def main() -> None:
    result_path = OUT / "result.json"
    if result_path.exists():
        raise FileExistsError(f"Result already exists; refusing overwrite: {result_path}")
    cache = load(CACHE)
    manifest = load(SOURCE / "manifest.json")
    if len(cache["records"]) != len(manifest["images"]):
        raise ValueError("Cache and manifest image counts differ")

    original_truths: list[list[str]] = []
    for record, image in zip(cache["records"], manifest["images"]):
        if record["image"] != image["image"]:
            raise ValueError("Cache and manifest image order differ")
        original_truths.append(
            [LEGACY_NAMES[record["gt_classes"][source_index]] for source_index in image["gt_ids"]]
        )
    total_actionable_gt = sum(len(values) for values in original_truths)
    items = manifest["items"]
    cache_summary = load(CACHE.parent / "summary.json")
    full_gt_at_tp = cache_summary["threshold_totals"][str(TP)]
    output = {
        "status": "original-label replay; human corrections and eligibility filters disabled",
        "split": "val",
        "images": len(original_truths),
        "thresholds": {"tp": TP, "tr": TR, "ta": TA},
        "frozen_candidates": len(items),
        "actionable_original_gt": total_actionable_gt,
        "all_original_gt_secondary_scope": {
            "gt": full_gt_at_tp["gt"],
            "candidates_at_tp": full_gt_at_tp["candidates"],
            "matched": full_gt_at_tp["matched"],
            "mask_recall": full_gt_at_tp["mask_recall"],
            "class_correct_matches": full_gt_at_tp["class_correct"],
            "class_correct_recall": full_gt_at_tp["class_correct"] / full_gt_at_tp["gt"],
            "note": "Includes small/non-actionable GT while predictions retain the task-size filter.",
        },
        "schemas": {
            schema: metrics(items, original_truths, total_actionable_gt, schema)
            for schema in ("waste11", "mineral10")
        },
        "limitations": [
            "Original dataset labels are treated as truth even where later human audit found errors.",
            "This is validation replay, not independent testing.",
            "Qwen responses are cached from the legacy 11-class prompt; mineral10 is an output collapse only.",
            "The three-threshold path changes acceptance/review status and does not improve masks.",
        ],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
