"""Analyze the frozen independent public-test selective-Qwen experiment.

The script reports three distinct levels of evidence:

1. the unchanged official YOLO segmentation metrics;
2. semantic verification conditional on a valid class-agnostic mask match;
3. an end-to-end candidate-selection estimate where localization-invalid
   accepted candidates count as errors.

Thresholds, prompt, images and Qwen outputs are read-only inputs.  No test-set
retuning is performed.
"""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import math
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "artifacts/waste10_full_C_selective_qwen_independent_test_20260924"
CACHE_PATH = BASE / "public_test_cache.json"
SAMPLE_DIR = BASE / "frozen_qwen_sample"
MANIFEST_PATH = SAMPLE_DIR / "manifest.json"
REPLAY_PATH = SAMPLE_DIR / "qwen_replay/result.json"
RESPONSE_DIR = SAMPLE_DIR / "qwen_run/responses_qwen"
OFFICIAL_PATH = (
    ROOT
    / "artifacts/waste10_full_C_final_test_20260923/public_test/overall_metrics.json"
)
OUT_JSON = BASE / "independent_test_analysis.json"
OUT_CSV = BASE / "independent_test_strata.csv"
TP, TR, TA = 0.02, 0.40, 0.80
BOOTSTRAPS = 10000


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_preparation_module():
    path = ROOT / "paper_experiments/scripts/prepare_frozen_public_test_qwen_sample.py"
    spec = importlib.util.spec_from_file_location("frozen_test_preparation", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def safe_ratio(numerator: float, denominator: float):
    return numerator / denominator if denominator else None


def weighted_counts(rows: list[dict]) -> dict:
    total = sum(row["weight"] for row in rows)
    valid = sum(row["weight"] for row in rows if row["localization_valid"])
    correct = sum(row["weight"] for row in rows if row["yolo_correct"])
    accepted = sum(row["weight"] for row in rows if row["accepted"])
    accepted_valid = sum(
        row["weight"]
        for row in rows
        if row["accepted"] and row["localization_valid"]
    )
    accepted_correct = sum(
        row["weight"] for row in rows if row["accepted"] and row["yolo_correct"]
    )
    accepted_wrong_class = sum(
        row["weight"]
        for row in rows
        if row["accepted"]
        and row["localization_valid"]
        and not row["yolo_correct"]
    )
    accepted_invalid = accepted - accepted_valid
    incorrect = total - correct
    rejected_incorrect = sum(
        row["weight"]
        for row in rows
        if not row["accepted"] and not row["yolo_correct"]
    )
    return {
        "candidates": total,
        "localization_valid": valid,
        "yolo_correct": correct,
        "qwen_accepted": accepted,
        "qwen_accepted_localization_valid": accepted_valid,
        "qwen_accepted_correct": accepted_correct,
        "qwen_accepted_wrong_class": accepted_wrong_class,
        "qwen_accepted_localization_invalid": accepted_invalid,
        "raw_yolo_candidate_precision": safe_ratio(correct, total),
        "raw_yolo_class_accuracy_given_valid_localization": safe_ratio(correct, valid),
        "qwen_end_to_end_accepted_precision": safe_ratio(accepted_correct, accepted),
        "qwen_class_accuracy_given_accepted_valid_localization": safe_ratio(
            accepted_correct, accepted_valid
        ),
        "qwen_accepted_localization_purity": safe_ratio(accepted_valid, accepted),
        "qwen_acceptance_rate": safe_ratio(accepted, total),
        "correct_retention_rate": safe_ratio(accepted_correct, correct),
        "incorrect_rejection_rate": safe_ratio(rejected_incorrect, incorrect),
    }


def main() -> None:
    cache = load(CACHE_PATH)
    manifest = load(MANIFEST_PATH)
    replay = load(REPLAY_PATH)
    official = load(OFFICIAL_PATH)
    if manifest["thresholds"] != {"tp": TP, "tr": TR, "ta": TA}:
        raise ValueError("Frozen threshold mismatch")
    if replay["manifest_sha256"] != sha256(MANIFEST_PATH):
        raise ValueError("Replay does not match the frozen manifest")
    if replay["thresholds"] != {"tp": TP, "tr": TR, "ta": TA}:
        raise ValueError("Replay threshold mismatch")

    replay_by_id = {row["id"]: row for row in replay["items"]}
    if set(replay_by_id) != {row["id"] for row in manifest["items"]}:
        raise ValueError("Manifest/replay item mismatch")

    sample_rows = []
    for item in manifest["items"]:
        replay_row = replay_by_id[item["id"]]
        sample_rows.append(
            {
                "id": item["id"],
                "image": item["image"],
                "stratum": item["confidence_band"],
                "confidence": float(item["confidence"]),
                "yolo_class": item["yolo_class"],
                "gt_class": item["gt_class"],
                "localization_valid": bool(item["localization_valid"]),
                "yolo_correct": bool(item["yolo_correct"]),
                "accepted": replay_row["status"] == "accepted",
                "response_valid": bool(replay_row["vlm_response_valid"]),
                "weight": float(item["expansion_weight"]),
            }
        )

    preparation = load_preparation_module()
    population = preparation.inventory(cache)
    if len(population) != sum(manifest["population_branch_counts"].values()) - manifest["population_branch_counts"]["discarded_below_tp"]:
        raise ValueError("Population size mismatch")
    medium_population = [row for row in population if TR <= row["confidence"] < TA]
    high_population = [row for row in population if row["confidence"] >= TA]
    low_population = [row for row in population if TP <= row["confidence"] < TR]
    if len(medium_population) != manifest["population_branch_counts"]["vlm_review_tr_to_ta"]:
        raise ValueError("Medium-confidence population mismatch")

    raw_sample = [{**row, "weight": 1.0} for row in sample_rows]
    raw_metrics = weighted_counts(raw_sample)
    estimated_medium = weighted_counts(sample_rows)
    exact_medium_valid = sum(
        row["gt_index"] is not None for row in medium_population
    )
    exact_medium_correct = sum(
        bool(row["yolo_correct"]) for row in medium_population
    )
    estimated_medium_accepted_incorrect = (
        estimated_medium["qwen_accepted"]
        - estimated_medium["qwen_accepted_correct"]
    )
    exact_medium_summary = {
        "candidates": len(medium_population),
        "localization_valid": exact_medium_valid,
        "yolo_correct": exact_medium_correct,
        "raw_yolo_candidate_precision": safe_ratio(
            exact_medium_correct, len(medium_population)
        ),
        "raw_yolo_class_accuracy_given_valid_localization": safe_ratio(
            exact_medium_correct, exact_medium_valid
        ),
        "estimated_qwen_accepted": estimated_medium["qwen_accepted"],
        "estimated_qwen_accepted_correct": estimated_medium[
            "qwen_accepted_correct"
        ],
        "estimated_qwen_accepted_incorrect": estimated_medium_accepted_incorrect,
        "estimated_qwen_end_to_end_accepted_precision": estimated_medium[
            "qwen_end_to_end_accepted_precision"
        ],
        "estimated_qwen_conditional_semantic_precision": estimated_medium[
            "qwen_class_accuracy_given_accepted_valid_localization"
        ],
        "estimated_correct_retention_rate_using_exact_denominator": safe_ratio(
            estimated_medium["qwen_accepted_correct"], exact_medium_correct
        ),
        "estimated_incorrect_rejection_rate_using_exact_denominator": safe_ratio(
            len(medium_population)
            - exact_medium_correct
            - estimated_medium_accepted_incorrect,
            len(medium_population) - exact_medium_correct,
        ),
    }

    direct_high_count = len(high_population)
    direct_high_correct = sum(bool(row["yolo_correct"]) for row in high_population)
    combined_auto = direct_high_count + estimated_medium["qwen_accepted"]
    combined_correct = direct_high_correct + estimated_medium["qwen_accepted_correct"]
    gt_total = sum(len(record["gt_classes"]) for record in cache["records"])
    population_above_tp = len(population)

    ranked = sorted(population, key=lambda row: row["confidence"], reverse=True)
    comparator_k = min(len(ranked), max(0, int(round(combined_auto))))
    comparator_correct = sum(
        bool(row["yolo_correct"]) for row in ranked[:comparator_k]
    )
    comparator_precision = safe_ratio(comparator_correct, comparator_k)
    combined_precision = safe_ratio(combined_correct, combined_auto)

    # Design-aligned uncertainty check: resample candidates within each of the
    # four fixed confidence strata.  This quantifies sampling uncertainty only;
    # it does not treat candidates from repeated frames as independent scenes.
    ranked_correct = np.asarray(
        [bool(row["yolo_correct"]) for row in ranked], dtype=np.int64
    )
    ranked_correct_prefix = np.concatenate([[0], np.cumsum(ranked_correct)])
    rng = np.random.default_rng(20260925)
    delta_boot = []
    combined_precision_boot = []
    medium_end_to_end_precision_boot = []
    medium_conditional_precision_boot = []
    for _ in range(BOOTSTRAPS):
        boot_rows = []
        for stratum in sorted({row["stratum"] for row in sample_rows}):
            stratum_rows_for_boot = [
                row for row in sample_rows if row["stratum"] == stratum
            ]
            draws = rng.integers(
                0, len(stratum_rows_for_boot), size=len(stratum_rows_for_boot)
            )
            boot_rows.extend(stratum_rows_for_boot[int(index)] for index in draws)
        boot = weighted_counts(boot_rows)
        boot_auto = direct_high_count + boot["qwen_accepted"]
        boot_correct = direct_high_correct + boot["qwen_accepted_correct"]
        boot_k = min(len(ranked), max(0, int(round(boot_auto))))
        boot_baseline_correct = int(ranked_correct_prefix[boot_k])
        delta_boot.append(boot_correct - boot_baseline_correct)
        combined_precision_boot.append(safe_ratio(boot_correct, boot_auto))
        medium_end_to_end_precision_boot.append(
            boot["qwen_end_to_end_accepted_precision"]
        )
        medium_conditional_precision_boot.append(
            boot["qwen_class_accuracy_given_accepted_valid_localization"]
        )

    def percentile_interval(values: list[float | None]):
        finite = np.asarray(
            [value for value in values if value is not None and np.isfinite(value)],
            dtype=float,
        )
        return [float(value) for value in np.quantile(finite, [0.025, 0.975])]

    uncertainty = {
        "method": "10000 deterministic stratified candidate bootstrap replicates within the four frozen confidence bands",
        "scope": "sampling uncertainty only; does not assert independence across images or video frames",
        "delta_correct_vs_same_count_pure_yolo_95_interval": percentile_interval(
            delta_boot
        ),
        "fraction_of_replicates_with_positive_delta": sum(
            value > 0 for value in delta_boot
        )
        / len(delta_boot),
        "combined_automatic_precision_95_interval": percentile_interval(
            combined_precision_boot
        ),
        "medium_end_to_end_accepted_precision_95_interval": percentile_interval(
            medium_end_to_end_precision_boot
        ),
        "medium_conditional_semantic_precision_95_interval": percentile_interval(
            medium_conditional_precision_boot
        ),
    }

    high_exact_row = next(
        row for row in cache["threshold_rows"] if math.isclose(row["threshold"], TA)
    )
    tr_exact_row = next(
        row for row in cache["threshold_rows"] if math.isclose(row["threshold"], TR)
    )

    stratum_rows = []
    for frame in manifest["selection"]["strata"]:
        rows = [row for row in sample_rows if row["stratum"] == frame["stratum"]]
        raw = weighted_counts([{**row, "weight": 1.0} for row in rows])
        estimated = weighted_counts(rows)
        stratum_rows.append(
            {
                **frame,
                "sample_unique_images": len({row["image"] for row in rows}),
                "sample_valid_responses": sum(row["response_valid"] for row in rows),
                "sample_yolo_correct": raw["yolo_correct"],
                "sample_qwen_accepted": raw["qwen_accepted"],
                "sample_qwen_accepted_correct": raw["qwen_accepted_correct"],
                "sample_qwen_accepted_localization_invalid": raw[
                    "qwen_accepted_localization_invalid"
                ],
                "sample_raw_yolo_candidate_precision": raw[
                    "raw_yolo_candidate_precision"
                ],
                "sample_qwen_end_to_end_accepted_precision": raw[
                    "qwen_end_to_end_accepted_precision"
                ],
                "sample_qwen_class_accuracy_given_accepted_valid_localization": raw[
                    "qwen_class_accuracy_given_accepted_valid_localization"
                ],
                "estimated_qwen_accepted": estimated["qwen_accepted"],
                "estimated_qwen_accepted_correct": estimated["qwen_accepted_correct"],
            }
        )

    response_rows = []
    failure_rows = []
    for item in manifest["items"]:
        path = RESPONSE_DIR / f"{item['id']}.json"
        response = load(path)
        if response.get("state") != "completed":
            failure_rows.append(
                {
                    "id": item["id"],
                    "state": response.get("state"),
                    "error": response.get("error"),
                    "provider_error_detail": response.get("provider_error_detail"),
                }
            )
            continue
        usage = response.get("raw", {}).get("usage", {})
        response_rows.append(
            {
                "id": item["id"],
                "seconds": float(response["seconds"]),
                "prompt_tokens": int(usage.get("prompt_tokens", 0)),
                "completion_tokens": int(usage.get("completion_tokens", 0)),
                "total_tokens": int(usage.get("total_tokens", 0)),
            }
        )
    seconds = np.asarray([row["seconds"] for row in response_rows], dtype=float)
    prompt_tokens = sum(row["prompt_tokens"] for row in response_rows)
    completion_tokens = sum(row["completion_tokens"] for row in response_rows)
    total_tokens = sum(row["total_tokens"] for row in response_rows)
    success_n = len(response_rows)
    estimated_full_tokens = safe_ratio(total_tokens, success_n) * len(medium_population)
    estimated_full_serial_seconds = safe_ratio(float(seconds.sum()), success_n) * len(
        medium_population
    )

    result = {
        "status": "frozen independent public-test evaluation; thresholds and prompt not retuned",
        "artifacts": {
            "cache_sha256": sha256(CACHE_PATH),
            "manifest_sha256": sha256(MANIFEST_PATH),
            "replay_sha256": sha256(REPLAY_PATH),
            "weights_sha256": cache["weights_sha256"],
        },
        "protocol": {
            "split": "public test",
            "images": cache["images"],
            "gt_instances": gt_total,
            "classes": cache["classes"],
            "thresholds": {"tp": TP, "tr": TR, "ta": TA},
            "candidate_floor": cache["conf_floor"],
            "imgsz": cache["imgsz"],
            "nms_iou": cache["nms_iou"],
            "max_det": cache["max_det"],
            "matching": cache["matching"],
            "size_or_border_filter": cache["size_or_border_filter"],
            "qwen_model": replay["model"],
            "decision_rule": replay["decision_rule"],
            "sample_candidates": len(sample_rows),
            "sample_unique_images": len({row["image"] for row in sample_rows}),
            "population_medium_candidates": len(medium_population),
        },
        "level_1_official_yolo_segmentation": {
            "source": str(OFFICIAL_PATH),
            "metrics": official,
            "vlm_effect_on_geometry_metrics": "none; verifier does not alter boxes or masks",
        },
        "level_2_conditional_semantic_verification": {
            "raw_400_candidate_sample": raw_metrics,
            "post_stratified_medium_population_estimate": estimated_medium,
            "exact_yolo_population_with_sample_estimated_qwen_outcomes": exact_medium_summary,
            "interpretation_scope": "class confirmation among YOLO candidates; localization-valid conditional metrics exclude mask failures only where explicitly named",
        },
        "level_3_end_to_end_candidate_selection": {
            "candidate_labeling_note": "fixed class-agnostic one-to-one mask matching over all candidates at confidence>=Tp; this is a candidate-selection estimate, not COCO mAP",
            "population_above_tp": population_above_tp,
            "low_review_required_candidates": len(low_population),
            "medium_qwen_population_calls": len(medium_population),
            "high_direct_candidates": direct_high_count,
            "high_direct_correct_under_fixed_tp_matching": direct_high_correct,
            "estimated_medium_qwen_accepted": estimated_medium["qwen_accepted"],
            "estimated_medium_qwen_accepted_correct": estimated_medium[
                "qwen_accepted_correct"
            ],
            "estimated_total_automatic_outputs": combined_auto,
            "estimated_total_correct_automatic_outputs": combined_correct,
            "estimated_automatic_output_precision": combined_precision,
            "estimated_correct_gt_automatic_coverage": safe_ratio(combined_correct, gt_total),
            "estimated_automatic_output_fraction_of_candidates_above_tp": safe_ratio(
                combined_auto, population_above_tp
            ),
            "same_count_pure_yolo_topk": {
                "k": comparator_k,
                "correct": comparator_correct,
                "precision": comparator_precision,
            },
            "delta_correct_vs_same_count_pure_yolo": combined_correct
            - comparator_correct,
            "delta_precision_percentage_points_vs_same_count_pure_yolo": (
                (combined_precision - comparator_precision) * 100
                if combined_precision is not None and comparator_precision is not None
                else None
            ),
            "sampling_uncertainty": uncertainty,
            "exact_reference_rows_without_qwen": {
                "pure_yolo_confidence_at_or_above_tr": tr_exact_row,
                "pure_yolo_confidence_at_or_above_ta": high_exact_row,
            },
        },
        "efficiency": {
            "experimental_api_calls": len(sample_rows),
            "successful_responses": success_n,
            "failed_or_refused_responses": len(failure_rows),
            "failures": failure_rows,
            "seconds_sum_successful_requests": float(seconds.sum()),
            "seconds_mean": float(seconds.mean()) if len(seconds) else None,
            "seconds_median": float(np.median(seconds)) if len(seconds) else None,
            "seconds_p95": float(np.quantile(seconds, 0.95)) if len(seconds) else None,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
            "tokens_mean_per_successful_call": safe_ratio(total_tokens, success_n),
            "estimated_tokens_for_all_medium_candidates": estimated_full_tokens,
            "estimated_serial_seconds_for_all_medium_candidates": estimated_full_serial_seconds,
            "estimated_three_worker_wall_seconds_for_all_medium_candidates": safe_ratio(
                estimated_full_serial_seconds, 3
            ),
            "selective_call_fraction_vs_all_candidates_above_tp": safe_ratio(
                len(medium_population), population_above_tp
            ),
        },
        "strata": stratum_rows,
        "limitations": [
            "The 400 reviewed candidates are a probability sample, so medium-population values are estimates rather than an exhaustive Qwen run.",
            "Post-stratification weights only undo unequal sampling fractions across confidence strata; they were not used to tune thresholds or construct a composite score.",
            "Candidate-level estimates do not replace official box/mask mAP and do not prove mechanical-arm grasp success.",
            "Candidates from the same image or sequence may be correlated; counts and point estimates should not be described as 400 independent scenes.",
        ],
    }
    OUT_JSON.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=stratum_rows[0].keys())
        writer.writeheader()
        writer.writerows(stratum_rows)
    compact = {
        "output": str(OUT_JSON),
        "sample_raw": raw_metrics,
        "medium_population_estimate": estimated_medium,
        "medium_exact_yolo_and_estimated_qwen": exact_medium_summary,
        "end_to_end": result["level_3_end_to_end_candidate_selection"],
        "efficiency": result["efficiency"],
    }
    print(json.dumps(compact, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
