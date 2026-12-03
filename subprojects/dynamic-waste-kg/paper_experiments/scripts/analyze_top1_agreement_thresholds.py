"""Recompute Top-1 agreement routing metrics from frozen validation caches."""

from __future__ import annotations

import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "artifacts" / "waste10_full_C_vlm_probability_recalibration_20260923"
OUT = ROOT / "artifacts" / "top1_agreement_threshold_reassessment_20260924"
BINS = ((0.30, 0.40), (0.40, 0.50), (0.50, 0.60), (0.60, 0.70),
        (0.70, 0.80), (0.80, 0.85), (0.85, 0.90))
TR_GRID = (0.30, 0.40, 0.50, 0.60, 0.70, 0.80)
TA_GRID = (0.70, 0.80, 0.85, 0.90)


def ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def accepted_by_top1(item: dict, evidence: dict) -> bool:
    return evidence.get("top_1_class") == item["yolo_class"]


def bin_metrics(rows: list[dict], qwen: dict[str, dict], lower: float, upper: float) -> dict:
    selected = [row for row in rows if lower <= float(row["confidence"]) < upper]
    yolo_correct = [row for row in selected if row["yolo_class"] == row["gt_class"]]
    yolo_wrong = [row for row in selected if row["yolo_class"] != row["gt_class"]]
    accepted = [
        row for row in selected
        if accepted_by_top1(row, qwen[row["id"]].get("vlm_evidence") or {})
    ]
    accepted_correct = sum(row["yolo_class"] == row["gt_class"] for row in accepted)
    wrong_accepted = len(accepted) - accepted_correct
    return {
        "lower": lower,
        "upper": upper,
        "candidates": len(selected),
        "yolo_correct": len(yolo_correct),
        "yolo_wrong": len(yolo_wrong),
        "accepted": len(accepted),
        "accepted_correct": accepted_correct,
        "accepted_wrong": wrong_accepted,
        "accept_precision": ratio(accepted_correct, len(accepted)),
        "correct_retention": ratio(accepted_correct, len(yolo_correct)),
        "wrong_blocked": len(yolo_wrong) - wrong_accepted,
    }


def policy_metrics(rows: list[dict], qwen: dict[str, dict], tr: float, ta: float) -> dict:
    eligible = [row for row in rows if float(row["confidence"]) >= tr]
    review = [row for row in eligible if float(row["confidence"]) < ta]
    high = [row for row in eligible if float(row["confidence"]) >= ta]
    review_accepted = [
        row for row in review
        if accepted_by_top1(row, qwen[row["id"]].get("vlm_evidence") or {})
    ]
    accepted = high + review_accepted
    review_accepted_correct = sum(
        row["yolo_class"] == row["gt_class"] for row in review_accepted
    )
    high_correct = sum(row["yolo_class"] == row["gt_class"] for row in high)
    accepted_correct = sum(row["yolo_class"] == row["gt_class"] for row in accepted)
    eligible_correct = sum(row["yolo_class"] == row["gt_class"] for row in eligible)
    equal_coverage = sorted(eligible, key=lambda row: float(row["confidence"]), reverse=True)[:len(accepted)]
    equal_coverage_correct = sum(row["yolo_class"] == row["gt_class"] for row in equal_coverage)
    return {
        "tr": tr,
        "ta": ta,
        "eligible": len(eligible),
        "vlm_calls": len(review),
        "review_accepted": len(review_accepted),
        "review_accepted_correct": review_accepted_correct,
        "review_accept_precision": ratio(review_accepted_correct, len(review_accepted)),
        "high_direct": len(high),
        "high_direct_correct": high_correct,
        "high_direct_precision": ratio(high_correct, len(high)),
        "accepted": len(accepted),
        "accepted_correct": accepted_correct,
        "accepted_wrong": len(accepted) - accepted_correct,
        "accept_precision": ratio(accepted_correct, len(accepted)),
        "correct_retention": ratio(accepted_correct, eligible_correct),
        "equal_coverage_yolo_correct": equal_coverage_correct,
        "delta_correct_at_equal_coverage": accepted_correct - equal_coverage_correct,
    }


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    manifest = json.loads((SOURCE / "manifest.json").read_text(encoding="utf-8"))
    qwen_result = json.loads((SOURCE / "qwen_replay_final" / "result.json").read_text(encoding="utf-8"))
    qwen = {row["id"]: row for row in qwen_result["items"]}
    rows = [
        row for row in manifest["items"]
        if row.get("localization_valid") and 0.30 <= float(row["confidence"]) < 0.90
    ]
    if set(row["id"] for row in rows) - set(qwen):
        raise RuntimeError("Missing Qwen responses")

    bins = [bin_metrics(rows, qwen, lower, upper) for lower, upper in BINS]
    policies = [
        policy_metrics(rows, qwen, tr, ta)
        for tr in TR_GRID for ta in TA_GRID if tr < ta
    ]
    # Select without an aggregate weighted score. Ta is the lowest tested upper
    # boundary whose direct-YOLO branch reaches the development precision floor.
    # At that Ta, Tr is the lowest tested review boundary whose Top-1-agreement
    # accepts also reach the floor. Undefined (empty) branches are ineligible.
    precision_floor = 0.95
    eligible_ta = sorted({
        row["ta"] for row in policies
        if row["high_direct_precision"] is not None
        and row["high_direct_precision"] >= precision_floor
    })
    selected_ta = eligible_ta[0]
    eligible_rows = [
        row for row in policies
        if row["ta"] == selected_ta
        and row["review_accept_precision"] is not None
        and row["review_accept_precision"] >= precision_floor
    ]
    selected = min(eligible_rows, key=lambda row: row["tr"])
    result = {
        "protocol": "top1_agreement_threshold_reassessment_v1",
        "decision_rule": "accept iff valid VLM Top-1 equals YOLO class; ignore decision",
        "scope": "localization-valid validation-cache candidates; no runtime mask threshold added",
        "tp": {"value": 0.02, "source": "prior two-domain localization recall constraint"},
        "selection_constraints": {
            "precision_floor": precision_floor,
            "ta_rule": "lowest tested Ta with direct-YOLO precision at or above floor",
            "tr_rule": "at selected Ta, lowest tested Tr with Top-1-agreement accept precision at or above floor",
            "aggregate_weighted_score_used": False,
            "note": "development constraints on a confidence-stratified validation sample, not a robot safety guarantee",
        },
        "selected_workpoint": selected,
        "bin_metrics": bins,
        "threshold_grid": policies,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    write_csv(OUT / "bin_metrics.csv", bins)
    write_csv(OUT / "threshold_grid.csv", policies)
    print(json.dumps(result["selected_workpoint"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
