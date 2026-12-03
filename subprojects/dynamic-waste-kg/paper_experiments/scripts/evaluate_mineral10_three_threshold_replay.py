"""Replay the frozen three-threshold validation evidence under mineral10 labels.

No model inference or API call is performed. Existing model-C candidates,
fixed GT matches, human audits and cached Qwen responses are reused. The
result is a taxonomy-collapse diagnostic, not a substitute for evaluating a
newly trained 10-class model.
"""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "artifacts" / "val_pure_qwen_unweighted_20260916_v2"
MEDIUM = ROOT / "artifacts" / "full_medium262_human_review_20260916" / "result.json"
OUT = ROOT / "artifacts" / "mineral10_three_threshold_replay_20260921"
TP, TR, TA = 0.10, 0.20, 0.80


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def collapse(category: str | None, schema: str) -> str | None:
    if schema == "mineral10" and category in {"brick", "concrete"}:
        return "mineral_aggregate"
    return category


def item_correct(item: dict, images: list[dict], schema: str) -> bool:
    if item["human_invalid"] or item["human_unresolved"] or item["gt_index"] is None:
        return False
    truth = images[item["image_index"]]["gt_classes"][item["gt_index"]]
    return collapse(item["yolo_class"], schema) == collapse(truth, schema)


def qwen_response(item: dict) -> dict | None:
    path = SOURCE / "responses_qwen" / f"{item['id']}.json"
    if not path.is_file():
        return None
    record = load(path)
    result = record.get("result") if record.get("state") == "completed" else None
    return result if isinstance(result, dict) else None


def verifier_agrees(item: dict, schema: str) -> bool:
    response = qwen_response(item)
    return bool(
        response
        and response.get("decision") == "supported"
        and collapse(response.get("top_1_class"), schema)
        == collapse(item["yolo_class"], schema)
    )


def route(item: dict, schema: str) -> tuple[str, bool]:
    confidence = float(item["confidence"])
    if confidence < TP:
        return "discarded", False
    if confidence < TR:
        return "review_required", False
    if confidence < TA:
        return ("accepted" if verifier_agrees(item, schema) else "review_required"), True
    return "accepted", False


def selective_metrics(items: list[dict], images: list[dict], total_gt: int, schema: str) -> dict:
    routed = [(item, *route(item, schema)) for item in items]
    accepted_items = [item for item, status, _ in routed if status == "accepted"]
    correct = sum(item_correct(item, images, schema) for item in accepted_items)
    unresolved = sum(item["human_unresolved"] for item in accepted_items)
    candidate_pool = [item for item in items if item["confidence"] >= TP]
    yolo_all_correct = sum(item_correct(item, images, schema) for item in candidate_pool)
    same_count = sorted(items, key=lambda item: (-item["confidence"], item["id"]))[: len(accepted_items)]
    same_count_correct = sum(item_correct(item, images, schema) for item in same_count)
    accepted = len(accepted_items)
    return {
        "thresholds": {"tp": TP, "tr": TR, "ta": TA},
        "candidate_pool_at_tp": len(candidate_pool),
        "discarded_below_tp": sum(status == "discarded" for _, status, _ in routed),
        "vlm_calls": sum(called for _, _, called in routed),
        "review_required": sum(status == "review_required" for _, status, _ in routed),
        "selective": {
            "accepted": accepted,
            "correct": correct,
            "precision_lower": correct / accepted,
            "precision_upper": (correct + unresolved) / accepted,
            "correct_recall_over_actionable_gt": correct / total_gt,
            "automatic_coverage_of_tp_pool": accepted / len(candidate_pool),
        },
        "yolo_accept_all_at_tp": {
            "accepted": len(candidate_pool),
            "correct": yolo_all_correct,
            "precision": yolo_all_correct / len(candidate_pool),
            "correct_recall_over_actionable_gt": yolo_all_correct / total_gt,
        },
        "yolo_same_accept_count": {
            "accepted": len(same_count),
            "correct": same_count_correct,
            "precision": same_count_correct / len(same_count),
        },
        "selective_minus_same_count_yolo": {
            "net_correct": correct - same_count_correct,
            "precision_points": 100 * (correct - same_count_correct) / accepted,
        },
        "merge_only_new_correct": sum(
            item_correct(item, images, "mineral10") and not item_correct(item, images, "waste11")
            for item in accepted_items
        ) if schema == "mineral10" else 0,
    }


