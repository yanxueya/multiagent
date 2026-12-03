"""Align the A cache with Ultralytics GT deduplication and plot threshold curves."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import cv2
import numpy as np


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

SOURCE = ROOT / "artifacts/waste10_full_A_fullval_lowconf_20260923/cache.json"
DATA = ROOT / "datasets/waste10_public_full_seqsplit_20260922_v1"
OUT = ROOT / "artifacts/waste10_full_A_fullval_threshold_analysis_20260923"
RASTER_SIZE = 320


def rasterize(points, width: int, height: int) -> np.ndarray:
    mask = np.zeros((RASTER_SIZE, RASTER_SIZE), np.uint8)
    if len(points) >= 3:
        scaled = np.asarray(
            [[
                (round(float(x) / width * (RASTER_SIZE - 1)), round(float(y) / height * (RASTER_SIZE - 1)))
                for x, y in points
            ]],
            dtype=np.int32,
        )
        cv2.fillPoly(mask, scaled, 1)
    return mask.astype(bool)


def match(matrix: np.ndarray, cutoff: float = 0.5) -> list[tuple[int, int]]:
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
    return [(gt_index, pred_index) for pred_index, gt_index in sorted(owners.items())]


def main() -> None:
    if OUT.exists():
        raise FileExistsError(OUT)
    OUT.mkdir(parents=True)
    payload = json.loads(SOURCE.read_text(encoding="utf-8"))
    gt_cache = np.load(DATA / "labels/val.cache", allow_pickle=True).item()
    gt_by_name = {Path(item["im_file"]).name: item for item in gt_cache["labels"]}
    thresholds = [float(value) for value in payload["threshold_totals"]]
    totals = {
        f"{threshold:g}": {
            "gt": 0,
            "candidates": 0,
            "matched": 0,
            "class_correct": 0,
            "unmatched_candidates": 0,
        }
        for threshold in thresholds
    }

    for image_index, item in enumerate(payload["records"], start=1):
        height, width = item["shape"]
        cached_gt = gt_by_name[item["image"]]
        gt_classes = [int(value) for value in cached_gt["cls"].reshape(-1).tolist()]
        gt_masks = [
            rasterize((np.asarray(segment) * [width, height]).tolist(), width, height)
            for segment in cached_gt["segments"]
        ]
        pred_masks = [
            rasterize(prediction["mask_polygon"], width, height)
            for prediction in item["predictions"]
        ]
        ious = np.zeros((len(gt_masks), len(pred_masks)), dtype=np.float32)
        for gt_index, gt_mask in enumerate(gt_masks):
            for pred_index, pred_mask in enumerate(pred_masks):
                union = np.logical_or(gt_mask, pred_mask).sum()
                if union:
                    ious[gt_index, pred_index] = np.logical_and(gt_mask, pred_mask).sum() / union
        item["gt_classes"] = gt_classes
        item["raw_label_rows"] = item.get("raw_label_rows", len(gt_classes))
        item["deduplicated_gt_rows"] = item["raw_label_rows"] - len(gt_classes)
        item["mask_iou"] = ious.tolist()

        for threshold in thresholds:
            selected = [
                index
                for index, prediction in enumerate(item["predictions"])
                if prediction["confidence"] >= threshold
            ]
            pairs = match(ious[:, selected] if selected else np.zeros((len(gt_masks), 0)))
            row = totals[f"{threshold:g}"]
            row["gt"] += len(gt_classes)
            row["candidates"] += len(selected)
            row["matched"] += len(pairs)
            row["class_correct"] += sum(
                item["predictions"][selected[local_pred]]["class"]
                == payload["classes"][str(gt_classes[gt_index])]
                for gt_index, local_pred in pairs
            )
            row["unmatched_candidates"] += len(selected) - len(pairs)
        if image_index % 100 == 0 or image_index == len(payload["records"]):
            print(f"{image_index}/{len(payload['records'])} records", flush=True)

    rows = []
    for threshold in thresholds:
        row = totals[f"{threshold:g}"]
        gt = row["gt"]
        candidates = row["candidates"]
        matched = row["matched"]
        row.update(
            mask_recall_at_iou50=matched / gt,
            candidate_match_fraction=matched / candidates,
            classification_accuracy_on_matched=row["class_correct"] / matched,
            correctly_classified_gt_recall=row["class_correct"] / gt,
            automatic_accept_precision_proxy=row["class_correct"] / candidates,
            candidates_per_image=candidates / payload["images"],
        )
        rows.append({"threshold": threshold, **row})

    floor_recall = rows[0]["mask_recall_at_iou50"]
    tp_candidates = [r for r in rows if r["mask_recall_at_iou50"] >= floor_recall - 0.01]
    tp = max(tp_candidates, key=lambda row: row["threshold"])["threshold"]
    tr = min(
        (r for r in rows if r["threshold"] >= tp and r["candidate_match_fraction"] >= 0.80),
        key=lambda row: row["threshold"],
    )["threshold"]
    ta = min(
        (r for r in rows if r["threshold"] > tr and r["automatic_accept_precision_proxy"] >= 0.98),
        key=lambda row: row["threshold"],
    )["threshold"]

    def candidates_at(threshold: float) -> int:
        return next(r["candidates"] for r in rows if r["threshold"] == threshold)

    floor_candidates = candidates_at(rows[0]["threshold"])
    route_counts = {
        "observed_at_conf_floor": floor_candidates,
        "discarded_below_tp": floor_candidates - candidates_at(tp),
        "review_required_tp_to_tr": candidates_at(tp) - candidates_at(tr),
        "vlm_review_tr_to_ta": candidates_at(tr) - candidates_at(ta),
        "auto_accept_at_or_above_ta": candidates_at(ta),
    }
    selection = {
        "status": "validation-derived structural working point; VLM benefit still unmeasured",
        "Tp": tp,
        "Tp_rule": "largest scanned t with mask recall loss <= 1 percentage point versus conf=0.01",
        "Tr": tr,
        "Tr_rule": "smallest scanned t with class-agnostic matched/candidate >= 0.80",
        "Ta": ta,
        "Ta_rule": "smallest scanned t with class-correct matched/candidate >= 0.98",
        "route_counts": route_counts,
        "warning": "Tr and Ta are geometry/classification proxies. They are not final VLM-optimal thresholds until representative Qwen validation is completed.",
    }

    payload["duplicate_gt_rows_removed"] = sum(
        item["deduplicated_gt_rows"] for item in payload["records"]
    )
    payload["threshold_totals"] = totals
    payload["gt_source"] = "Ultralytics labels/val.cache after native duplicate removal"
    (OUT / "cache.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    (OUT / "summary.json").write_text(
        json.dumps(
            {
                key: value for key, value in payload.items() if key != "records"
            }
            | {"threshold_rows": rows, "threshold_selection": selection},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    with (OUT / "threshold_curve.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    import matplotlib.pyplot as plt

    x = [row["threshold"] for row in rows]
    fig, axes = plt.subplots(2, 1, figsize=(9, 8), sharex=True, constrained_layout=True)
    axes[0].plot(x, [row["mask_recall_at_iou50"] for row in rows], "o-", label="Mask localization recall")
    axes[0].plot(x, [row["candidate_match_fraction"] for row in rows], "s-", label="Matched / candidates")
    axes[0].plot(x, [row["automatic_accept_precision_proxy"] for row in rows], "^-", label="Correct class matches / candidates")
    axes[0].set_ylabel("Ratio")
    axes[0].set_ylim(0, 1.03)
    axes[0].grid(alpha=0.25)
    axes[0].legend()
    axes[1].plot(x, [row["candidates_per_image"] for row in rows], "o-", color="#7a3e9d")
    axes[1].set_xlabel("YOLO confidence threshold")
    axes[1].set_ylabel("Candidates per image")
    axes[1].grid(alpha=0.25)
    for axis in axes:
        for value, label, color in ((tp, "Tp", "#2c7fb8"), (tr, "Tr", "#f28e2b"), (ta, "Ta", "#d62728")):
            axis.axvline(value, color=color, linestyle="--", alpha=0.85)
            if axis is axes[0]:
                axis.text(value, 0.04, f"{label}={value:g}", rotation=90, va="bottom", ha="right", color=color)
    fig.suptitle("Full-label mineral10 model A: validation threshold scan")
    fig.savefig(OUT / "threshold_curve.png", dpi=240)
    fig.savefig(OUT / "threshold_curve.svg")
    plt.close(fig)
    print(json.dumps(selection, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
