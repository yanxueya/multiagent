"""Offline shape-aware size eligibility + confirmation-only Qwen diagnostic.

Reuses the frozen 700-candidate model-C sample and existing Qwen responses.
No API calls, training, relabeling, or production configuration changes.
"""
from __future__ import annotations

import json
import math
import argparse
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/waste10_full_C_vlm_probability_recalibration_20260923"
CACHE = ROOT / "artifacts/waste10_full_C_validation_thresholds_20260923/public_cache.json"
OUT = ROOT / "artifacts/model_c_shape_aware_confirmation_gate_20260923"
TR, TA = 0.30, 0.80


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def polygon_area(points) -> float:
    if len(points) < 3:
        return 0.0
    return abs(sum(
        points[i][0] * points[(i + 1) % len(points)][1]
        - points[(i + 1) % len(points)][0] * points[i][1]
        for i in range(len(points))
    )) / 2


def geometry(shape, prediction):
    scale = 640 / max(shape)
    x1, y1, x2, y2 = map(float, prediction["bbox_xyxy"])
    width, height = (x2 - x1) * scale, (y2 - y1) * scale
    short_side, long_side = min(width, height), max(width, height)
    aspect = long_side / max(short_side, 1e-9)
    area = polygon_area(prediction["mask_polygon"]) * scale * scale
    compact = short_side >= 64
    elongated = short_side < 64 and aspect >= 3 and long_side >= 128 and area >= 1024
    return {"short_side_at_640": short_side, "long_side_at_640": long_side,
            "aspect_ratio": aspect, "mask_area_at_640": area,
            "compact64": compact, "elongated_exception": elongated,
            "shape_eligible": compact or elongated}


def rematch(records, chosen_ids, item_lookup, cutoff=0.5):
    """Confidence-first, class-agnostic one-to-one rematch for one accepted set."""
    matched = correct = 0
    details = []
    ids_by_image = defaultdict(set)
    for identifier in chosen_ids:
        ids_by_image[item_lookup[identifier]["image"]].add(identifier)
    for record in records:
        image_ids = ids_by_image.get(record["image"], set())
        if not image_ids:
            continue
        predictions = record["predictions"]
        candidates = []
        for pred_index, pred in enumerate(predictions):
            key = (record["image"], int(pred["candidate"]))
            identifier = next((i for i in image_ids if (item_lookup[i]["image"], int(item_lookup[i]["candidate"])) == key), None)
            if identifier:
                candidates.append((identifier, pred_index, pred))
        used_gt = set()
        for identifier, pred_index, pred in sorted(candidates, key=lambda value: -float(value[2]["confidence"])):
            overlaps = [(float(record["mask_iou"][g][pred_index]), g) for g in range(len(record["gt_classes"]))]
            assignment = next(((iou, g) for iou, g in sorted(overlaps, reverse=True)
                               if iou >= cutoff and g not in used_gt), None)
            gt_class = None
            is_correct = False
            if assignment:
                iou, gt_index = assignment
                used_gt.add(gt_index); matched += 1
                gt_class = item_lookup[identifier]["classes"][str(record["gt_classes"][gt_index])]
                is_correct = pred["class"] == gt_class
                correct += int(is_correct)
            details.append({"id": identifier, "matched": assignment is not None,
                            "gt_class": gt_class, "correct": is_correct})
    return {"accepted": len(chosen_ids), "matched": matched, "correct": correct,
            "incorrect_or_unmatched": len(chosen_ids) - correct,
            "precision": correct / len(chosen_ids) if chosen_ids else None,
            "details": details}


