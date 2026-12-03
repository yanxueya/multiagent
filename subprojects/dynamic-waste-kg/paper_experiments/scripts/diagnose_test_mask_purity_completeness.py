"""Offline mask-purity/completeness diagnosis for the frozen public test.

This analysis uses ground-truth masks and therefore cannot be used as an online
routing gate.  It keeps the frozen Tp/Tr/Ta and Qwen decisions unchanged.
"""

from __future__ import annotations

import csv
import importlib.util
import json
from pathlib import Path

import cv2
import numpy as np


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "artifacts/waste10_full_C_selective_qwen_independent_test_20260924"
CACHE_PATH = BASE / "public_test_cache.json"
MANIFEST_PATH = BASE / "frozen_qwen_sample/manifest.json"
REPLAY_PATH = BASE / "frozen_qwen_sample/qwen_replay/result.json"
OUT_JSON = BASE / "mask_purity_completeness_diagnostic.json"
OUT_CSV = BASE / "mask_purity_completeness_sample400.csv"
RASTER_SIZE = 320
TP, TR, TA = 0.02, 0.40, 0.80
DESCRIPTIVE_CUT = 0.75


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_preparation_module():
    path = ROOT / "paper_experiments/scripts/prepare_frozen_public_test_qwen_sample.py"
    spec = importlib.util.spec_from_file_location("frozen_test_preparation", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def rasterize(points, width: int, height: int) -> np.ndarray:
    mask = np.zeros((RASTER_SIZE, RASTER_SIZE), dtype=np.uint8)
    if len(points) >= 3:
        scaled = np.asarray(
            [[
                (
                    round(float(x) / width * (RASTER_SIZE - 1)),
                    round(float(y) / height * (RASTER_SIZE - 1)),
                )
                for x, y in points
            ]],
            dtype=np.int32,
        )
        cv2.fillPoly(mask, scaled, 1)
    return mask.astype(bool)


def ratio(numerator: float, denominator: float):
    return numerator / denominator if denominator else None


def quantiles(values: list[float]):
    if not values:
        return None
    q = np.quantile(np.asarray(values, dtype=float), [0.05, 0.25, 0.50, 0.75, 0.95])
    return {name: float(value) for name, value in zip(("p05", "p25", "median", "p75", "p95"), q)}


def summarize(rows: list[dict]) -> dict:
    matched = [row for row in rows if row["localization_valid"]]
    unmatched = [row for row in rows if not row["localization_valid"]]
    return {
        "candidates": len(rows),
        "matched": len(matched),
        "unmatched": len(unmatched),
        "purity_quantiles_matched": quantiles([row["purity"] for row in matched]),
        "completeness_quantiles_matched": quantiles(
            [row["completeness"] for row in matched]
        ),
        "iou_quantiles_matched": quantiles([row["reference_iou"] for row in matched]),
        "other_gt_overlap_fraction_quantiles_matched": quantiles(
            [row["other_gt_overlap_fraction"] for row in matched]
        ),
        "descriptive_quadrants_at_0_75": {
            "high_purity_high_completeness": sum(
                row["purity"] >= DESCRIPTIVE_CUT
                and row["completeness"] >= DESCRIPTIVE_CUT
                for row in matched
            ),
            "high_purity_low_completeness": sum(
                row["purity"] >= DESCRIPTIVE_CUT
                and row["completeness"] < DESCRIPTIVE_CUT
                for row in matched
            ),
            "low_purity_high_completeness": sum(
                row["purity"] < DESCRIPTIVE_CUT
                and row["completeness"] >= DESCRIPTIVE_CUT
                for row in matched
            ),
            "low_purity_low_completeness": sum(
                row["purity"] < DESCRIPTIVE_CUT
                and row["completeness"] < DESCRIPTIVE_CUT
                for row in matched
            ),
        },
        "unmatched_reasons": {
            reason: sum(row["unmatched_reason"] == reason for row in unmatched)
            for reason in ("duplicate_eligible", "weak_overlap", "no_overlap")
        },
    }


def main() -> None:
    cache = load(CACHE_PATH)
    manifest = load(MANIFEST_PATH)
    replay = load(REPLAY_PATH)
    preparation = load_preparation_module()
    population = preparation.inventory(cache)
    population_by_key = {
        (row["image"], row["candidate"]): row for row in population
    }
    replay_by_id = {row["id"]: row for row in replay["items"]}
    sample_by_key = {
        (item["image"], item["candidate"]): {
            "id": item["id"],
            "accepted": replay_by_id[item["id"]]["status"] == "accepted",
            "response_valid": replay_by_id[item["id"]]["vlm_response_valid"],
            "yolo_correct": item["yolo_correct"],
        }
        for item in manifest["items"]
    }

    dataset = Path(cache["dataset"])
    gt_cache = np.load(dataset / "labels/test.cache", allow_pickle=True).item()
    gt_by_name = {Path(item["im_file"]).name: item for item in gt_cache["labels"]}
    diagnostics = []

    for record in cache["records"]:
        medium_indices = [
            index
            for index, prediction in enumerate(record["predictions"])
            if TR <= float(prediction["confidence"]) < TA
        ]
        if not medium_indices:
            continue
        height, width = record["shape"]
        cached_gt = gt_by_name[record["image"]]
        gt_masks = [
            rasterize((np.asarray(segment) * [width, height]).tolist(), width, height)
            for segment in cached_gt["segments"]
        ]
        gt_union = (
            np.logical_or.reduce(gt_masks)
            if gt_masks
            else np.zeros((RASTER_SIZE, RASTER_SIZE), dtype=bool)
        )
        matrix = np.asarray(record["mask_iou"], dtype=float)

        for pred_index in medium_indices:
            prediction = record["predictions"][pred_index]
            key = (record["image"], prediction["candidate"])
            population_row = population_by_key[key]
            matched_gt_index = population_row["gt_index"]
            if matched_gt_index is not None:
                reference_gt_index = int(matched_gt_index)
                unmatched_reason = None
            elif len(gt_masks):
                best_gt_index = int(np.argmax(matrix[:, pred_index]))
                best_iou = float(matrix[best_gt_index, pred_index])
                if best_iou >= 0.5:
                    reference_gt_index = best_gt_index
                    unmatched_reason = "duplicate_eligible"
                elif best_iou > 0:
                    reference_gt_index = best_gt_index
                    unmatched_reason = "weak_overlap"
                else:
                    reference_gt_index = None
                    unmatched_reason = "no_overlap"
            else:
                reference_gt_index = None
                unmatched_reason = "no_overlap"

            pred_mask = rasterize(prediction["mask_polygon"], width, height)
            pred_area = int(pred_mask.sum())
            if reference_gt_index is None:
                gt_area = intersection = 0
                purity = completeness = reference_iou = 0.0
                other_overlap = int(np.logical_and(pred_mask, gt_union).sum())
                reference_gt_class = None
            else:
                gt_mask = gt_masks[reference_gt_index]
                reference_gt_class = cache["classes"][
                    str(record["gt_classes"][reference_gt_index])
                ]
                gt_area = int(gt_mask.sum())
                intersection = int(np.logical_and(pred_mask, gt_mask).sum())
                union = int(np.logical_or(pred_mask, gt_mask).sum())
                purity = ratio(intersection, pred_area) or 0.0
                completeness = ratio(intersection, gt_area) or 0.0
                reference_iou = ratio(intersection, union) or 0.0
                other_masks = [
                    mask for index, mask in enumerate(gt_masks) if index != reference_gt_index
                ]
                other_union = (
                    np.logical_or.reduce(other_masks)
                    if other_masks
                    else np.zeros_like(pred_mask)
                )
                other_overlap = int(np.logical_and(pred_mask, other_union).sum())

            stored_best_iou = (
                float(matrix[:, pred_index].max()) if len(gt_masks) else 0.0
            )
            if matched_gt_index is not None and abs(reference_iou - float(matrix[reference_gt_index, pred_index])) > 1e-5:
                raise ValueError(f"Raster IoU drift for {key}")
            sample = sample_by_key.get(key)
            diagnostics.append(
                {
                    "image": record["image"],
                    "candidate": prediction["candidate"],
                    "confidence": float(prediction["confidence"]),
                    "confidence_band": f"{int(float(prediction['confidence']) * 10) / 10:.2f}-{int(float(prediction['confidence']) * 10) / 10 + 0.1:.2f}",
                    "yolo_class": prediction["class"],
                    "reference_gt_class": reference_gt_class,
                    "reference_class_correct": (
                        reference_gt_class is not None
                        and prediction["class"] == reference_gt_class
                    ),
                    "localization_valid": matched_gt_index is not None,
                    "matched_gt_index": matched_gt_index,
                    "reference_gt_index": reference_gt_index,
                    "stored_best_iou": stored_best_iou,
                    "reference_iou": reference_iou,
                    "purity": purity,
                    "completeness": completeness,
                    "other_gt_overlap_fraction": ratio(other_overlap, pred_area) or 0.0,
                    "pred_area_320": pred_area,
                    "gt_area_320": gt_area,
                    "intersection_320": intersection,
                    "unmatched_reason": unmatched_reason,
                    "sample_id": None if sample is None else sample["id"],
                    "qwen_accepted": None if sample is None else sample["accepted"],
                    "qwen_response_valid": None if sample is None else sample["response_valid"],
                    "yolo_correct": population_row["yolo_correct"],
                }
            )

    if len(diagnostics) != manifest["population_branch_counts"]["vlm_review_tr_to_ta"]:
        raise ValueError("Medium candidate count mismatch")
    sample_rows = [row for row in diagnostics if row["sample_id"] is not None]
    if len(sample_rows) != len(manifest["items"]):
        raise ValueError("Sample diagnostic count mismatch")

    accepted = [row for row in sample_rows if row["qwen_accepted"]]
    accepted_matched = [row for row in accepted if row["localization_valid"]]
    accepted_unmatched = [row for row in accepted if not row["localization_valid"]]
    clean_accepted = [
        row
        for row in accepted_matched
        if row["purity"] >= DESCRIPTIVE_CUT
        and row["completeness"] >= DESCRIPTIVE_CUT
    ]
    result = {
        "status": "offline GT-based geometry diagnostic; does not alter the three-threshold pipeline",
        "definitions": {
            "purity": "intersection(prediction, matched/reference GT) / prediction area",
            "completeness": "intersection(prediction, matched/reference GT) / GT area",
            "other_gt_overlap_fraction": "prediction overlap with union of all non-reference GT masks / prediction area",
            "localization_valid": "class-agnostic one-to-one mask IoU>=0.5 under the frozen Tp population matching",
            "duplicate_eligible": "unmatched candidate whose best GT IoU is still >=0.5; another candidate owns the one-to-one match",
            "weak_overlap": "unmatched candidate with 0<best GT IoU<0.5",
            "descriptive_cut_0_75": "reporting quadrant only, not an online threshold and not used for routing",
        },
        "population_medium_4108": summarize(diagnostics),
        "sample_400": summarize(sample_rows),
        "sample_qwen_accepted_207": summarize(accepted),
        "sample_qwen_accepted_matched": summarize(accepted_matched),
        "sample_qwen_accepted_unmatched": summarize(accepted_unmatched),
        "accepted_unmatched_breakdown": {
            reason: sum(row["unmatched_reason"] == reason for row in accepted_unmatched)
            for reason in ("duplicate_eligible", "weak_overlap", "no_overlap")
        },
        "accepted_unmatched_reference_class_diagnostic": {
            reason: {
                "candidates": len(reason_rows),
                "yolo_class_matches_best_gt": sum(
                    row["reference_class_correct"] for row in reason_rows
                ),
                "reference_class_agreement": ratio(
                    sum(row["reference_class_correct"] for row in reason_rows),
                    len(reason_rows),
                ),
            }
            for reason in ("duplicate_eligible", "weak_overlap", "no_overlap")
            for reason_rows in [
                [row for row in accepted_unmatched if row["unmatched_reason"] == reason]
            ]
        },
        "accepted_matched_class_results": {
            "accepted_matched": len(accepted_matched),
            "class_correct": sum(row["yolo_correct"] for row in accepted_matched),
            "class_wrong": sum(not row["yolo_correct"] for row in accepted_matched),
            "class_accuracy": ratio(
                sum(row["yolo_correct"] for row in accepted_matched),
                len(accepted_matched),
            ),
        },
        "oracle_descriptive_subset_not_deployable": {
            "condition": "qwen accepted AND one-to-one matched AND purity>=0.75 AND completeness>=0.75",
            "candidates": len(clean_accepted),
            "class_correct": sum(row["yolo_correct"] for row in clean_accepted),
            "class_accuracy": ratio(
                sum(row["yolo_correct"] for row in clean_accepted), len(clean_accepted)
            ),
            "warning": "uses GT-derived quantities and must not be presented as an online gate",
        },
        "interpretation_limits": [
            "Purity and completeness require GT and are unavailable during deployment.",
            "High purity/completeness do not prove visual clarity or physical graspability.",
            "The 0.75 quadrant is descriptive only and was chosen after no outcome optimization.",
            "A duplicate-eligible candidate can have good geometry against one GT but is still a duplicate prediction in one-to-one evaluation.",
        ],
    }
    OUT_JSON.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    fieldnames = list(sample_rows[0].keys())
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(sample_rows)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
