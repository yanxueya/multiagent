"""Compare full-object and actionable-object views on the same validation images.

Inference only. The full view restores labels from the immutable pre-filter dataset;
the actionable view uses the current sequence-split labels. Predictions are never
filtered by object size in this diagnostic.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wastekg.yolo.image_pipeline import records_from_yolo_result
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime

DATA = ROOT / "datasets/waste11_public_actionable_seqsplit_20260914_v1"
ORIGINAL = ROOT / "datasets/waste11_public_nocdw_20260904_v1"
WEIGHTS = ROOT / "artifacts/replay_bc60_evaluation_20260908/c/frozen/last.pt"
OUT = ROOT / "artifacts/current_c_full_vs_actionable_val_20260916"
CUTS = (0.01, 0.05, 0.10, 0.20, 0.25)
RASTER_SIZE = 320


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def raster(points, width: int, height: int) -> np.ndarray:
    mask = np.zeros((RASTER_SIZE, RASTER_SIZE), np.uint8)
    pts = np.asarray(
        [[(round(x / width * (RASTER_SIZE - 1)), round(y / height * (RASTER_SIZE - 1)))
          for x, y in points]], dtype=np.int32)
    if pts.shape[1] >= 3:
        cv2.fillPoly(mask, pts, 1)
    return mask.astype(bool)


def parse_label(path: Path, width: int, height: int):
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        values = list(map(float, line.split()))
        points = np.asarray(values[1:], dtype=float).reshape(-1, 2) * [width, height]
        short_side = min(cv2.minAreaRect(points.astype(np.float32))[1]) * min(640 / width, 640 / height)
        rows.append({"class_id": int(values[0]), "mask": raster(points, width, height),
                     "short_side_at_640": float(short_side)})
    return rows


def matching(matrix: np.ndarray, cutoff: float = 0.5):
    owners = {}

    def visit(g, seen):
        for p in np.argsort(-matrix[g], kind="stable"):
            p = int(p)
            if matrix[g, p] < cutoff or p in seen:
                continue
            seen.add(p)
            if p not in owners or visit(owners[p], seen):
                owners[p] = g
                return True
        return False

    for g in range(len(matrix)):
        visit(g, set())
    return [(g, p) for p, g in sorted(owners.items())]


def original_label_index():
    index = {}
    for split in ("train", "val", "test"):
        for path in (ORIGINAL / "labels" / split).glob("*.txt"):
            if path.name in index:
                raise ValueError(f"Duplicate original label name: {path.name}")
            index[path.name] = path
    return index


def blank_totals():
    return {str(t): {"gt": 0, "candidates": 0, "matched": 0, "class_correct": 0,
                     "unmatched_candidates": 0,
                     "size_gt": {"lt32": 0, "32to64": 0, "ge64": 0},
                     "size_matched": {"lt32": 0, "32to64": 0, "ge64": 0}}
            for t in CUTS}


def band(short_side: float) -> str:
    return "lt32" if short_side < 32 else "32to64" if short_side < 64 else "ge64"


def main():
    if OUT.exists():
        raise FileExistsError(OUT)
    OUT.mkdir(parents=True)
    prepare_ultralytics_runtime(ROOT)
    from ultralytics import YOLO

    model = YOLO(str(WEIGHTS))
    label_index = original_label_index()
    totals = {"full": blank_totals(), "actionable": blank_totals()}
    images = sorted((DATA / "images" / "val").glob("*"))
    max_det_hits = 0

    for number, image_path in enumerate(images, 1):
        result = model.predict(str(image_path), imgsz=640, rect=False, batch=1, conf=0.01,
                               iou=0.7, max_det=300, device=0, verbose=False)[0]
        max_det_hits += len(result.boxes) >= 300
        height, width = result.orig_shape
        predictions = records_from_yolo_result(result)
        pred_masks = [raster(x["mask_polygon"], width, height) for x in predictions]
        pred_classes = [x["yolo_class_name"] for x in predictions]
        confidences = [x["yolo_confidence"] for x in predictions]
        labels = {
            "full": parse_label(label_index[image_path.with_suffix(".txt").name], width, height),
            "actionable": parse_label(DATA / "labels" / "val" / image_path.with_suffix(".txt").name,
                                      width, height),
        }
        for view, ground_truth in labels.items():
            matrix = np.zeros((len(ground_truth), len(pred_masks)), dtype=np.float32)
            for g, gt in enumerate(ground_truth):
                for p, prediction in enumerate(pred_masks):
                    union = np.logical_or(gt["mask"], prediction).sum()
                    matrix[g, p] = np.logical_and(gt["mask"], prediction).sum() / union if union else 0
            for threshold in CUTS:
                ids = [p for p, confidence in enumerate(confidences) if confidence >= threshold]
                pairs = matching(matrix[:, ids]) if ids else []
                row = totals[view][str(threshold)]
                row["gt"] += len(ground_truth)
                row["candidates"] += len(ids)
                row["matched"] += len(pairs)
                row["unmatched_candidates"] += len(ids) - len(pairs)
                for gt in ground_truth:
                    row["size_gt"][band(gt["short_side_at_640"])] += 1
                for g, local_p in pairs:
                    row["size_matched"][band(ground_truth[g]["short_side_at_640"])] += 1
                    row["class_correct"] += (
                        result.names[ground_truth[g]["class_id"]] == pred_classes[ids[local_p]])
        if number % 50 == 0 or number == len(images):
            print(f"{number}/{len(images)}", flush=True)

    for view in totals.values():
        for row in view.values():
            row["mask_recall"] = row["matched"] / row["gt"] if row["gt"] else None
            row["class_correct_recall"] = row["class_correct"] / row["gt"] if row["gt"] else None
            row["candidate_match_fraction"] = row["matched"] / row["candidates"] if row["candidates"] else None
            row["size_recall"] = {
                key: row["size_matched"][key] / count if count else None
                for key, count in row["size_gt"].items()
            }
    output = {
        "status": "complete full-vs-actionable diagnostic; no size filtering on predictions",
        "images": len(images), "weights": str(WEIGHTS), "weights_sha256": sha256(WEIGHTS),
        "full_labels": str(ORIGINAL), "actionable_labels": str(DATA),
        "inference": {"imgsz": 640, "conf_floor": 0.01, "nms_iou": 0.7, "max_det": 300,
                      "prediction_size_filter": None},
        "max_det_hit_images": max_det_hits,
        "matching": "class-agnostic one-to-one mask IoU>=0.5 at 320 raster",
        "totals": totals,
    }
    (OUT / "result.json").write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