def semantic_metrics(rows, eligibility):
    evaluable = [r for r in rows if r[eligibility] and r["unique_match"] and r["qwen_valid"]]
    correct = [r for r in evaluable if r["yolo_correct_unique"]]
    errors = [r for r in evaluable if not r["yolo_correct_unique"]]
    accepted = [r for r in evaluable if r["qwen_accepts"]]
    return {"evaluable": len(evaluable), "yolo_correct": len(correct), "yolo_errors": len(errors),
            "qwen_accepts": len(accepted),
            "qwen_accepts_correct": sum(r["yolo_correct_unique"] for r in accepted),
            "accept_precision": (sum(r["yolo_correct_unique"] for r in accepted) / len(accepted)) if accepted else None,
            "correct_retained": sum(r["qwen_accepts"] for r in correct),
            "correct_retention_rate": (sum(r["qwen_accepts"] for r in correct) / len(correct)) if correct else None,
            "errors_rejected": sum(not r["qwen_accepts"] for r in errors),
            "error_rejection_rate": (sum(not r["qwen_accepts"] for r in errors) / len(errors)) if errors else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    result_path = OUT / "result.json"
    if result_path.exists() and not args.overwrite:
        raise FileExistsError(f"Refusing overwrite: {result_path}; pass --overwrite to recompute the same deterministic analysis")
    OUT.mkdir(exist_ok=True)
    source = load(ART / "localized_vlm_sample_diagnostic.json")
    cache = load(CACHE)
    predictions = {(record["image"], int(pred["candidate"])): (record, pred)
                   for record in cache["records"] for pred in record["predictions"]}
    rows = []
    for original in source["items"]:
        record, pred = predictions[(original["image"], int(original["candidate"]))]
        rows.append({**original, **geometry(record["shape"], pred), "classes": cache["classes"]})
    lookup = {r["id"]: r for r in rows}

    medium = [r for r in rows if TR <= r["confidence"] < TA]
    high = [r for r in rows if r["confidence"] >= TA]
    policies = {}
    for name, eligibility in (("compact64", "compact64"), ("shape_aware", "shape_eligible")):
        medium_eligible = [r for r in medium if r[eligibility]]
        high_eligible = [r for r in high if r[eligibility]]
        accepted_medium = [r["id"] for r in medium_eligible if r["qwen_accepts"]]
        accepted_pipeline = accepted_medium + [r["id"] for r in high_eligible]
        candidate_pool = medium_eligible + high_eligible
        same_count = [r["id"] for r in sorted(candidate_pool, key=lambda r: -r["confidence"])[:len(accepted_pipeline)]]
        same_count_by_band = [r["id"] for r in high_eligible]
        same_count_by_source_band = [r["id"] for r in high_eligible]
        for band in sorted({r["confidence_band"] for r in medium_eligible}):
            pool = [r for r in medium_eligible if r["confidence_band"] == band]
            count = sum(r["qwen_accepts"] for r in pool)
            same_count_by_band.extend(r["id"] for r in sorted(pool, key=lambda r: -r["confidence"])[:count])
        for source_band in sorted({(r["source_group"], r["confidence_band"]) for r in medium_eligible}):
            pool = [r for r in medium_eligible if (r["source_group"], r["confidence_band"]) == source_band]
            count = sum(r["qwen_accepts"] for r in pool)
            same_count_by_source_band.extend(r["id"] for r in sorted(pool, key=lambda r: -r["confidence"])[:count])
        pipeline_eval = rematch(cache["records"], set(accepted_pipeline), lookup)
        baseline_eval = rematch(cache["records"], set(same_count), lookup)
        band_eval = rematch(cache["records"], set(same_count_by_band), lookup)
        source_band_eval = rematch(cache["records"], set(same_count_by_source_band), lookup)
        source_breakdown = {}
        for source_name in sorted({r["source_group"] for r in candidate_pool}):
            accepted_source = {identifier for identifier in accepted_pipeline if lookup[identifier]["source_group"] == source_name}
            baseline_source = {identifier for identifier in same_count_by_source_band if lookup[identifier]["source_group"] == source_name}
            source_records = [r for r in cache["records"] if r["image"] in
                              {lookup[i]["image"] for i in accepted_source | baseline_source}]
            source_pipeline = rematch(source_records, accepted_source, lookup)
            source_baseline = rematch(source_records, baseline_source, lookup)
            source_breakdown[source_name] = {
                "pipeline_accepted": source_pipeline["accepted"], "pipeline_correct": source_pipeline["correct"],
                "source_band_yolo_accepted": source_baseline["accepted"], "source_band_yolo_correct": source_baseline["correct"],
                "correct_difference": source_pipeline["correct"] - source_baseline["correct"],
            }
        for value in (pipeline_eval, baseline_eval, band_eval, source_band_eval):
            value.pop("details")
        policies[name] = {
            "eligibility_counts": {"medium": len(medium_eligible), "high": len(high_eligible),
                                   "elongated_exception_medium": sum(r["elongated_exception"] for r in medium_eligible),
                                   "elongated_exception_high": sum(r["elongated_exception"] for r in high_eligible)},
            "medium_semantic_fixed_match": semantic_metrics(medium, eligibility),
            "pipeline_policy_specific_rematch": pipeline_eval,
            "same_count_yolo_policy_specific_rematch": baseline_eval,
            "same_count_correct_difference": pipeline_eval["correct"] - baseline_eval["correct"],
            "same_count_yolo_within_confidence_band": band_eval,
            "band_controlled_correct_difference": pipeline_eval["correct"] - band_eval["correct"],
            "same_count_yolo_within_source_and_band": source_band_eval,
            "source_band_controlled_correct_difference": pipeline_eval["correct"] - source_band_eval["correct"],
            "source_band_controlled_breakdown": source_breakdown,
        }

    elongated = [r for r in rows if r["elongated_exception"]]
    result = {
        "status": "offline mechanism diagnostic on an equal-per-confidence-band sample; not a population estimate or frozen threshold result",
        "protocol": {
            "tr": TR, "ta": TA, "tp": "not evaluated because sample begins at 0.30",
            "confirmation_rule": "Qwen accepted only when decision=supported and Top-1 equals YOLO; Qwen never changes class",
            "shape_rule": "short_side@640>=64 OR (aspect>=3 AND long_side@640>=128 AND predicted_mask_area@640>=1024)",
            "small_candidate_handling": "no VLM and no automatic action in this diagnostic; prediction remains recorded",
            "matching": "each accepted set rematched class-agnostically at mask IoU>=0.5, confidence-first one-to-one; class checked after match",
            "qwen_api_calls": 0,
        },
        "sample": {"all": len(rows), "medium_030_080": len(medium), "high_080_090": len(high),
                   "shape_eligible_all": sum(r["shape_eligible"] for r in rows),
                   "elongated_exceptions_all": len(elongated),
                   "elongated_exception_classes": dict(sorted(__import__("collections").Counter(r["yolo_class"] for r in elongated).items()))},
        "policies": policies,
        "limitations": [
            "The 700 candidates were sampled equally by confidence band, so raw combined rates do not estimate full-validation prevalence.",
            "Geometry thresholds are an interpretable provisional task scope, not optimized final constants.",
            "Two-dimensional pixel size is not physical graspability; no depth or gripper geometry is used.",
            "Predicted mask geometry can be wrong; the gate does not guarantee one physical object or adequate appearance.",
            "Existing Qwen responses use the prior double-image protocol; no new calls were made.",
        ],
        "items": [{k: r[k] for k in ("id", "image", "candidate", "confidence_band", "yolo_class", "confidence",
                                             "short_side_at_640", "long_side_at_640", "aspect_ratio", "mask_area_at_640",
                                             "compact64", "elongated_exception", "shape_eligible", "qwen_valid", "qwen_accepts",
                                             "unique_match", "yolo_correct_unique")} for r in rows],
    }
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "items"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
