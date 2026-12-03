"""Estimate model-C Qwen threshold policies from the candidate probability sample."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = ROOT / "artifacts/waste10_full_C_vlm_probability_recalibration_20260923"
CACHE_PATH = ROOT / "artifacts/waste10_full_C_validation_thresholds_20260923/public_cache.json"
MANIFEST_PATH = ARTIFACTS / "manifest.json"
REPLAY_PATH = ARTIFACTS / "qwen_replay_final/result.json"
OUT_PATH = ARTIFACTS / "threshold_policy_estimates.json"
BOOTSTRAPS = 2000
TP = 0.02
TR_GRID = (0.30, 0.40, 0.50, 0.60, 0.70, 0.80)
TA_GRID = (0.85, 0.90)


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def maximum_cardinality_matches(matrix: np.ndarray, cutoff: float = 0.5):
    owners: dict[int, int] = {}

    def visit(gt_index: int, seen: set[int]) -> bool:
        for pred_index in np.argsort(-matrix[gt_index], kind="stable"):
            pred_index = int(pred_index)
            if matrix[gt_index, pred_index] < cutoff or pred_index in seen:
                continue
            seen.add(pred_index)
            if pred_index not in owners or visit(owners[pred_index], seen):
                owners[pred_index] = gt_index
                return True
        return False

    for gt_index in range(len(matrix)):
        visit(gt_index, set())
    return [(gt, pred) for pred, gt in owners.items()]


def accepted(evidence: dict | None, yolo_class: str) -> bool:
    return bool(
        evidence
        and evidence.get("decision") == "supported"
        and evidence.get("top_1_class") == yolo_class
    )


def build_population(cache: dict):
    classes = cache["classes"]
    population = []
    image_names = []
    for record in cache["records"]:
        image = record["image"]
        image_names.append(image)
        matrix = np.asarray(record["mask_iou"], dtype=float)
        pred_keep = [
            idx
            for idx, prediction in enumerate(record["predictions"])
            if float(prediction["confidence"]) >= TP
        ]
        submatrix = matrix[:, pred_keep] if matrix.size and pred_keep else np.zeros((len(record["gt_classes"]), len(pred_keep)))
        pairs = maximum_cardinality_matches(submatrix) if submatrix.size else []
        owner = {pred_keep[sub_pred]: gt for gt, sub_pred in pairs}
        for pred_index in pred_keep:
            prediction = record["predictions"][pred_index]
            gt_index = owner.get(pred_index)
            gt_class = (
                classes[str(record["gt_classes"][gt_index])]
                if gt_index is not None
                else None
            )
            population.append(
                {
                    "image": image,
                    "candidate": prediction["candidate"],
                    "confidence": float(prediction["confidence"]),
                    "yolo_class": prediction["class"],
                    "correct": bool(gt_class is not None and prediction["class"] == gt_class),
                }
            )
    return population, image_names


def percentile(values: list[float]) -> list[float] | None:
    if not values:
        return None
    return [float(x) for x in np.quantile(np.asarray(values), [0.025, 0.975])]


def main() -> None:
    manifest = load(MANIFEST_PATH)
    replay = load(REPLAY_PATH)
    cache = load(CACHE_PATH)
    sample = manifest["items"]
    replay_by_id = {row["id"]: row for row in replay["items"]}
    if set(replay_by_id) != {row["id"] for row in sample}:
        raise ValueError("Qwen replay and sample manifest do not match")
    pop, image_names = build_population(cache)
    correctness_by_key = {
        (row["image"], row["candidate"]): row["correct"] for row in pop
    }
    sample = [
        {
            **item,
            "yolo_correct": correctness_by_key[(item["image"], item["candidate"])],
            "accepted": accepted(
                replay_by_id[item["id"]].get("vlm_evidence"), item["yolo_class"]
            ),
        }
        for item in sample
    ]
    rng = np.random.default_rng(4262026)
    pop_conf = np.asarray([row["confidence"] for row in pop], dtype=float)
    pop_correct = np.asarray([row["correct"] for row in pop], dtype=bool)
    descending = np.argsort(-pop_conf, kind="stable")
    ranked_correct = pop_correct[descending]

    policy_rows = []
    stratum_diagnostics = []
    for frame in manifest["selection"]["strata"]:
        rows = [item for item in sample if item["confidence_band"] == frame["stratum"]]
        accepted_rows = [item for item in rows if item["accepted"]]
        correct_accepted = sum(bool(item["yolo_correct"]) for item in accepted_rows)
        raw_correct = sum(bool(item["yolo_correct"]) for item in rows)
        valid_responses = sum(
            replay_by_id[item["id"]].get("vlm_evidence") is not None for item in rows
        )
        stratum_diagnostics.append(
            {
                **frame,
                "qwen_valid_responses": valid_responses,
                "raw_yolo_correct_sample": raw_correct,
                "raw_yolo_accuracy_sample": raw_correct / len(rows),
                "qwen_accepted_sample": len(accepted_rows),
                "qwen_correct_accepted_sample": correct_accepted,
                "estimated_qwen_accepted_population": len(accepted_rows)
                * frame["expansion_weight"],
                "estimated_qwen_correct_accepted_population": correct_accepted
                * frame["expansion_weight"],
                "estimated_qwen_accept_precision": (
                    correct_accepted / len(accepted_rows) if accepted_rows else None
                ),
                "sample_error_rejection_rate": (
                    sum(not item["yolo_correct"] and not item["accepted"] for item in rows)
                    / (len(rows) - raw_correct)
                    if len(rows) > raw_correct
                    else None
                ),
                "sample_correct_retention_rate": (
                    correct_accepted / raw_correct if raw_correct else None
                ),
            }
        )

    for tr in TR_GRID:
        for ta in TA_GRID:
            if tr >= ta:
                continue
            direct = [row for row in pop if row["confidence"] >= ta]
            direct_count = len(direct)
            direct_correct = sum(row["correct"] for row in direct)
            review_population = [row for row in pop if tr <= row["confidence"] < ta]
            qwen_sample = [
                row
                for row in sample
                if tr <= row["confidence"] < ta
            ]
            qwen_strata: dict[str, dict[str, list[dict]]] = {}
            for row in qwen_sample:
                qwen_strata.setdefault(row["confidence_band"], {}).setdefault(
                    row["image"], []
                ).append(row)
            qwen_accepted = [row for row in qwen_sample if row["accepted"]]
            weighted_accept = sum(row["expansion_weight"] for row in qwen_accepted)
            weighted_correct = sum(
                row["expansion_weight"] for row in qwen_accepted if row["yolo_correct"]
            )
            estimated_auto = direct_count + weighted_accept
            estimated_correct = direct_correct + weighted_correct
            rounded_k = int(round(estimated_auto))
            ranked = sorted(pop, key=lambda row: row["confidence"], reverse=True)
            baseline_correct = sum(row["correct"] for row in ranked[:rounded_k])
            sample_call_n = len(qwen_sample)
            sample_valid = sum(
                replay_by_id[row["id"]].get("vlm_evidence") is not None
                for row in qwen_sample
            )

            delta_boot = []
            precision_boot = []
            coverage_boot = []
            for _ in range(BOOTSTRAPS):
                boot_qwen_accept = 0.0
                boot_qwen_correct = 0.0
                for image_groups in qwen_strata.values():
                    group_keys = list(image_groups)
                    if not group_keys:
                        continue
                    draws = rng.integers(0, len(group_keys), size=len(group_keys))
                    for draw in draws:
                        for row in image_groups[group_keys[int(draw)]]:
                            if row["accepted"]:
                                boot_qwen_accept += row["expansion_weight"]
                                if row["yolo_correct"]:
                                    boot_qwen_correct += row["expansion_weight"]
                boot_k_float = direct_count + boot_qwen_accept
                boot_correct_float = direct_correct + boot_qwen_correct
                boot_k = int(round(boot_k_float))
                boot_ranked_correct = int(ranked_correct[:boot_k].sum())
                delta_boot.append(boot_correct_float - boot_ranked_correct)
                precision_boot.append(boot_correct_float / boot_k_float if boot_k_float else float("nan"))
                coverage_boot.append(boot_k_float / len(pop) if pop else float("nan"))

            policy_rows.append(
                {
                    "tp": TP,
                    "tr": tr,
                    "ta": ta,
                    "population_candidates_above_tp": len(pop),
                    "direct_yolo_candidates": direct_count,
                    "direct_yolo_correct": direct_correct,
                    "qwen_population_calls": len(review_population),
                    "qwen_sample_calls": sample_call_n,
                    "qwen_sample_valid_responses": sample_valid,
                    "qwen_sample_accepts": len(qwen_accepted),
                    "qwen_estimated_accepts": weighted_accept,
                    "qwen_estimated_correct_accepts": weighted_correct,
                    "estimated_auto_accepted": estimated_auto,
                    "estimated_correct_auto_accepted": estimated_correct,
                    "estimated_accepted_precision": estimated_correct / estimated_auto if estimated_auto else None,
                    "estimated_auto_coverage": estimated_auto / len(pop) if pop else None,
                    "estimated_correct_retention": estimated_correct / sum(row["correct"] for row in pop) if pop else None,
                    "same_count_yolo_topk_correct": baseline_correct,
                    "delta_tp_at_k": estimated_correct - baseline_correct,
                    "delta_tp_at_k_cluster_bootstrap_95": percentile(delta_boot),
                    "accepted_precision_cluster_bootstrap_95": percentile(
                        [value for value in precision_boot if np.isfinite(value)]
                    ),
                    "coverage_cluster_bootstrap_95": percentile(
                        [value for value in coverage_boot if np.isfinite(value)]
                    ),
                    "review_stratum_expansion": sorted(
                        {
                            (row["confidence_band"], row["expansion_weight"])
                            for row in qwen_sample
                        }
                    ),
                }
            )

    result = {
        "status": "candidate-level post-stratified validation estimates; not independent test",
        "weights_sha256": manifest["weights_sha256"],
        "manifest_sha256": __import__("hashlib").sha256(MANIFEST_PATH.read_bytes()).hexdigest(),
        "thresholds": {"tp": TP, "tr_grid": list(TR_GRID), "ta_grid": list(TA_GRID)},
        "sample_design": manifest["selection"],
        "bootstrap": {
            "replicates": BOOTSTRAPS,
            "unit": "stratified image-cluster bootstrap of sampled Qwen decisions; full-val YOLO baseline fixed",
            "seed": 4262026,
        },
        "correctness": "one-to-one mask-IoU>=0.5 matching recomputed for the conf>=Tp candidate set, followed by class agreement",
        "policy_selection_rule": "For an application target of 95% automatic precision, retain only policies that meet the target and whose image-cluster bootstrap 95% lower bound for delta_tp_at_k is above zero; report the Pareto frontier over automation coverage and Qwen calls. The 95% target is a proposed operating constraint, not a preregistered or independently validated safety standard. If none qualify, no VLM interval is supported.",
        "stratum_diagnostics": stratum_diagnostics,
        "policies": policy_rows,
    }
    OUT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "policies"}, ensure_ascii=False, indent=2))
    for row in policy_rows:
        print(
            f"Tr={row['tr']:.2f} Ta={row['ta']:.2f} calls={row['qwen_population_calls']} "
            f"auto={row['estimated_auto_accepted']:.1f} precision={row['estimated_accepted_precision']:.3f} "
            f"coverage={row['estimated_auto_coverage']:.3f} delta={row['delta_tp_at_k']:.1f} "
            f"CI={row['delta_tp_at_k_cluster_bootstrap_95']}"
        )


if __name__ == "__main__":
    main()
