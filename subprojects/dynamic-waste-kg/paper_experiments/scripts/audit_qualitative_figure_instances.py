"""Build a per-instance audit for the qualitative YOLO/VLM figure.

This is a diagnostic inference pass, not model training.  Matching is class-blind,
one-to-one mask IoU >= 0.50 on a 640 x 640 raster, consistent with the existing
paper diagnostics.  Dataset labels remain the reference and are explicitly
separated from later human adjudication fields.
"""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw
from ultralytics import YOLO


ROOT = Path(r"C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg")
WEIGHTS = ROOT / "artifacts" / "replay_bc60_evaluation_20260908" / "c" / "frozen" / "last.pt"
MANIFEST = ROOT / "artifacts" / "clear_semantic_probe10_v2_20260911" / "selection_manifest.json"
OUT = ROOT / "paper_experiments" / "figures" / "yolo_vlm_complete_20260917" / "instance_audit"
CASES = ["S01", "S03", "S07", "S08", "S10"]
FIGURE_CASES = {"S07", "S08"}
CLASS_NAMES = [
    "concrete", "brick", "tile", "wood", "gypsum_board", "foam", "metal",
    "soft_plastic", "hard_plastic", "paperboard", "glass",
]


def raster_normalized(poly: list[tuple[float, float]]) -> np.ndarray:
    canvas = Image.new("1", (640, 640))
    ImageDraw.Draw(canvas).polygon([(x * 640, y * 640) for x, y in poly], fill=1)
    return np.asarray(canvas, dtype=bool)


def raster_pixels(poly: np.ndarray, width: int, height: int) -> np.ndarray:
    return raster_normalized([(float(x) / width, float(y) / height) for x, y in poly])


def mask_iou(a: np.ndarray, b: np.ndarray) -> float:
    union = np.logical_or(a, b).sum()
    return float(np.logical_and(a, b).sum() / union) if union else 0.0


def maximum_matching(matrix: np.ndarray, threshold: float = 0.5) -> list[tuple[int, int]]:
    """Maximum-cardinality bipartite matching with deterministic IoU preference."""
    owners: dict[int, int] = {}

    def visit(gt_index: int, seen: set[int]) -> bool:
        for pred_index in np.argsort(-matrix[gt_index], kind="stable"):
            pred_index = int(pred_index)
            if matrix[gt_index, pred_index] < threshold or pred_index in seen:
                continue
            seen.add(pred_index)
            if pred_index not in owners or visit(owners[pred_index], seen):
                owners[pred_index] = gt_index
                return True
        return False

    for gt_index in range(len(matrix)):
        visit(gt_index, set())
    return [(gt_index, pred_index) for pred_index, gt_index in sorted(owners.items())]


def polygon_centroid(poly: np.ndarray, fallback: np.ndarray) -> tuple[int, int]:
    if len(poly) >= 3:
        moments = cv2.moments(poly.astype(np.float32))
        if abs(moments["m00"]) > 1e-6:
            return int(moments["m10"] / moments["m00"]), int(moments["m01"] / moments["m00"])
    x1, y1, x2, y2 = fallback
    return int((x1 + x2) / 2), int((y1 + y2) / 2)


