"""Cache full-label mineral10 model-A candidates and validation-set mask matches.

This is inference only. It deliberately keeps every prediction and every
deduplicated source annotation; no task-size or border filter is applied.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import cv2
import numpy as np


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wastekg.yolo.image_pipeline import records_from_yolo_result
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime


DATA = ROOT / "datasets/waste10_public_full_seqsplit_20260922_v1"
WEIGHTS = (
    ROOT
    / "outputs/yolo_runs/waste10_full_public/yolo11n_seg_A_full_seed0/weights/best.pt"
)
OUT = ROOT / "artifacts/waste10_full_A_fullval_lowconf_20260923"
RASTER_SIZE = 320
THRESHOLDS = (
    0.01, 0.02, 0.03, 0.04, 0.05, 0.075, 0.10, 0.125, 0.15,
    0.175, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 0.60,
    0.70, 0.80, 0.85, 0.90, 0.95,
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def rasterize(points: list[list[float]] | list[tuple[float, float]], width: int, height: int) -> np.ndarray:
    mask = np.zeros((RASTER_SIZE, RASTER_SIZE), np.uint8)
    if len(points) < 3:
        return mask.astype(bool)
    scaled = np.asarray(
        [[
            (round(x / width * (RASTER_SIZE - 1)), round(y / height * (RASTER_SIZE - 1)))
            for x, y in points
        ]],
        dtype=np.int32,
    )
    cv2.fillPoly(mask, scaled, 1)
    return mask.astype(bool)


def maximum_cardinality_matches(matrix: np.ndarray, cutoff: float = 0.5) -> list[tuple[int, int]]:
    """Return deterministic one-to-one GT/prediction matches at the IoU cutoff."""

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


def read_gt(label_path: Path, width: int, height: int) -> tuple[list[int], list[np.ndarray], int]:
    classes: list[int] = []
    masks: list[np.ndarray] = []
    seen: set[bytes] = set()
    duplicates = 0
    for raw_line in label_path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        values = list(map(float, line.split()))
        normalized_points = np.asarray(values[1:], dtype=np.float32).reshape(-1, 2)
        x_min, y_min = normalized_points.min(axis=0)
        x_max, y_max = normalized_points.max(axis=0)
        dedup_key = np.asarray(
            [values[0], (x_min + x_max) / 2, (y_min + y_max) / 2, x_max - x_min, y_max - y_min],
            dtype=np.float32,
        ).tobytes()
        if dedup_key in seen:
            duplicates += 1
            continue
        seen.add(dedup_key)
        points = (normalized_points * [width, height]).tolist()
        classes.append(int(values[0]))
        masks.append(rasterize(points, width, height))
    return classes, masks, duplicates


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"Refusing to overwrite cache: {OUT}")
    if not WEIGHTS.is_file() or not DATA.is_dir():
        raise FileNotFoundError("Frozen weights or validation dataset is missing")

    OUT.mkdir(parents=True)
    prepare_ultralytics_runtime(ROOT)
    from ultralytics import YOLO
    from wastekg.yolo.candidate_scores import CandidateScorePredictor

    model = YOLO(str(WEIGHTS))
    names = {int(index): name for index, name in model.names.items()}
    name_to_id = {name: index for index, name in names.items()}
    images = sorted(path for path in (DATA / "images/val").iterdir() if path.is_file())
    totals = {
        f"{threshold:g}": {
            "gt": 0,
            "candidates": 0,
            "matched": 0,
            "class_correct": 0,
            "unmatched_candidates": 0,
        }
        for threshold in THRESHOLDS
    }
    records: list[dict] = []
    max_det_hit_images = 0
    duplicate_gt_rows = 0

    for image_index, image_path in enumerate(images, start=1):
        result = model.predict(
            str(image_path),
            predictor=CandidateScorePredictor,
            imgsz=640,
            rect=False,
            batch=1,
            conf=0.01,
            iou=0.7,
            max_det=300,
            device=0,
            half=False,
            agnostic_nms=False,
            augment=False,
            save=False,
            verbose=False,
        )[0]
        height, width = result.orig_shape
        predictions = records_from_yolo_result(result)
        max_det_hit_images += int(len(predictions) >= 300)

        label_path = DATA / "labels/val" / f"{image_path.stem}.txt"
        gt_classes, gt_masks, duplicate_rows = read_gt(label_path, width, height)
        duplicate_gt_rows += duplicate_rows
        pred_masks = [rasterize(row["mask_polygon"], width, height) for row in predictions]
        ious = np.zeros((len(gt_masks), len(pred_masks)), dtype=np.float32)
        for gt_index, gt_mask in enumerate(gt_masks):
            for pred_index, pred_mask in enumerate(pred_masks):
                union = np.logical_or(gt_mask, pred_mask).sum()
                if union:
                    ious[gt_index, pred_index] = np.logical_and(gt_mask, pred_mask).sum() / union

        prediction_rows = []
        for pred_index, prediction in enumerate(predictions):
            top3 = prediction.get("metadata", {}).get("top3", [])
            prediction_rows.append(
                {
                    "candidate": pred_index + 1,
                    "class": prediction["yolo_class_name"],
                    "confidence": prediction["yolo_confidence"],
                    "bbox_xyxy": prediction["bbox_xyxy"],
                    "mask_polygon": prediction["mask_polygon"],
                    "top3": top3,
                    "top1_top2_margin": (
                        float(top3[0]["score"] - top3[1]["score"]) if len(top3) >= 2 else None
                    ),
                }
            )

        records.append(
            {
                "image": image_path.name,
                "image_sha256": sha256(image_path),
                "label_sha256": sha256(label_path),
                "shape": [height, width],
                "gt_classes": gt_classes,
                "raw_label_rows": len(gt_classes) + duplicate_rows,
                "deduplicated_gt_rows": duplicate_rows,
                "predictions": prediction_rows,
                "mask_iou": ious.tolist(),
            }
        )

        for threshold in THRESHOLDS:
            selected = [
                pred_index
                for pred_index, prediction in enumerate(predictions)
                if prediction["yolo_confidence"] >= threshold
            ]
            selected_matrix = ious[:, selected] if selected else np.zeros((len(gt_masks), 0))
            pairs = maximum_cardinality_matches(selected_matrix)
            row = totals[f"{threshold:g}"]
            row["gt"] += len(gt_classes)
            row["candidates"] += len(selected)
            row["matched"] += len(pairs)
            row["class_correct"] += sum(
                gt_classes[gt_index]
                == name_to_id[predictions[selected[local_pred_index]]["yolo_class_name"]]
                for gt_index, local_pred_index in pairs
            )
            row["unmatched_candidates"] += len(selected) - len(pairs)

        if image_index % 50 == 0 or image_index == len(images):
            print(f"{image_index}/{len(images)} images", flush=True)

    for row in totals.values():
        row["mask_recall_at_iou50"] = row["matched"] / row["gt"] if row["gt"] else None
        row["candidate_match_fraction"] = (
            row["matched"] / row["candidates"] if row["candidates"] else None
        )
        row["classification_accuracy_on_matched"] = (
            row["class_correct"] / row["matched"] if row["matched"] else None
        )
        row["correctly_classified_gt_recall"] = (
            row["class_correct"] / row["gt"] if row["gt"] else None
        )

    payload = {
        "status": "frozen mineral10 full-label A validation cache",
        "weights": str(WEIGHTS.resolve()),
        "weights_sha256": sha256(WEIGHTS),
        "dataset": str(DATA.resolve()),
        "data_yaml_sha256": sha256(DATA / "data.yaml"),
        "classes": names,
        "images": len(images),
        "imgsz": 640,
        "conf_floor": 0.01,
        "nms_iou": 0.7,
        "max_det": 300,
        "size_or_border_filter": None,
        "duplicate_gt_rows_removed": duplicate_gt_rows,
        "max_det_hit_images": max_det_hit_images,
        "matching": "class-agnostic maximum-cardinality mask IoU>=0.5 on 320x320 rasters",
        "threshold_totals": totals,
        "records": records,
    }
    (OUT / "cache.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    summary = {key: value for key, value in payload.items() if key != "records"}
    (OUT / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
