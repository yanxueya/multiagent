"""Diagnostic non-overlapping confidence-bin analysis for the frozen model-C VLM cache.

This script makes no API calls and does not touch the test split. It answers the
descriptive question "in which fixed confidence bin does confirmation-only Qwen
help?" without using bootstrap intervals to select the bin.
"""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
CACHE_PATH = ROOT / "artifacts/waste10_full_C_validation_thresholds_20260923/public_cache.json"
SAMPLE_DIR = ROOT / "artifacts/waste10_full_C_vlm_probability_recalibration_20260923"
OUT_DIR = ROOT / "artifacts/model_c_nonoverlap_vlm_bins_20260924"
TP = 0.02
IOU = 0.50
BINS = ((0.30, 0.40), (0.40, 0.50), (0.50, 0.60), (0.60, 0.70),
        (0.70, 0.80), (0.80, 0.85), (0.85, 0.90))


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
    return short_side >= 64.0 or (
        short_side < 64.0 and aspect >= 3.0 and long_side >= 128.0 and mask_area >= 1024.0
    )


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


def div(a, b):
    return a / b if b else None


def main():
    cache = load(CACHE_PATH)
    manifest = load(SAMPLE_DIR / "manifest.json")
    replay = load(SAMPLE_DIR / "qwen_replay_final/result.json")
    replay_by_id = {row["id"]: row for row in replay["items"]}
    classes = cache["classes"]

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
            by_key[(record["image"], int(pred["candidate"]))] = {
                "correct": gt_index is not None and pred["class"] == gt_class,
                "matched": gt_index is not None,
                "geometry_eligible": geometry(record["shape"], pred),
            }

    sample = []
    for item in manifest["items"]:
        base = by_key[(item["image"], int(item["candidate"]))]
        evidence = replay_by_id[item["id"]].get("vlm_evidence") or {}
        sample.append({
            **item,
            **base,
            "qwen_valid": bool(evidence),
            "qwen_accepts": bool(evidence) and evidence.get("decision") == "supported"
            and evidence.get("top_1_class") == item["yolo_class"],
        })

    rows_out = []
    for lo, hi in BINS:
        rows = [r for r in sample if r["geometry_eligible"] and r["qwen_valid"]
                and lo <= float(r["confidence"]) < hi]
        accepted = [r for r in rows if r["qwen_accepts"]]
        correct = [r for r in rows if r["correct"]]
        errors = [r for r in rows if not r["correct"]]
        accepted_correct = sum(r["correct"] for r in accepted)
        k = len(accepted)
        topk = sorted(rows, key=lambda r: (-float(r["confidence"]), r["id"]))[:k]
        topk_correct = sum(r["correct"] for r in topk)
        sources = Counter(r["source_group"] for r in rows)
        rows_out.append({
            "confidence_bin": f"[{lo:.2f},{hi:.2f})",
            "images": len({r["image"] for r in rows}),
            "sample_candidates": len(rows),
            "estimated_population_candidates": round(sum(float(r["expansion_weight"]) for r in rows), 2),
            "yolo_correct": len(correct),
            "yolo_errors": len(errors),
            "yolo_accuracy": div(len(correct), len(rows)),
            "qwen_supported": len(accepted),
            "support_rate": div(len(accepted), len(rows)),
            "supported_correct": accepted_correct,
            "supported_precision": div(accepted_correct, len(accepted)),
            "correct_retention_rate": div(sum(r["qwen_accepts"] for r in correct), len(correct)),
            "error_rejection_rate": div(sum(not r["qwen_accepts"] for r in errors), len(errors)),
            "same_bin_yolo_topk_correct": topk_correct,
            "delta_n_at_k_sample": accepted_correct - topk_correct,
            "source_counts": dict(sorted(sources.items())),
        })

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    result = {
        "status": "validation diagnostic; no bootstrap used for bin selection; test untouched",
        "fixed_context": {
            "model_sha256": cache["weights_sha256"],
            "tp": TP,
            "geometry_rule": "short@640>=64 OR (aspect>=3 AND long@640>=128 AND mask_area@640>=1024)",
            "qwen_rule": "confirmation only; supported and Top-1 equals YOLO",
            "matching_note": "correctness labels use the current confidence-first class-agnostic IoU>=0.50 cache matching; bin-level exact final-set rematching remains a later robustness check",
        },
        "bins": rows_out,
    }
    (OUT_DIR / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    with (OUT_DIR / "bin_metrics.csv").open("w", encoding="utf-8-sig", newline="") as f:
        fields = [k for k in rows_out[0] if k != "source_counts"]
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for row in rows_out:
            w.writerow({k: row[k] for k in fields})

    lines = [
        "# 固定尺寸后的非重叠置信区间VLM诊断",
        "",
        "> 不使用bootstrap决定区间；不调用新API；不读取test。",
        "",
        "|区间|N|YOLO准确率|支持率|支持精度|正确保留率|错误拦截率|同bin ΔN@K|",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows_out:
        pct = lambda x: "NA" if x is None else f"{100*x:.2f}%"
        lines.append(
            f"|{row['confidence_bin']}|{row['sample_candidates']}|{pct(row['yolo_accuracy'])}|"
            f"{pct(row['support_rate'])}|{pct(row['supported_precision'])}|"
            f"{pct(row['correct_retention_rate'])}|{pct(row['error_rejection_rate'])}|"
            f"{row['delta_n_at_k_sample']:+d}|"
        )
    (OUT_DIR / "summary_zh.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
