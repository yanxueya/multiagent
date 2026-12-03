"""Analyze class-agnostic mask NMS on an existing YOLO candidate cache.

This is an offline validation diagnostic.  It does not rerun YOLO, call a VLM,
or change the frozen three-threshold runtime.  The input cache must contain
per-image predicted polygons and the precomputed prediction-to-GT mask-IoU
matrix produced by the model-C cache scripts.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np


RASTER_SIZE = 320


def polygon_mask(points, width: int, height: int) -> np.ndarray:
    mask = np.zeros((RASTER_SIZE, RASTER_SIZE), dtype=np.uint8)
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


def mask_nms_keep(record: dict, confidence_floor: float, nms_iou: float) -> list[int]:
    height, width = map(int, record["shape"])
    selected = [
        index
        for index, prediction in enumerate(record["predictions"])
        if float(prediction["confidence"]) >= confidence_floor
    ]
    selected.sort(
        key=lambda index: (-float(record["predictions"][index]["confidence"]), index)
    )
    masks = {
        index: polygon_mask(record["predictions"][index]["mask_polygon"], width, height)
        for index in selected
    }
    areas = {index: int(masks[index].sum()) for index in selected}
    kept: list[int] = []
    for index in selected:
        suppress = False
        for previous in kept:
            intersection = int(np.logical_and(masks[index], masks[previous]).sum())
            if not intersection:
                continue
            union = areas[index] + areas[previous] - intersection
            if union and intersection / union >= nms_iou:
                suppress = True
                break
        if not suppress:
            kept.append(index)
    return kept


def mask_nms_keep_precomputed(
    selected: list[int],
    pairwise_iou: dict[tuple[int, int], float],
    nms_iou: float,
) -> list[int]:
    kept: list[int] = []
    for index in selected:
        suppress = any(
            pairwise_iou.get((min(index, previous), max(index, previous)), 0.0)
            >= nms_iou
            for previous in kept
        )
        if not suppress:
            kept.append(index)
    return kept


def pairwise_mask_iou(
    selected: list[int], masks: dict[int, np.ndarray], areas: dict[int, int], minimum: float
) -> dict[tuple[int, int], float]:
    boxes = {}
    for index in selected:
        ys, xs = np.nonzero(masks[index])
        boxes[index] = None if not len(xs) else (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
    output: dict[tuple[int, int], float] = {}
    for position, left in enumerate(selected):
        left_box = boxes[left]
        if left_box is None or areas[left] == 0:
            continue
        for right in selected[position + 1 :]:
            right_box = boxes[right]
            if right_box is None or areas[right] == 0:
                continue
            x1 = max(left_box[0], right_box[0])
            y1 = max(left_box[1], right_box[1])
            x2 = min(left_box[2], right_box[2])
            y2 = min(left_box[3], right_box[3])
            box_intersection = max(0, x2 - x1) * max(0, y2 - y1)
            max_intersection = min(box_intersection, areas[left], areas[right])
            max_union = areas[left] + areas[right] - max_intersection
            if not max_union or max_intersection / max_union < minimum:
                continue
            intersection = int(np.logical_and(masks[left], masks[right]).sum())
            union = areas[left] + areas[right] - intersection
            if union:
                output[(min(left, right), max(left, right))] = intersection / union
    return output


def evaluate(
    records: list[dict],
    class_names: dict,
    confidence_floor: float,
    nms_iou: float | None,
) -> dict:
    gt_total = candidate_total = matched_total = correct_total = 0
    suppressed_total = 0
    for record in records:
        baseline = [
            index
            for index, prediction in enumerate(record["predictions"])
            if float(prediction["confidence"]) >= confidence_floor
        ]
        selected = baseline if nms_iou is None else mask_nms_keep(
            record, confidence_floor, nms_iou
        )
        suppressed_total += len(baseline) - len(selected)
        matrix = np.asarray(record["mask_iou"], dtype=np.float32)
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
            == record.get("class_names", class_names)[str(record["gt_classes"][gt_index])]
            for gt_index, local_pred in pairs
        )
    return {
        "mask_nms_iou": nms_iou,
        "confidence_floor": confidence_floor,
        "gt": gt_total,
        "candidates": candidate_total,
        "suppressed": suppressed_total,
        "matched": matched_total,
        "class_correct": correct_total,
        "unmatched_candidates": candidate_total - matched_total,
        "mask_recall_at_iou50": matched_total / gt_total if gt_total else None,
        "candidate_match_fraction": matched_total / candidate_total if candidate_total else None,
        "correctly_classified_gt_recall": correct_total / gt_total if gt_total else None,
        "correct_output_fraction": correct_total / candidate_total if candidate_total else None,
    }


def evaluate_grid(
    records: list[dict],
    class_names: dict,
    confidence_floor: float,
    nms_grid: list[float],
) -> list[dict]:
    thresholds: list[float | None] = [None, *nms_grid]
    totals = {
        threshold: {
            "gt": 0,
            "candidates": 0,
            "suppressed": 0,
            "matched": 0,
            "class_correct": 0,
            "route_candidates": {"below_tr": 0, "vlm_review": 0, "direct_accept": 0},
        }
        for threshold in thresholds
    }
    for record in records:
        height, width = map(int, record["shape"])
        baseline = [
            index
            for index, prediction in enumerate(record["predictions"])
            if float(prediction["confidence"]) >= confidence_floor
        ]
        baseline.sort(
            key=lambda index: (-float(record["predictions"][index]["confidence"]), index)
        )
        masks = {
            index: polygon_mask(record["predictions"][index]["mask_polygon"], width, height)
            for index in baseline
        }
        areas = {index: int(masks[index].sum()) for index in baseline}
        pairwise_iou = pairwise_mask_iou(baseline, masks, areas, min(nms_grid))
        selections = {None: baseline}
        selections.update(
            {
                threshold: mask_nms_keep_precomputed(baseline, pairwise_iou, threshold)
                for threshold in nms_grid
            }
        )
        matrix = np.asarray(record["mask_iou"], dtype=np.float32)
        names = record.get("class_names", class_names)
        for threshold, selected in selections.items():
            selected_matrix = (
                matrix[:, selected]
                if selected
                else np.zeros((len(record["gt_classes"]), 0), dtype=np.float32)
            )
            pairs = maximum_cardinality_matches(selected_matrix)
            total = totals[threshold]
            total["gt"] += len(record["gt_classes"])
            total["candidates"] += len(selected)
            total["suppressed"] += len(baseline) - len(selected)
            total["matched"] += len(pairs)
            for index in selected:
                confidence = float(record["predictions"][index]["confidence"])
                route = (
                    "below_tr"
                    if confidence < 0.40
                    else "vlm_review"
                    if confidence < 0.80
                    else "direct_accept"
                )
                total["route_candidates"][route] += 1
            total["class_correct"] += sum(
                record["predictions"][selected[local_pred]]["class"]
                == names[str(record["gt_classes"][gt_index])]
                for gt_index, local_pred in pairs
            )
    rows = []
    for threshold in thresholds:
        total = totals[threshold]
        gt_total = total["gt"]
        candidate_total = total["candidates"]
        matched_total = total["matched"]
        correct_total = total["class_correct"]
        rows.append(
            {
                "mask_nms_iou": threshold,
                "confidence_floor": confidence_floor,
                **total,
                "unmatched_candidates": candidate_total - matched_total,
                "mask_recall_at_iou50": matched_total / gt_total if gt_total else None,
                "candidate_match_fraction": matched_total / candidate_total if candidate_total else None,
                "correctly_classified_gt_recall": correct_total / gt_total if gt_total else None,
                "correct_output_fraction": correct_total / candidate_total if candidate_total else None,
            }
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--confidence-floor", type=float, default=0.02)
    parser.add_argument(
        "--nms-grid", type=float, nargs="+", default=[0.50, 0.60, 0.70, 0.80, 0.90]
    )
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(f"Refusing overwrite: {args.out}")
    cache = json.loads(args.cache.read_text(encoding="utf-8"))
    rows = evaluate_grid(
        cache["records"], cache["classes"], args.confidence_floor, args.nms_grid
    )
    result = {
        "status": "offline validation diagnostic; no training, VLM calls, or threshold changes",
        "source_cache": str(args.cache.resolve()),
        "source_split": cache.get("split"),
        "source_weights_sha256": cache.get("weights_sha256"),
        "candidate_input": "predictions already surviving the source class-aware box NMS",
        "postprocess": "confidence-descending class-agnostic mask-IoU NMS at 320x320",
        "selection_rule": "select NMS threshold on validation only; test is evaluation only",
        "rows": rows,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
