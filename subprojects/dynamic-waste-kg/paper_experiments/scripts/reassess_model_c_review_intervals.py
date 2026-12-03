"""Exploratory post-stratified reassessment of model-C Qwen review intervals.

This deliberately does not select a final operating point.  It checks whether
the confidence-stratified Qwen sample can support comparisons of broad and
narrow review bands after accounting for their very different population sizes.
"""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CACHE_DIR = ROOT / "artifacts/waste10_full_C_validation_thresholds_20260923"
CAL_DIR = ROOT / "artifacts/waste10_full_C_vlm_threshold_calibration_20260923"
MANIFEST = json.loads((CAL_DIR / "manifest.json").read_text(encoding="utf-8"))
RUN = json.loads(
    (CAL_DIR / "qwen_replay_complete/result.json").read_text(encoding="utf-8")
)
CACHE = json.loads((CACHE_DIR / "public_cache.json").read_text(encoding="utf-8"))

BANDS = ((0.20, 0.30), (0.30, 0.60), (0.60, 0.80), (0.80, 0.90), (0.90, 0.95), (0.95, 1.01))


def band_key(low: float, high: float) -> str:
    return f"{low:.2f}-{min(high, 1.0):.2f}"


def is_accepted(evidence: dict | None, predicted_class: str) -> bool:
    return bool(
        evidence
        and evidence.get("decision") == "supported"
        and evidence.get("top_1_class") == predicted_class
    )


def main() -> None:
    samples = [item for item in MANIFEST["items"] if item["domain"] == "public"]
    run_by_id = {item["id"]: item for item in RUN["items"]}
    sample_band: dict[str, list[dict]] = {band_key(*band): [] for band in BANDS}
    for sample in samples:
        name = sample["confidence_band"]
        sample_band.setdefault(name, []).append(sample)

    population: dict[str, list[dict]] = {band_key(*band): [] for band in BANDS}
    classes = CACHE["classes"]
    for image_record in CACHE["records"]:
        matrix = image_record["mask_iou"]
        owners: dict[int, int] = {}

        def visit(gt_index: int, seen: set[int]) -> bool:
            values = matrix[gt_index] if matrix else []
            for pred_index in sorted(range(len(values)), key=lambda idx: -values[idx]):
                if values[pred_index] < 0.5 or pred_index in seen:
                    continue
                seen.add(pred_index)
                if pred_index not in owners or visit(owners[pred_index], seen):
                    owners[pred_index] = gt_index
                    return True
            return False

        for gt_index in range(len(image_record["gt_classes"])):
            visit(gt_index, set())
        owner = owners
        for pred_index, pred in enumerate(image_record["predictions"]):
            conf = float(pred["confidence"])
            if conf < 0.20:
                continue
            gt_index = owner.get(pred_index)
            gt_class = (
                classes[str(image_record["gt_classes"][gt_index])]
                if gt_index is not None
                else None
            )
            row = {
                "confidence": conf,
                "correct": gt_class is not None and pred["class"] == gt_class,
            }
            for low, high in BANDS:
                if low <= conf < high:
                    population[band_key(low, high)].append(row)
                    break

    rows = []
    band_summary = {}
    for name, pop in population.items():
        sampled = sample_band.get(name, [])
        observed = [
            (item, run_by_id[item["id"]].get("vlm_evidence")) for item in sampled
        ]
        accepted = [(item, ev) for item, ev in observed if is_accepted(ev, item["yolo_class"])]
        pop_n = len(pop)
        sample_n = len(sampled)
        rows.append(
            {
                "confidence_band": name,
                "population_candidates": pop_n,
                "sample_candidates": sample_n,
                "raw_yolo_correct_sample": sum(item["yolo_correct"] for item in sampled),
                "raw_yolo_accuracy_sample": (
                    sum(item["yolo_correct"] for item in sampled) / sample_n if sample_n else None
                ),
                "qwen_accepted_sample": len(accepted),
                "qwen_correct_accepted_sample": sum(item["yolo_correct"] for item, _ in accepted),
                "estimated_qwen_accepted_population_ratio": (
                    len(accepted) / sample_n if sample_n else None
                ),
                "estimated_qwen_correct_population_ratio": (
                    sum(item["yolo_correct"] for item, _ in accepted) / sample_n
                    if sample_n
                    else None
                ),
                "poststratification_expansion_factor": pop_n / sample_n if sample_n else None,
                "estimated_qwen_accepted_count": (
                    pop_n * len(accepted) / sample_n if sample_n else None
                ),
                "estimated_qwen_correct_accepted_count": (
                    pop_n
                    * sum(item["yolo_correct"] for item, _ in accepted)
                    / sample_n
                    if sample_n
                    else None
                ),
            }
        )
        band_summary[name] = rows[-1]

    interval_comparisons = []
    for low, high in ((0.30, 0.90), (0.30, 0.80), (0.60, 0.90), (0.80, 0.90)):
        relevant_names = [
            band_key(a, b)
            for a, b in BANDS
            if a >= low and b <= high
        ]
        relevant_rows = [band_summary[name] for name in relevant_names]
        estimated_calls = sum(row["population_candidates"] for row in relevant_rows)
        accepted = sum(row["estimated_qwen_accepted_count"] or 0 for row in relevant_rows)
        correct = sum(
            row["estimated_qwen_correct_accepted_count"] or 0 for row in relevant_rows
        )
        population_rows = [
            row
            for name in relevant_names
            for row in population[name]
        ]
        raw_correct = sum(bool(row["correct"]) for row in population_rows)
        accepted_k = round(accepted)
        top_confidence = sorted(
            population_rows, key=lambda row: row["confidence"], reverse=True
        )[:accepted_k]
        interval_comparisons.append(
            {
                "interval": [low, high],
                "population_candidates": estimated_calls,
                "raw_yolo_correct_candidates": raw_correct,
                "raw_yolo_precision": raw_correct / estimated_calls if estimated_calls else None,
                "estimated_qwen_calls": estimated_calls,
                "estimated_qwen_accepted": accepted,
                "estimated_qwen_correct_accepted": correct,
                "estimated_qwen_accept_precision": correct / accepted if accepted else None,
                "estimated_qwen_correct_retention": correct / raw_correct if raw_correct else None,
                "same_count_yolo_correct_within_interval": sum(
                    bool(row["correct"]) for row in top_confidence
                ),
                "same_count_delta_within_interval": correct
                - sum(bool(row["correct"]) for row in top_confidence),
            }
        )

    out = {
        "status": "exploratory_poststratification_only_not_threshold_selection",
        "caution": [
            "The public Qwen sample was confidence-stratified with 50 items per band and at most one item per image across bands; unweighted threshold-grid comparisons do not represent the natural validation candidate distribution.",
            "Post-stratification shown here is approximate because the original unique-image selection is not simple random candidate sampling.",
            "Labels are assigned by one-to-one matching over the full conf>=0.01 candidate set, so confidence-subset duplicate competition is not fully recomputed.",
            "Use these diagnostics to decide whether a new probability-sampled Qwen study is needed; do not call any interval statistically selected from this report.",
        ],
        "bands": rows,
        "interval_comparisons": interval_comparisons,
    }
    target = CAL_DIR / "poststratified_interval_reassessment.json"
    target.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
