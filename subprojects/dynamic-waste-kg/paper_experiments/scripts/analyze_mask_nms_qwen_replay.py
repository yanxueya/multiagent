"""Replay the frozen Qwen sample after a validation-selected mask-NMS rule.

The script makes no API calls and does not regenerate crops.  It applies the
same class-agnostic mask NMS to the full frozen test cache, recomputes a fixed
one-to-one GT assignment on the surviving Tp population, then filters the
existing probability sample and estimates stratum means among NMS survivors.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path

import numpy as np

from analyze_class_agnostic_mask_nms import (
    mask_nms_keep,
    maximum_cardinality_matches,
)


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--replay", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--tp", type=float, default=0.02)
    parser.add_argument("--tr", type=float, default=0.40)
    parser.add_argument("--ta", type=float, default=0.80)
    parser.add_argument("--mask-nms-iou", type=float, default=0.80)
    parser.add_argument("--bootstrap", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=20260927)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(f"Refusing overwrite: {args.out}")

    cache = load(args.cache)
    manifest = load(args.manifest)
    replay = load(args.replay)
    replay_by_id = {row["id"]: row for row in replay["items"]}
    survivors: set[tuple[str, int]] = set()
    labels: dict[tuple[str, int], dict] = {}
    kept_rows = []

    for record in cache["records"]:
        kept = mask_nms_keep(record, args.tp, args.mask_nms_iou)
        survivors.update((record["image"], int(record["predictions"][i]["candidate"])) for i in kept)
        matrix = np.asarray(record["mask_iou"], dtype=np.float32)
        selected_matrix = (
            matrix[:, kept]
            if kept
            else np.zeros((len(record["gt_classes"]), 0), dtype=np.float32)
        )
        pairs = maximum_cardinality_matches(selected_matrix)
        pair_by_pred = {kept[local_pred]: gt_index for gt_index, local_pred in pairs}
        class_names = record.get("class_names", cache["classes"])
        for pred_index in kept:
            prediction = record["predictions"][pred_index]
            key = (record["image"], int(prediction["candidate"]))
            gt_index = pair_by_pred.get(pred_index)
            localized = gt_index is not None
            correct = localized and prediction["class"] == class_names[str(record["gt_classes"][gt_index])]
            labels[key] = {"localized": localized, "correct": bool(correct)}
            kept_rows.append(
                {
                    "key": key,
                    "confidence": float(prediction["confidence"]),
                    "localized": localized,
                    "correct": bool(correct),
                }
            )

    sample_rows = []
    for item in manifest["items"]:
        key = (item["image"], int(item["candidate"]))
        if key not in survivors:
            continue
        decision = replay_by_id[item["id"]]
        label = labels[key]
        sample_rows.append(
            {
                "id": item["id"],
                "confidence_band": item["confidence_band"],
                "weight": float(item["expansion_weight"]),
                "accepted": decision["status"] == "accepted",
                **label,
            }
        )

    accepted = [row for row in sample_rows if row["accepted"]]
    population_by_band = defaultdict(int)
    for row in kept_rows:
        if args.tr <= row["confidence"] < args.ta:
            band_floor = int(row["confidence"] * 10) / 10
            population_by_band[f"{band_floor:.2f}-{band_floor + 0.1:.2f}"] += 1
    sample_by_band = defaultdict(list)
    for row in sample_rows:
        sample_by_band[row["confidence_band"]].append(row)

    def ratio_estimate(rows_by_band) -> tuple[float, float, float]:
        accepted_total = valid_total = correct_total = 0.0
        for band, population in population_by_band.items():
            rows = rows_by_band[band]
            if not rows:
                continue
            accepted_total += population * sum(row["accepted"] for row in rows) / len(rows)
            valid_total += population * sum(row["accepted"] and row["localized"] for row in rows) / len(rows)
            correct_total += population * sum(row["accepted"] and row["correct"] for row in rows) / len(rows)
        return accepted_total, valid_total, correct_total

    accepted_weight, accepted_valid_weight, accepted_correct_weight = ratio_estimate(sample_by_band)
    survivor_estimate = sum(population_by_band.values())
    high = [row for row in kept_rows if row["confidence"] >= args.ta]
    high_correct = sum(row["correct"] for row in high)
    output_estimate = len(high) + accepted_weight
    correct_estimate = high_correct + accepted_correct_weight
    all_sorted = sorted(kept_rows, key=lambda row: -row["confidence"])
    comparison_k = round(output_estimate)
    yolo_topk_correct = sum(row["correct"] for row in all_sorted[:comparison_k])
    correct_prefix = np.concatenate(
        ([0], np.cumsum([int(row["correct"]) for row in all_sorted], dtype=np.int64))
    )
    rng = np.random.default_rng(args.seed)
    bootstrap_delta = []
    bootstrap_precision = []
    for _ in range(args.bootstrap):
        resampled = {}
        for band, rows in sample_by_band.items():
            indexes = rng.integers(0, len(rows), size=len(rows))
            resampled[band] = [rows[int(index)] for index in indexes]
        accepted_b, _, correct_b = ratio_estimate(resampled)
        outputs_b = len(high) + accepted_b
        correct_pipeline_b = high_correct + correct_b
        k_b = min(round(outputs_b), len(all_sorted))
        bootstrap_delta.append(correct_pipeline_b - int(correct_prefix[k_b]))
        bootstrap_precision.append(correct_pipeline_b / outputs_b)
    delta_ci = np.quantile(bootstrap_delta, [0.025, 0.975]).tolist()
    precision_ci = np.quantile(bootstrap_precision, [0.025, 0.975]).tolist()

    result = {
        "status": "frozen-test postprocessing evaluation; mask NMS threshold selected on validation",
        "protocol": {
            "tp": args.tp,
            "tr": args.tr,
            "ta": args.ta,
            "mask_nms_iou": args.mask_nms_iou,
            "matching": "fixed maximum-cardinality class-agnostic mask IoU>=0.50 on the NMS-surviving Tp population",
            "qwen_calls": 0,
            "qwen_responses": "reused frozen historical responses only for sampled candidates surviving NMS",
        },
        "population": {
            "nms_survivors_tp": len(kept_rows),
            "nms_survivors_vlm_exact": sum(args.tr <= row["confidence"] < args.ta for row in kept_rows),
            "nms_survivors_vlm_by_band": dict(sorted(population_by_band.items())),
            "nms_survivors_direct_exact": len(high),
            "direct_correct_fixed_match": high_correct,
        },
        "sample": {
            "original": len(manifest["items"]),
            "surviving": len(sample_rows),
            "surviving_by_band": {band: len(rows) for band, rows in sorted(sample_by_band.items())},
            "surviving_weight_estimate": survivor_estimate,
            "accepted": len(accepted),
            "accepted_localized": sum(row["localized"] for row in accepted),
            "accepted_correct": sum(row["correct"] for row in accepted),
            "accepted_weight_estimate": accepted_weight,
            "accepted_localized_weight_estimate": accepted_valid_weight,
            "accepted_correct_weight_estimate": accepted_correct_weight,
            "conditional_semantic_precision_estimate": (
                accepted_correct_weight / accepted_valid_weight if accepted_valid_weight else None
            ),
            "end_to_end_accept_precision_estimate": (
                accepted_correct_weight / accepted_weight if accepted_weight else None
            ),
        },
        "pipeline_fixed_match_estimate": {
            "outputs": output_estimate,
            "correct": correct_estimate,
            "precision": correct_estimate / output_estimate if output_estimate else None,
            "same_k_yolo_outputs": comparison_k,
            "same_k_yolo_correct": yolo_topk_correct,
            "same_k_yolo_precision": yolo_topk_correct / comparison_k if comparison_k else None,
            "delta_correct_at_k": correct_estimate - yolo_topk_correct,
            "bootstrap_resamples": args.bootstrap,
            "bootstrap_seed": args.seed,
            "pipeline_precision_95_interval": precision_ci,
            "delta_correct_at_k_95_interval": delta_ci,
        },
        "limitations": [
            "The medium-branch totals are stratified ratio estimates using exact survivor counts and sampled survivor means, not original Horvitz-Thompson totals.",
            "The full-population GT assignment is fixed before Qwen acceptance; this is not final-set rematching or COCO AP.",
            "The historical responses used the earlier prompt version and crops generated before mask NMS.",
            "The stratified bootstrap intervals quantify frozen-sample uncertainty only; they do not include annotation error, API stochasticity, or domain shift.",
        ],
        "sample_items": sample_rows,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "sample_items"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
