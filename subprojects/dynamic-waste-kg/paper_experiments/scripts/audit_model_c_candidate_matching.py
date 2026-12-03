"""Audit how one-to-one mask matching changes model-C Qwen candidate labels.

This is an offline sensitivity audit. It does not call a VLM and does not select
production thresholds. The confidence-ranked greedy matching is a comparator,
not yet a substitute for the pinned evaluator used in the final study.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/waste10_full_C_vlm_probability_recalibration_20260923"
CACHE = ROOT / "artifacts/waste10_full_C_validation_thresholds_20260923/public_cache.json"
TP = 0.02
IOU = 0.50
SEED = 4262026
BOOTSTRAPS = 2000


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def max_cardinality(matrix: np.ndarray):
    owners: dict[int, int] = {}

    def visit(gt: int, seen: set[int]) -> bool:
        for pred in np.argsort(-matrix[gt], kind="stable"):
            pred = int(pred)
            if matrix[gt, pred] < IOU or pred in seen:
                continue
            seen.add(pred)
            if pred not in owners or visit(owners[pred], seen):
                owners[pred] = gt
                return True
        return False

    for gt in range(matrix.shape[0]):
        visit(gt, set())
    return {pred: gt for pred, gt in owners.items()}


def confidence_first(matrix: np.ndarray, predictions: list[dict], keep: list[int]):
    used_gt: set[int] = set()
    owner: dict[int, int] = {}
    for pred in sorted(keep, key=lambda i: (-float(predictions[i]["confidence"]), i)):
        overlaps = matrix[:, pred] if matrix.shape[0] else np.asarray([])
        for gt in np.argsort(-overlaps, kind="stable"):
            gt = int(gt)
            if overlaps[gt] < IOU:
                break
            if gt not in used_gt:
                owner[pred] = gt
                used_gt.add(gt)
                break
    return owner


def main() -> None:
    manifest = load(ART / "manifest.json")
    replay = load(ART / "qwen_replay_final/result.json")
    cache = load(CACHE)
    replay_by_id = {row["id"]: row for row in replay["items"]}
    classes = cache["classes"]
    old: dict[tuple[str, int], dict] = {}
    ranked: dict[tuple[str, int], dict] = {}

    for record in cache["records"]:
        matrix = np.asarray(record["mask_iou"], dtype=float)
        predictions = record["predictions"]
        keep = [i for i, p in enumerate(predictions) if float(p["confidence"]) >= TP]
        sub = matrix[:, keep] if matrix.size and keep else np.zeros((len(record["gt_classes"]), len(keep)))
        max_owner_sub = max_cardinality(sub) if sub.size else {}
        max_owner = {keep[p]: gt for p, gt in max_owner_sub.items()}
        rank_owner = confidence_first(matrix, predictions, keep)

        for pred_index in keep:
            pred = predictions[pred_index]
            key = (record["image"], int(pred["candidate"]))
            best_iou = float(matrix[:, pred_index].max()) if matrix.shape[0] else 0.0
            for mapping, target in ((max_owner, old), (rank_owner, ranked)):
                gt_index = mapping.get(pred_index)
                gt_class = classes[str(record["gt_classes"][gt_index])] if gt_index is not None else None
                target[key] = {
                    "matched": gt_index is not None,
                    "correct": gt_index is not None and pred["class"] == gt_class,
                    "confidence": float(pred["confidence"]),
                    "best_mask_iou": best_iou,
                }

    rows = []
    for item in manifest["items"]:
        key = (item["image"], int(item["candidate"]))
        evidence = replay_by_id[item["id"]].get("vlm_evidence") or {}
        rows.append({
            **item,
            "old_correct": old[key]["correct"],
            "ranked_correct": ranked[key]["correct"],
            "ranked_matched": ranked[key]["matched"],
            "best_mask_iou": ranked[key]["best_mask_iou"],
            "qwen_valid": bool(evidence),
            "qwen_top1": evidence.get("top_1_class"),
            "qwen_decision": evidence.get("decision"),
            "qwen_accepts": evidence.get("decision") == "supported" and evidence.get("top_1_class") == item["yolo_class"],
        })

    changes = [row for row in rows if row["old_correct"] != row["ranked_correct"]]
    sample_summary = {
        "n": len(rows),
        "old_max_cardinality_correct": sum(row["old_correct"] for row in rows),
        "confidence_first_correct": sum(row["ranked_correct"] for row in rows),
        "correctness_labels_changed": len(changes),
        "old_wrong_to_confidence_first_correct": sum(not row["old_correct"] and row["ranked_correct"] for row in changes),
        "old_correct_to_confidence_first_wrong": sum(row["old_correct"] and not row["ranked_correct"] for row in changes),
        "manifest_match_flag_disagrees_with_confidence_first": sum(row["localization_valid"] != row["ranked_matched"] for row in rows),
    }

    strata = []
    for band in manifest["selection"]["strata"]:
        group = [row for row in rows if row["confidence_band"] == band["stratum"]]
        localized = [row for row in group if row["ranked_matched"]]
        accepted = [row for row in group if row["qwen_accepts"]]
        strata.append({
            "stratum": band["stratum"],
            "sample_n": len(group),
            "confidence_first_localized_n": len(localized),
            "yolo_correct_n": sum(row["ranked_correct"] for row in group),
            "qwen_accept_n": len(accepted),
            "qwen_accept_correct_n": sum(row["ranked_correct"] for row in accepted),
        })

    groups = {}
    for row in rows:
        if row["confidence_band"] not in groups:
            groups[row["confidence_band"]] = {}
        groups[row["confidence_band"]].setdefault(row["image"], []).append(row)

    population = [
        {"image": image, **value}
        for (image, _candidate), value in ranked.items()
    ]
    ranked_population = sorted(population, key=lambda row: row["confidence"], reverse=True)
    cumulative_correct = np.r_[0, np.cumsum([row["correct"] for row in ranked_population])]
    rng = np.random.default_rng(SEED)
    policy_sensitivity = []
    for tr in (0.30, 0.40, 0.50, 0.60, 0.70, 0.80):
        for ta in (0.85, 0.90):
            direct = [row for row in population if row["confidence"] >= ta]
            selected = [row for row in rows if tr <= row["confidence"] < ta]
            accepted = [row for row in selected if row["qwen_accepts"]]
            expanded_accept = sum(row["expansion_weight"] for row in accepted)
            expanded_correct = sum(row["expansion_weight"] for row in accepted if row["ranked_correct"])
            k = len(direct) + expanded_accept
            correct = sum(row["correct"] for row in direct) + expanded_correct
            baseline = int(cumulative_correct[round(k)])
            by_band = {}
            for row in selected:
                by_band.setdefault(row["confidence_band"], {}).setdefault(row["image"], []).append(row)
            delta_boot, precision_boot = [], []
            for _ in range(BOOTSTRAPS):
                boot_accept = boot_correct = 0.0
                for images in by_band.values():
                    image_groups = list(images.values())
                    draws = rng.integers(0, len(image_groups), size=len(image_groups))
                    for draw in draws:
                        for row in image_groups[int(draw)]:
                            if row["qwen_accepts"]:
                                boot_accept += row["expansion_weight"]
                                if row["ranked_correct"]:
                                    boot_correct += row["expansion_weight"]
                boot_k = len(direct) + boot_accept
                boot_tp = sum(row["correct"] for row in direct) + boot_correct
                delta_boot.append(boot_tp - int(cumulative_correct[round(boot_k)]))
                precision_boot.append(boot_tp / boot_k if boot_k else float("nan"))
            policy_sensitivity.append({
                "tr": tr,
                "ta": ta,
                "qwen_calls_population": sum(tr <= row["confidence"] < ta for row in population),
                "estimated_auto_accepts": k,
                "estimated_precision": correct / k,
                "delta_tp_at_k": correct - baseline,
                "delta_tp_at_k_image_bootstrap_95": np.quantile(delta_boot, [0.025, 0.975]).tolist(),
                "precision_image_bootstrap_95": np.quantile(precision_boot, [0.025, 0.975]).tolist(),
                "evaluation_note": "diagnostic sensitivity only; matching is fixed on all c>=Tp predictions and not recomputed on each policy output set",
            })

    unmatched = [row for row in rows if not row["ranked_matched"]]
    result = {
        "status": "offline matching sensitivity; not a final threshold result",
        "matching": {
            "primary_prior": "maximum-cardinality IoU>=0.5 matching over predictions c>=Tp; ties can select lower-confidence duplicates",
            "sensitivity": "confidence-descending greedy one-to-one IoU>=0.5 matching over predictions c>=Tp",
            "threshold_floor": TP,
            "mask_iou_cutoff": IOU,
            "candidate_correctness_change": {
                "population_old_correct": sum(row["correct"] for row in old.values()),
                "population_confidence_first_correct": sum(row["correct"] for row in ranked.values()),
                "population_rows_changed": sum(old[key]["correct"] != ranked[key]["correct"] for key in old),
                "population_old_wrong_to_new_correct": sum(not old[key]["correct"] and ranked[key]["correct"] for key in old if old[key]["correct"] != ranked[key]["correct"]),
                "population_old_correct_to_new_wrong": sum(old[key]["correct"] and not ranked[key]["correct"] for key in old if old[key]["correct"] != ranked[key]["correct"]),
            },
        },
        "sample": sample_summary,
        "qwen_confirmation_decomposition_confidence_first": {
            "all_n": len(rows),
            "all_qwen_accepts": sum(row["qwen_accepts"] for row in rows),
            "all_qwen_accept_correct": sum(row["qwen_accepts"] and row["ranked_correct"] for row in rows),
            "localized_n": sum(row["ranked_matched"] for row in rows),
            "localized_yolo_correct": sum(row["ranked_correct"] for row in rows),
            "localized_qwen_accepts": sum(row["qwen_accepts"] and row["ranked_matched"] for row in rows),
            "localized_qwen_accept_correct": sum(row["qwen_accepts"] and row["ranked_correct"] for row in rows),
            "unmatched_n": len(unmatched),
            "unmatched_qwen_accepts": sum(row["qwen_accepts"] for row in unmatched),
            "unmatched_best_iou_ge_0_5": sum(row["best_mask_iou"] >= 0.5 for row in unmatched),
            "unmatched_best_iou_0_1_to_0_5": sum(0.1 <= row["best_mask_iou"] < 0.5 for row in unmatched),
            "unmatched_best_iou_lt_0_1": sum(row["best_mask_iou"] < 0.1 for row in unmatched),
        },
        "strata": strata,
        "policy_sensitivity": policy_sensitivity,
        "roi_construction": "full image marked with predicted mask polygon; second image is bbox crop expanded 30 percent, resized to at least 512 pixels on the longest side; the mask is not used to cut out/isolate the target pixels",
    }
    out = ART / "candidate_matching_roi_audit.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"\nWrote: {out}")


if __name__ == "__main__":
    main()