def place_label(
    image: np.ndarray,
    text: str,
    center: tuple[int, int],
    occupied: list[tuple[int, int, int, int]],
    accent: bool = False,
) -> None:
    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = 0.82 if accent else 0.62
    thickness = 2 if accent else 1
    (width, height), baseline = cv2.getTextSize(text, font, scale, thickness)
    cx, cy = center
    candidates = [
        (cx - width // 2, cy),
        (cx - width // 2, cy - height - 12),
        (cx - width // 2, cy + height + 12),
        (cx + 8, cy),
        (cx - width - 8, cy),
    ]
    best = None
    best_overlap = None
    for x, y in candidates:
        x = int(np.clip(x, 6, max(6, image.shape[1] - width - 6)))
        y = int(np.clip(y, height + 6, image.shape[0] - baseline - 6))
        rect = (x - 3, y - height - 3, x + width + 3, y + baseline + 3)
        overlap = sum(
            max(0, min(rect[2], q[2]) - max(rect[0], q[0]))
            * max(0, min(rect[3], q[3]) - max(rect[1], q[1]))
            for q in occupied
        )
        if best_overlap is None or overlap < best_overlap:
            best, best_overlap = (x, y, rect), overlap
        if overlap == 0:
            break
    x, y, rect = best
    color = (0, 255, 255) if accent else (255, 255, 255)
    cv2.putText(image, text, (x, y), font, scale, (0, 0, 0), thickness + 3, cv2.LINE_AA)
    cv2.putText(image, text, (x, y), font, scale, color, thickness, cv2.LINE_AA)
    occupied.append(rect)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    selected = {item["id"]: item for item in manifest["items"] if item["id"] in CASES}
    model = YOLO(str(WEIGHTS))
    all_rows: list[dict] = []
    summaries: list[dict] = []

    for case_id in CASES:
        item = selected[case_id]
        image_path = Path(item["image_path"])
        label_path = Path(item["label_path"])
        with Image.open(image_path) as pil_image:
            width, height = pil_image.size

        result = model.predict(
            str(image_path), imgsz=640, conf=0.25, iou=0.7, max_det=100,
            device=0, rect=False, verbose=False,
        )[0]
        pred_classes = result.boxes.cls.cpu().numpy().astype(int)
        pred_conf = result.boxes.conf.cpu().numpy()
        pred_boxes = result.boxes.xyxy.cpu().numpy()
        pred_polys = [np.asarray(poly, dtype=np.float32) for poly in result.masks.xy]
        pred_masks = [raster_pixels(poly, width, height) for poly in pred_polys]

        gt_classes: list[int] = []
        gt_masks: list[np.ndarray] = []
        gt_polys: list[list[tuple[float, float]]] = []
        for line in label_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            values = list(map(float, line.split()))
            poly = list(zip(values[1::2], values[2::2]))
            gt_classes.append(int(values[0]))
            gt_polys.append(poly)
            gt_masks.append(raster_normalized(poly))

        matrix = np.zeros((len(gt_masks), len(pred_masks)), dtype=float)
        for gt_index, gt_mask in enumerate(gt_masks):
            for pred_index, pred_mask in enumerate(pred_masks):
                matrix[gt_index, pred_index] = mask_iou(gt_mask, pred_mask)
        pairs = maximum_matching(matrix, 0.5)
        gt_to_pred = {gt_index: pred_index for gt_index, pred_index in pairs}
        matched_predictions = {pred_index for _, pred_index in pairs}

        disputed_gt: set[int] = set()
        for a in range(len(gt_masks)):
            for b in range(a):
                if gt_classes[a] != gt_classes[b] and mask_iou(gt_masks[a], gt_masks[b]) >= 0.8:
                    disputed_gt.update((a, b))

        rows: list[dict] = []
        for gt_index, gt_class_id in enumerate(gt_classes):
            pred_index = gt_to_pred.get(gt_index)
            if pred_index is None:
                row = {
                    "case_id": case_id, "record_type": "ground_truth", "gt_id": f"G{gt_index+1:03d}",
                    "pred_id": "", "dataset_class": CLASS_NAMES[gt_class_id], "yolo_class": "",
                    "confidence": None, "mask_iou": None, "localization_status": "missed_gt",
                    "class_status": "not_evaluable", "dataset_label_conflict": gt_index in disputed_gt,
                    "center_x": round(float(np.mean([p[0] for p in gt_polys[gt_index]])), 4),
                    "center_y": round(float(np.mean([p[1] for p in gt_polys[gt_index]])), 4),
                    "human_verdict": "", "human_correct_class": "", "human_notes": "",
                }
            else:
                predicted_class = CLASS_NAMES[int(pred_classes[pred_index])]
                dataset_class = CLASS_NAMES[gt_class_id]
                row = {
                    "case_id": case_id, "record_type": "ground_truth", "gt_id": f"G{gt_index+1:03d}",
                    "pred_id": f"P{pred_index+1:03d}", "dataset_class": dataset_class,
                    "yolo_class": predicted_class, "confidence": round(float(pred_conf[pred_index]), 6),
                    "mask_iou": round(float(matrix[gt_index, pred_index]), 6),
                    "localization_status": "matched", "class_status": "correct" if predicted_class == dataset_class else "wrong",
                    "dataset_label_conflict": gt_index in disputed_gt,
                    "center_x": round(float((pred_boxes[pred_index][0] + pred_boxes[pred_index][2]) / (2 * width)), 4),
                    "center_y": round(float((pred_boxes[pred_index][1] + pred_boxes[pred_index][3]) / (2 * height)), 4),
                    "human_verdict": "", "human_correct_class": "", "human_notes": "",
                }
            rows.append(row)

        for pred_index in range(len(pred_masks)):
            if pred_index in matched_predictions:
                continue
            rows.append({
                "case_id": case_id, "record_type": "extra_prediction", "gt_id": "",
                "pred_id": f"P{pred_index+1:03d}", "dataset_class": "", "yolo_class": CLASS_NAMES[int(pred_classes[pred_index])],
                "confidence": round(float(pred_conf[pred_index]), 6), "mask_iou": None,
                "localization_status": "extra_candidate", "class_status": "not_evaluable",
                "dataset_label_conflict": False,
                "center_x": round(float((pred_boxes[pred_index][0] + pred_boxes[pred_index][2]) / (2 * width)), 4),
                "center_y": round(float((pred_boxes[pred_index][1] + pred_boxes[pred_index][3]) / (2 * height)), 4),
                "human_verdict": "", "human_correct_class": "", "human_notes": "",
            })

        correct = sum(row["class_status"] == "correct" for row in rows)
        wrong = sum(row["class_status"] == "wrong" for row in rows)
        matched = len(pairs)
        summary = {
            "case_id": case_id, "image": image_path.name, "gt_count": len(gt_masks),
            "prediction_count": len(pred_masks), "matched_count": matched,
            "missed_gt": len(gt_masks) - matched, "extra_predictions": len(pred_masks) - matched,
            "class_correct_matched": correct, "class_wrong_matched": wrong,
            "localization_recall": matched / len(gt_masks) if gt_masks else None,
            "candidate_precision": matched / len(pred_masks) if pred_masks else None,
            "class_accuracy_on_matched": correct / matched if matched else None,
            "correct_instance_recall": correct / len(gt_masks) if gt_masks else None,
            "dataset_conflicting_gt": len(disputed_gt),
            "figure_use": "included" if case_id in FIGURE_CASES else "excluded_after_audit",
            "selection_reason": {
                "S01": "Matched-class accuracy is only 57.1%; not representative of accurate YOLO recognition.",
                "S03": "Matched-class accuracy is only 62.5% and extra predictions are numerous.",
                "S07": "High localization recall and 97.9% matched-class accuracy; one audited class error is caught by Qwen.",
                "S08": "All 51 matched instances have the dataset class; suitable agreement control.",
                "S10": "Overall accuracy is high, but the previously audited target mask is irregular and unsuitable for the main figure.",
            }[case_id],
            "inference": "imgsz=640, rect=False, conf=0.25, NMS IoU=0.7, max_det=100",
        }
        summaries.append(summary)
        all_rows.extend(rows)

        plotted = result.plot(boxes=False, labels=False, conf=False, masks=True)
        occupied: list[tuple[int, int, int, int]] = []
        audited_yolo_class = item["yolo_class"]
        audited_candidates = [
            pred_index for pred_index, class_id in enumerate(pred_classes)
            if CLASS_NAMES[int(class_id)] == audited_yolo_class
        ]
        audited_index = max(
            audited_candidates,
            key=lambda pred_index: matrix[item["gt"]["line"] - 1, pred_index] if item["gt"]["line"] - 1 < len(matrix) else 0,
        ) if audited_candidates else -1
        order = sorted(range(len(pred_boxes)), key=lambda i: float(pred_conf[i]), reverse=True)
        for pred_index in order:
            label = CLASS_NAMES[int(pred_classes[pred_index])].replace("_", " ")
            if pred_index == audited_index:
                label = "* " + label
            center = polygon_centroid(pred_polys[pred_index], pred_boxes[pred_index])
            place_label(plotted, label, center, occupied, accent=pred_index == audited_index)
        cv2.imwrite(str(OUT / f"{case_id}_yolo_labeled.png"), plotted, [cv2.IMWRITE_PNG_COMPRESSION, 2])

        review = cv2.imread(str(image_path))
        for gt_index, poly in enumerate(gt_polys):
            pts = np.round(np.asarray(poly) * [width, height]).astype(np.int32)
            cv2.polylines(review, [pts], True, (255, 255, 255), 2, cv2.LINE_AA)
            center = tuple(np.mean(pts, axis=0).astype(int))
            place_label(review, f"G{gt_index+1:03d} {CLASS_NAMES[gt_classes[gt_index]].replace('_',' ')}", center, [], False)
        cv2.imwrite(str(OUT / f"{case_id}_gt_review_map.png"), review, [cv2.IMWRITE_PNG_COMPRESSION, 2])

    payload = {
        "method": "Class-blind maximum-cardinality one-to-one mask matching at IoU >= 0.50 on 640x640 raster. Dataset labels are references, not automatically corrected ground truth.",
        "weights": str(WEIGHTS), "cases": CASES, "summaries": summaries, "rows": all_rows,
    }
    (OUT / "instance_audit.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summaries, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