def reviewed_subset(rows: list[dict], schema: str, *, strict_mask: bool) -> dict:
    key = "strict_mask_eligible" if strict_mask else "common_eligible"
    eligible = [row for row in rows if row[key]]
    accepted = [
        row
        for row in eligible
        if row["qwen"].get("decision") == "supported"
        and collapse(row["qwen"].get("top_1_class"), schema)
        == collapse(row["yolo_class"], schema)
    ]
    correct = sum(
        collapse(row["yolo_class"], schema) == collapse(row["human_class"], schema)
        for row in accepted
    )
    yolo_correct = sum(
        collapse(row["yolo_class"], schema) == collapse(row["human_class"], schema)
        for row in eligible
    )
    qwen_correct = sum(
        collapse(row["qwen"].get("top_1_class"), schema) == collapse(row["human_class"], schema)
        for row in eligible
    )
    replacement_correct = sum(
        collapse(
            row["qwen"].get("top_1_class")
            if row["qwen"].get("decision") == "supported"
            else row["yolo_class"],
            schema,
        )
        == collapse(row["human_class"], schema)
        for row in eligible
    )
    corrected = sum(
        collapse(row["yolo_class"], schema) != collapse(row["human_class"], schema)
        and row["qwen"].get("decision") == "supported"
        and collapse(row["qwen"].get("top_1_class"), schema) == collapse(row["human_class"], schema)
        for row in eligible
    )
    damaged = sum(
        collapse(row["yolo_class"], schema) == collapse(row["human_class"], schema)
        and row["qwen"].get("decision") == "supported"
        and collapse(row["qwen"].get("top_1_class"), schema) != collapse(row["human_class"], schema)
        for row in eligible
    )
    same_count = sorted(eligible, key=lambda row: (-row["confidence"], row["id"]))[: len(accepted)]
    same_count_correct = sum(
        collapse(row["yolo_class"], schema) == collapse(row["human_class"], schema)
        for row in same_count
    )
    return {
        "eligible": len(eligible),
        "yolo_correct": yolo_correct,
        "yolo_accuracy": yolo_correct / len(eligible),
        "qwen_top1": {
            "correct": qwen_correct,
            "accuracy": qwen_correct / len(eligible),
        },
        "qwen_supported_replacement": {
            "correct": replacement_correct,
            "accuracy": replacement_correct / len(eligible),
            "corrected": corrected,
            "damaged": damaged,
            "net_gain_over_yolo": replacement_correct - yolo_correct,
        },
        "conservative_confirmation": {
            "accepted": len(accepted),
            "correct": correct,
            "precision": correct / len(accepted),
            "coverage": len(accepted) / len(eligible),
        },
        "yolo_same_accept_count": {
            "accepted": len(same_count),
            "correct": same_count_correct,
            "precision": same_count_correct / len(same_count),
        },
        "confirmation_minus_same_count_yolo": {
            "net_correct": correct - same_count_correct,
            "precision_points": 100 * (correct - same_count_correct) / len(accepted),
        },
    }


def main() -> None:
    result_path = OUT / "result.json"
    if result_path.exists():
        raise FileExistsError(f"Result already exists; refusing overwrite: {result_path}")
    manifest = load(SOURCE / "manifest.json")
    source_result = load(SOURCE / "result.json")
    medium = load(MEDIUM)
    items = manifest["items"]
    images = manifest["images"]
    total_gt = sum(len(image["gt_classes"]) for image in images)
    schemas = {}
    for schema in ("waste11", "mineral10"):
        schemas[schema] = {
            "full_validation": selective_metrics(items, images, total_gt, schema),
            "human_reviewed_medium_common": reviewed_subset(medium["rows"], schema, strict_mask=False),
            "human_reviewed_medium_strict_mask": reviewed_subset(medium["rows"], schema, strict_mask=True),
        }

    output = {
        "status": "offline taxonomy-collapse diagnostic; no inference or API calls",
        "split": "val",
        "images": len(images),
        "actionable_gt": total_gt,
        "frozen_candidate_count": len(items),
        "thresholds": {"tp": TP, "tr": TR, "ta": TA},
        "source_manifest": str(SOURCE / "manifest.json"),
        "source_result": str(SOURCE / "result.json"),
        "source_development_operating_point": source_result["development_operating_point"],
        "mapping": {"brick": "mineral_aggregate", "concrete": "mineral_aggregate"},
        "schemas": schemas,
        "interpretation": {
            "valid_claim": "Effect of collapsing brick/concrete semantics on the frozen validation replay.",
            "invalid_claim": "Performance of a newly trained mineral10 detector or independent test performance.",
        },
    }
    OUT.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
