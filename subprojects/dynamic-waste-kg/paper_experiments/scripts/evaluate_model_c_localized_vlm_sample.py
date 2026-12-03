"""Offline localization-conditioned YOLO/Qwen analysis for the 700-item sample.

Reuses cached predictions, mask IoUs, and Qwen responses. No API calls are made.
The geometric match is class-agnostic so class errors remain visible.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/waste10_full_C_vlm_probability_recalibration_20260923"
CACHE = ROOT / "artifacts/waste10_full_C_validation_thresholds_20260923/public_cache.json"
IOU_CUTOFF = 0.50
TP = 0.02


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def confidence_first_owner(iou: np.ndarray, predictions: list[dict], keep: list[int]):
    """Assign each GT once, visiting candidates from highest confidence down."""
    used_gt: set[int] = set()
    owner: dict[int, int] = {}
    for pred_index in sorted(keep, key=lambda i: (-float(predictions[i]["confidence"]), i)):
        overlaps = iou[:, pred_index] if iou.shape[0] else np.asarray([])
        for gt_index in np.argsort(-overlaps, kind="stable"):
            gt_index = int(gt_index)
            if overlaps[gt_index] < IOU_CUTOFF:
                break
            if gt_index not in used_gt:
                owner[pred_index] = gt_index
                used_gt.add(gt_index)
                break
    return owner


def summary(rows: list[dict], localized_field: str) -> dict:
    localized = [row for row in rows if row[localized_field]]
    valid = [row for row in localized if row["qwen_valid"]]
    accepted = [row for row in localized if row["qwen_accepts"]]
    paired = [row for row in valid if row["qwen_top1"] is not None]
    return {
        "sample_candidates": len(rows),
        "localized_candidates": len(localized),
        "yolo_correct_localized": sum(row["yolo_correct"] for row in localized),
        "yolo_class_accuracy_localized": (
            sum(row["yolo_correct"] for row in localized) / len(localized) if localized else None
        ),
        "qwen_valid_localized": len(valid),
        "qwen_top1_matches_gt": sum(row["qwen_top1_correct"] for row in paired),
        "qwen_top1_accuracy_localized_valid": (
            sum(row["qwen_top1_correct"] for row in paired) / len(paired) if paired else None
        ),
        "qwen_and_yolo_both_correct": sum(row["yolo_correct"] and row["qwen_top1_correct"] for row in paired),
        "qwen_only_correct": sum((not row["yolo_correct"]) and row["qwen_top1_correct"] for row in paired),
        "yolo_only_correct": sum(row["yolo_correct"] and (not row["qwen_top1_correct"]) for row in paired),
        "both_wrong": sum((not row["yolo_correct"]) and (not row["qwen_top1_correct"]) for row in paired),
        "qwen_confirmation_accepts": len(accepted),
        "qwen_confirmation_accepted_correct": sum(row["yolo_correct"] for row in accepted),
        "qwen_confirmation_accept_precision": (
            sum(row["yolo_correct"] for row in accepted) / len(accepted) if accepted else None
        ),
        "localized_yolo_correct_retained_by_qwen": (
            sum(row["qwen_accepts"] and row["yolo_correct"] for row in localized)
            / sum(row["yolo_correct"] for row in localized)
            if any(row["yolo_correct"] for row in localized) else None
        ),
    }


def main() -> None:
    manifest = load(ART / "manifest.json")
    replay = load(ART / "qwen_replay_final/result.json")
    cache = load(CACHE)
    replay_by_id = {row["id"]: row for row in replay["items"]}
    classes = cache["classes"]
    by_candidate: dict[tuple[str, int], dict] = {}

    for record in cache["records"]:
        matrix = np.asarray(record["mask_iou"], dtype=float)
        predictions = record["predictions"]
        keep = [i for i, pred in enumerate(predictions) if float(pred["confidence"]) >= TP]
        unique_owner = confidence_first_owner(matrix, predictions, keep)
        for pred_index in keep:
            pred = predictions[pred_index]
            if matrix.shape[0]:
                gt_index = int(np.argmax(matrix[:, pred_index]))
                best_iou = float(matrix[gt_index, pred_index])
                best_gt_class = classes[str(record["gt_classes"][gt_index])]
            else:
                gt_index, best_iou, best_gt_class = None, 0.0, None
            unique_gt = unique_owner.get(pred_index)
            unique_gt_class = (
                classes[str(record["gt_classes"][unique_gt])] if unique_gt is not None else None
            )
            by_candidate[(record["image"], int(pred["candidate"]))] = {
                "best_mask_iou": best_iou,
                "any_gt_overlap": best_iou >= IOU_CUTOFF,
                "best_gt_class": best_gt_class,
                "unique_match": unique_gt is not None,
                "unique_gt_class": unique_gt_class,
                "yolo_class": pred["class"],
            }

    rows = []
    for item in manifest["items"]:
        geo = by_candidate[(item["image"], int(item["candidate"]))]
        evidence = replay_by_id[item["id"]].get("vlm_evidence") or {}
        qwen_top1 = evidence.get("top_1_class")
        qwen_accept = evidence.get("decision") == "supported" and qwen_top1 == item["yolo_class"]
        rows.append({
            **item,
            **geo,
            "qwen_valid": bool(evidence),
            "qwen_top1": qwen_top1,
            "qwen_decision": evidence.get("decision"),
            "qwen_accepts": qwen_accept,
            "yolo_correct": geo["any_gt_overlap"] and item["yolo_class"] == geo["best_gt_class"],
            "qwen_top1_correct": geo["any_gt_overlap"] and qwen_top1 == geo["best_gt_class"],
            "yolo_correct_unique": geo["unique_match"] and item["yolo_class"] == geo["unique_gt_class"],
            "qwen_top1_correct_unique": geo["unique_match"] and qwen_top1 == geo["unique_gt_class"],
        })

    by_band = []
    for stratum in manifest["selection"]["strata"]:
        band = [row for row in rows if row["confidence_band"] == stratum["stratum"]]
        any_summary = summary(band, "any_gt_overlap")
        unique_summary = summary(
            [
                {
                    **row,
                    "yolo_correct": row["yolo_correct_unique"],
                    "qwen_top1_correct": row["qwen_top1_correct_unique"],
                    "any_gt_overlap": row["unique_match"],
                }
                for row in band
            ],
            "any_gt_overlap",
        )
        by_band.append({
            "stratum": stratum["stratum"],
            "population_candidates": stratum["population_candidates"],
            "sample_candidates": len(band),
            "any_pair_iou_ge_0_5": sum(row["any_gt_overlap"] for row in band),
            "unique_confidence_first_matches": sum(row["unique_match"] for row in band),
            "yolo_correct_given_any_pair": sum(row["yolo_correct"] for row in band if row["any_gt_overlap"]),
            "qwen_top1_correct_given_any_pair_valid": sum(row["qwen_top1_correct"] for row in band if row["any_gt_overlap"] and row["qwen_valid"]),
            "qwen_confirmation_accepts_given_any_pair": sum(row["qwen_accepts"] and row["any_gt_overlap"] for row in band),
            "qwen_confirmation_correct_accepts_given_any_pair": sum(row["qwen_accepts"] and row["yolo_correct"] for row in band if row["any_gt_overlap"]),
            "unique_match_summary": unique_summary,
        })

    result = {
        "status": "offline conditional diagnostic on already-called Qwen sample; not a deployment gate or final threshold result",
        "protocol": {
            "model": manifest["weights"],
            "weights_sha256": manifest["weights_sha256"],
            "sample_n": len(rows),
            "qwen_valid_responses": sum(row["qwen_valid"] for row in rows),
            "qwen_api_calls_this_analysis": 0,
            "gt_match": "class-agnostic predicted-mask vs GT-mask IoU>=0.5; any-pair semantic view plus confidence-first one-to-one deduplicated sensitivity view",
            "limitations": [
                "GT-based localization subset is available only for offline diagnosis and cannot gate inference-time VLM calls",
                "any-pair view can include duplicate predictions of one object; unique-match view depends on the documented confidence-first rule",
                "existing validation GT may contain omissions or class errors",
                "sample is stratified by confidence and must be post-stratified for population estimates",
            ],
        },
        "all_candidate_summary_any_pair": summary(rows, "any_gt_overlap"),
        "all_candidate_summary_unique_confidence_first": summary(
            [
                {
                    **row,
                    "any_gt_overlap": row["unique_match"],
                    "yolo_correct": row["yolo_correct_unique"],
                    "qwen_top1_correct": row["qwen_top1_correct_unique"],
                }
                for row in rows
            ],
            "any_gt_overlap",
        ),
        "by_confidence_stratum": by_band,
        "items": rows,
    }
    out = ART / "localized_vlm_sample_diagnostic.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "items"}, ensure_ascii=False, indent=2))
    print(f"\nWrote: {out}")


if __name__ == "__main__":
    main()
