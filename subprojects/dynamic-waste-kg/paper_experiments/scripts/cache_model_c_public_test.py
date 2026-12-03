"""Cache frozen model-C predictions on the independent public test split.

This script performs inference only.  It deliberately mirrors the frozen
validation protocol used to choose Tp, Tr and Ta, while keeping the test split
out of all threshold fitting.  No size, border, source or mask-quality filter
is applied.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

import cv2
import numpy as np


ROOT = Path(__file__).resolve().parents[2]
WORKSPACE = ROOT.parents[1]
sys.path.insert(0, str(ROOT))

from wastekg.yolo.image_pipeline import records_from_yolo_result
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime


DEFAULT_WEIGHTS = (
    WORKSPACE
    / "runs/segment/outputs/yolo_runs/waste10_full_mixed/"
    "model_c_full_mineral10_seed0/weights/best.pt"
)
DEFAULT_DATASET = ROOT / "datasets/waste10_public_full_seqsplit_20260922_v1"
DEFAULT_OUT = ROOT / "artifacts/waste10_full_C_selective_qwen_independent_test_20260924"
THRESHOLDS = (
    0.01,
    0.02,
    0.05,
    0.10,
    0.20,
    0.30,
    0.40,
    0.50,
    0.60,
    0.70,
    0.80,
    0.85,
    0.90,
    0.95,
)
RASTER_SIZE = 320


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def rasterize(points, width: int, height: int) -> np.ndarray:
    mask = np.zeros((RASTER_SIZE, RASTER_SIZE), np.uint8)
    if len(points) >= 3:
        scaled = np.asarray(
            [[
                (
                    round(float(x) / width * (RASTER_SIZE - 1)),
                    round(float(y) / height * (RASTER_SIZE - 1)),
                )
                for x, y in points
            ]],
            dtype=np.int32,
        )
        cv2.fillPoly(mask, scaled, 1)
    return mask.astype(bool)


def maximum_cardinality_matches(
    matrix: np.ndarray, cutoff: float = 0.5
) -> list[tuple[int, int]]:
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


def threshold_rows(records: list[dict], images: int) -> list[dict]:
    rows = []
    for threshold in THRESHOLDS:
        gt_total = candidate_total = matched_total = correct_total = 0
        for record in records:
            matrix = np.asarray(record["mask_iou"], dtype=np.float32)
            selected = [
                index
                for index, prediction in enumerate(record["predictions"])
                if float(prediction["confidence"]) >= threshold
            ]
            selected_matrix = (
                matrix[:, selected]
                if selected
                else np.zeros((len(record["gt_classes"]), 0), dtype=np.float32)
            )
            pairs = maximum_cardinality_matches(selected_matrix)
            gt_total += len(record["gt_classes"])
            candidate_total += len(selected)
            matched_total += len(pairs)
            correct_total += sum(
                record["predictions"][selected[local_pred]]["class"]
                == record["class_names"][str(record["gt_classes"][gt_index])]
                for gt_index, local_pred in pairs
            )
        rows.append(
            {
                "threshold": threshold,
                "gt": gt_total,
                "candidates": candidate_total,
                "matched": matched_total,
                "class_correct": correct_total,
                "unmatched_candidates": candidate_total - matched_total,
                "mask_recall_at_iou50": matched_total / gt_total if gt_total else None,
                "candidate_match_fraction": matched_total / candidate_total if candidate_total else None,
                "classification_accuracy_on_matched": correct_total / matched_total if matched_total else None,
                "correctly_classified_gt_recall": correct_total / gt_total if gt_total else None,
                "automatic_accept_precision_proxy": correct_total / candidate_total if candidate_total else None,
                "candidates_per_image": candidate_total / images if images else None,
            }
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--device", default="0")
    args = parser.parse_args()

    weights = args.weights.resolve()
    dataset = args.dataset.resolve()
    out = args.out.resolve()
    if out.exists():
        raise FileExistsError(f"Refusing to overwrite frozen output: {out}")
    image_dir = dataset / "images/test"
    label_dir = dataset / "labels/test"
    cache_path = dataset / "labels/test.cache"
    for required in (weights, dataset / "data.yaml", image_dir, label_dir, cache_path):
        if not required.exists():
            raise FileNotFoundError(required)

    out.mkdir(parents=True)
    prepare_ultralytics_runtime(ROOT)
    from ultralytics import YOLO

    model = YOLO(str(weights))
    class_names = {str(index): name for index, name in model.names.items()}
    gt_cache = np.load(cache_path, allow_pickle=True).item()
    gt_by_name = {Path(item["im_file"]).name: item for item in gt_cache["labels"]}
    images = sorted(path for path in image_dir.iterdir() if path.is_file())
    records = []
    max_det_hit_images = 0

    for image_index, image_path in enumerate(images, start=1):
        result = model.predict(
            str(image_path),
            imgsz=640,
            rect=False,
            batch=1,
            conf=0.01,
            iou=0.7,
            max_det=300,
            device=args.device,
            half=False,
            agnostic_nms=False,
            augment=False,
            save=False,
            verbose=False,
        )[0]
        height, width = result.orig_shape
        predictions = records_from_yolo_result(result)
        max_det_hit_images += int(len(predictions) >= 300)

        cached_gt = gt_by_name[image_path.name]
        gt_classes = [int(value) for value in cached_gt["cls"].reshape(-1).tolist()]
        gt_masks = [
            rasterize((np.asarray(segment) * [width, height]).tolist(), width, height)
            for segment in cached_gt["segments"]
        ]
        pred_masks = [
            rasterize(prediction["mask_polygon"], width, height)
            for prediction in predictions
        ]
        ious = np.zeros((len(gt_masks), len(pred_masks)), dtype=np.float32)
        for gt_index, gt_mask in enumerate(gt_masks):
            for pred_index, pred_mask in enumerate(pred_masks):
                union = np.logical_or(gt_mask, pred_mask).sum()
                if union:
                    ious[gt_index, pred_index] = (
                        np.logical_and(gt_mask, pred_mask).sum() / union
                    )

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
                        float(top3[0]["score"] - top3[1]["score"])
                        if len(top3) >= 2
                        else None
                    ),
                }
            )

        label_path = label_dir / f"{image_path.stem}.txt"
        records.append(
            {
                "image": image_path.name,
                "image_sha256": sha256(image_path),
                "label_sha256": sha256(label_path),
                "shape": [height, width],
                "class_names": class_names,
                "gt_classes": gt_classes,
                "predictions": prediction_rows,
                "mask_iou": ious.tolist(),
            }
        )
        if image_index % 50 == 0 or image_index == len(images):
            print(f"public test: {image_index}/{len(images)} images", flush=True)

    rows = threshold_rows(records, len(images))
    payload = {
        "status": "frozen mineral10 model-C independent public-test cache",
        "threshold_selection": "none; Tp=0.02, Tr=0.40 and Ta=0.80 were frozen on validation",
        "split": "test",
        "test_used_for_retuning": False,
        "weights": str(weights),
        "weights_sha256": sha256(weights),
        "dataset": str(dataset),
        "data_yaml_sha256": sha256(dataset / "data.yaml"),
        "classes": class_names,
        "images": len(images),
        "imgsz": 640,
        "conf_floor": 0.01,
        "nms_iou": 0.7,
        "max_det": 300,
        "size_or_border_filter": None,
        "max_det_hit_images": max_det_hit_images,
        "matching": "class-agnostic maximum-cardinality mask IoU>=0.5 on 320x320 rasters",
        "gt_source": "Ultralytics labels/test.cache after native duplicate removal",
        "threshold_rows": rows,
        "records": records,
    }
    cache_file = out / "public_test_cache.json"
    cache_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    summary = {key: value for key, value in payload.items() if key != "records"}
    summary["cache_sha256"] = sha256(cache_file)
    (out / "public_test_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with (out / "public_test_threshold_curve.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    key_rows = [row for row in rows if row["threshold"] in {0.02, 0.4, 0.8}]
    print(json.dumps({"out": str(out), "key_rows": key_rows}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
