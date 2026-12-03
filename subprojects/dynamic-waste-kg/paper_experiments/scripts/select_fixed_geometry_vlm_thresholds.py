"""Select provisional VLM review bounds after freezing a geometry applicability rule.

This is an offline validation analysis. It reuses the frozen model-C cache and
cached Qwen responses; it makes no API calls and does not touch the test split.
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


ROOT = Path(__file__).resolve().parents[2]
CACHE_PATH = ROOT / "artifacts/waste10_full_C_validation_thresholds_20260923/public_cache.json"
SAMPLE_DIR = ROOT / "artifacts/waste10_full_C_vlm_probability_recalibration_20260923"
OUT_DIR = ROOT / "artifacts/model_c_fixed_geometry_threshold_selection_20260924"
TP = 0.02
IOU = 0.50
TR_GRID = (0.30, 0.40, 0.50, 0.60, 0.70, 0.80)
TA_GRID = (0.80, 0.85, 0.90)
BOOTSTRAPS = 2000
SEED = 20260924


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def polygon_area(points) -> float:
    if len(points) < 3:
        return 0.0
    return abs(sum(
        points[i][0] * points[(i + 1) % len(points)][1]
        - points[(i + 1) % len(points)][0] * points[i][1]
        for i in range(len(points))
    )) / 2.0


def geometry(shape, prediction):
    scale = 640.0 / max(shape)
    x1, y1, x2, y2 = map(float, prediction["bbox_xyxy"])
    width, height = max(0.0, x2 - x1) * scale, max(0.0, y2 - y1) * scale
    short_side, long_side = min(width, height), max(width, height)
    aspect = long_side / max(short_side, 1e-9)
    mask_area = polygon_area(prediction["mask_polygon"]) * scale * scale
    compact = short_side >= 64.0
    elongated = (
        short_side < 64.0
        and aspect >= 3.0
        and long_side >= 128.0
        and mask_area >= 1024.0
    )
    return {
        "short_side_at_640": short_side,
        "long_side_at_640": long_side,
        "aspect_ratio": aspect,
        "mask_area_at_640": mask_area,
        "compact64": compact,
        "elongated_exception": elongated,
        "geometry_eligible": compact or elongated,
    }


def confidence_first_owner(matrix: np.ndarray, predictions: list[dict], keep: list[int]):
    used_gt: set[int] = set()
    owner: dict[int, int] = {}
    for pred_index in sorted(keep, key=lambda i: (-float(predictions[i]["confidence"]), i)):
        overlaps = matrix[:, pred_index] if matrix.shape[0] else np.asarray([])
        for gt_index in np.argsort(-overlaps, kind="stable"):
            gt_index = int(gt_index)
            if overlaps[gt_index] < IOU:
                break
            if gt_index not in used_gt:
                owner[pred_index] = gt_index
                used_gt.add(gt_index)
                break
    return owner


def percentile(values):
    return [float(x) for x in np.quantile(values, [0.025, 0.975])]


def main():
    cache = load(CACHE_PATH)
    manifest = load(SAMPLE_DIR / "manifest.json")
    replay = load(SAMPLE_DIR / "qwen_replay_final/result.json")
    replay_by_id = {row["id"]: row for row in replay["items"]}
    classes = cache["classes"]

    population = []
    by_key = {}
    for record in cache["records"]:
        predictions = record["predictions"]
        matrix = np.asarray(record["mask_iou"], dtype=float)
        keep = [i for i, pred in enumerate(predictions) if float(pred["confidence"]) >= TP]
        owner = confidence_first_owner(matrix, predictions, keep)
        for pred_index in keep:
            pred = predictions[pred_index]
            gt_index = owner.get(pred_index)
            gt_class = classes[str(record["gt_classes"][gt_index])] if gt_index is not None else None
            row = {
                "image": record["image"],
                "candidate": int(pred["candidate"]),
                "confidence": float(pred["confidence"]),
                "yolo_class": pred["class"],
                "matched": gt_index is not None,
                "correct": gt_index is not None and pred["class"] == gt_class,
                **geometry(record["shape"], pred),
            }
            population.append(row)
            by_key[(row["image"], row["candidate"])] = row

    sample = []
    for item in manifest["items"]:
        base = by_key[(item["image"], int(item["candidate"]))]
        evidence = replay_by_id[item["id"]].get("vlm_evidence") or {}
        sample.append({
            **item,
            **{k: base[k] for k in (
                "matched", "correct", "short_side_at_640", "long_side_at_640",
                "aspect_ratio", "mask_area_at_640", "compact64",
                "elongated_exception", "geometry_eligible",
            )},
            "qwen_valid": bool(evidence),
            "qwen_accepts": (
                evidence.get("decision") == "supported"
                and evidence.get("top_1_class") == item["yolo_class"]
            ),
        })

    eligible_population = [row for row in population if row["geometry_eligible"]]
    ranked_population = sorted(eligible_population, key=lambda row: -row["confidence"])
    cumulative_correct = np.r_[0, np.cumsum([int(row["correct"]) for row in ranked_population])]

    direct_curve = []
    for threshold in (0.70, 0.75, 0.80, 0.85, 0.90, 0.95):
        rows = [row for row in eligible_population if row["confidence"] >= threshold]
        correct = sum(row["correct"] for row in rows)
        direct_curve.append({
            "ta": threshold,
            "accepted": len(rows),
            "correct": correct,
            "precision": correct / len(rows) if rows else None,
            "coverage_of_geometry_eligible": len(rows) / len(eligible_population),
        })

    sample_groups = defaultdict(lambda: defaultdict(list))
    for row in sample:
        sample_groups[row["confidence_band"]][row["image"]].append(row)

    rng = np.random.default_rng(SEED)
    grid = []
    for tr in TR_GRID:
        for ta in TA_GRID:
            if tr >= ta:
                continue
            direct = [row for row in eligible_population if row["confidence"] >= ta]
            medium = [row for row in sample if row["geometry_eligible"] and tr <= row["confidence"] < ta]
            accepted = [row for row in medium if row["qwen_accepts"]]
            estimated_accept = sum(float(row["expansion_weight"]) for row in accepted)
            estimated_correct = sum(float(row["expansion_weight"]) for row in accepted if row["correct"])
            auto_n = len(direct) + estimated_accept
            auto_correct = sum(row["correct"] for row in direct) + estimated_correct
            k = min(len(ranked_population), max(0, round(auto_n)))
            baseline_correct = int(cumulative_correct[k])
            qwen_correct = [row for row in medium if row["correct"]]
            qwen_errors = [row for row in medium if not row["correct"]]

            delta_boot = []
            for _ in range(BOOTSTRAPS):
                boot_accept = boot_correct = 0.0
                for band, images in sample_groups.items():
                    band_rows = [r for rs in images.values() for r in rs]
                    if not band_rows or not any(tr <= r["confidence"] < ta for r in band_rows):
                        continue
                    image_groups = list(images.values())
                    draws = rng.integers(0, len(image_groups), len(image_groups))
                    for draw in draws:
                        for row in image_groups[int(draw)]:
                            if not row["geometry_eligible"] or not (tr <= row["confidence"] < ta):
                                continue
                            if row["qwen_accepts"]:
                                weight = float(row["expansion_weight"])
                                boot_accept += weight
                                boot_correct += weight * int(row["correct"])
                boot_n = len(direct) + boot_accept
                boot_k = min(len(ranked_population), max(0, round(boot_n)))
                boot_total_correct = sum(row["correct"] for row in direct) + boot_correct
                delta_boot.append(boot_total_correct - int(cumulative_correct[boot_k]))

            grid.append({
                "tr": tr,
                "ta": ta,
                "sample_qwen_calls": len(medium),
                "estimated_population_qwen_calls": sum(float(row["expansion_weight"]) for row in medium),
                "sample_qwen_accepts": len(accepted),
                "sample_qwen_accept_precision": (
                    sum(row["correct"] for row in accepted) / len(accepted) if accepted else None
                ),
                "sample_correct_retention": (
                    sum(row["qwen_accepts"] for row in qwen_correct) / len(qwen_correct)
                    if qwen_correct else None
                ),
                "sample_error_rejection": (
                    sum(not row["qwen_accepts"] for row in qwen_errors) / len(qwen_errors)
                    if qwen_errors else None
                ),
                "estimated_auto_accepts": auto_n,
                "estimated_auto_correct": auto_correct,
                "estimated_auto_precision": auto_correct / auto_n if auto_n else None,
                "same_count_yolo_correct": baseline_correct,
                "delta_correct_at_same_coverage": auto_correct - baseline_correct,
                "delta_image_cluster_bootstrap95": percentile(delta_boot),
            })

    # Transparent, non-weighted selection logic: Ta knee first; then widest review
    # interval with positive point gain and a bootstrap interval not wholly below zero.
    ta_choice = 0.85
    candidates = [
        row for row in grid
        if row["ta"] == ta_choice
        and row["delta_correct_at_same_coverage"] > 0
        and row["delta_image_cluster_bootstrap95"][0] > 0
    ]
    choice = min(candidates, key=lambda row: row["tr"]) if candidates else max(
        [row for row in grid if row["ta"] == ta_choice],
        key=lambda row: row["delta_correct_at_same_coverage"],
    )

    result = {
        "status": "validation-derived provisional operating point; test remains untouched",
        "fixed_context": {
            "model": cache["weights"],
            "weights_sha256": cache["weights_sha256"],
            "input_size": 640,
            "candidate_floor_tp": TP,
            "mask_iou_for_evaluation": IOU,
            "vlm": replay.get("model"),
            "vlm_rule": "confirm only if supported and Top-1 equals YOLO; never relabel",
        },
        "fixed_geometry_rule": {
            "formula": "short_side@640 >= 64 OR (aspect >= 3 AND long_side@640 >= 128 AND predicted_mask_area@640 >= 1024)",
            "meaning": "VLM applicability/routing only; no dataset deletion and no claim of physical graspability",
            "eligible_population_c_ge_tp": len(eligible_population),
            "compact": sum(row["compact64"] for row in eligible_population),
            "elongated_exceptions": sum(row["elongated_exception"] for row in eligible_population),
        },
        "direct_accept_curve": direct_curve,
        "grid": grid,
        "provisional_choice": {"tp": TP, "tr": choice["tr"], "ta": choice["ta"], **choice},
        "selection_logic": [
            "Ta is the precision-coverage knee, not a forced 95-percent target.",
            "With Ta fixed, require a positive point estimate versus the same-number confidence-ranked YOLO outputs.",
            "Prefer a review interval whose image-cluster bootstrap lower bound for the same-coverage gain is above zero.",
            "If several intervals satisfy that condition, choose the lowest Tr so the useful interval is not made artificially narrow.",
            "This is a validation working point; report the full curve and confirm once on test without retuning.",
        ],
        "limitations": [
            "Qwen outcomes come from a confidence-stratified cached sample; population values use design expansion weights.",
            "Bootstrap resamples sampled images but does not account for dataset-domain shift or repeated physical objects across frames.",
            "Candidate correctness uses confidence-first, class-agnostic one-to-one mask-IoU matching; it is an evaluation device, not a deployment gate.",
            "The geometry rule improves visual applicability but cannot guarantee that the crop contains exactly one physical object.",
        ],
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), dpi=180)
    axes[0].plot([x["ta"] for x in direct_curve], [100*x["precision"] for x in direct_curve], marker="o")
    axes[0].set_xlabel("Direct-accept threshold $T_a$")
    axes[0].set_ylabel("Correct accepted candidates (%)")
    axes[0].grid(alpha=.25)
    ax2 = axes[0].twinx()
    ax2.plot([x["ta"] for x in direct_curve], [x["accepted"] for x in direct_curve], marker="s", color="#d95f02")
    ax2.set_ylabel("Directly accepted candidates", color="#d95f02")
    for ta in TA_GRID:
        rows = [x for x in grid if x["ta"] == ta]
        axes[1].plot([x["tr"] for x in rows], [x["delta_correct_at_same_coverage"] for x in rows], marker="o", label=f"Ta={ta:.2f}")
    axes[1].axhline(0, color="black", linewidth=.8)
    axes[1].set_xlabel("VLM review lower bound $T_r$")
    axes[1].set_ylabel("Estimated correct-output gain at equal coverage")
    axes[1].grid(alpha=.25)
    axes[1].legend()
    fig.tight_layout()
    fig.savefig(OUT_DIR / "threshold_selection.png", bbox_inches="tight")
    fig.savefig(OUT_DIR / "threshold_selection.svg", bbox_inches="tight")
    plt.close(fig)
    print(json.dumps({
        "geometry": result["fixed_geometry_rule"],
        "direct_curve": direct_curve,
        "provisional_choice": result["provisional_choice"],
        "grid": grid,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
