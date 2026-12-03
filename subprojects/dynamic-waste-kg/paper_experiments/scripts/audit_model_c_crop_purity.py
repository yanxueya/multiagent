"""Audit how much annotated non-target material appears in cached Qwen crops.

This is an offline GT-based crop-composition diagnostic. It cannot establish
perceptual single-object validity or be used as a deployment-time gate.
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/waste10_full_C_vlm_probability_recalibration_20260923"
CACHE = ROOT / "artifacts/waste10_full_C_validation_thresholds_20260923/public_cache.json"


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def crop_box(box: list[float], shape: list[int]) -> tuple[int, int, int, int]:
    height, width = shape
    x1, y1, x2, y2 = map(float, box)
    bw, bh = max(1.0, x2 - x1), max(1.0, y2 - y1)
    return (
        max(0, math.floor(x1 - 0.30 * bw)),
        max(0, math.floor(y1 - 0.30 * bh)),
        min(width, math.ceil(x2 + 0.30 * bw)),
        min(height, math.ceil(y2 + 0.30 * bh)),
    )


def clip(points: list[tuple[float, float]], axis: int, bound: float, keep_above: bool):
    if not points:
        return []

    def inside(point):
        return point[axis] >= bound if keep_above else point[axis] <= bound

    def meet(a, b):
        fraction = (bound - a[axis]) / (b[axis] - a[axis])
        return (a[0] + fraction * (b[0] - a[0]), a[1] + fraction * (b[1] - a[1]))

    result = []
    previous = points[-1]
    for current in points:
        was_in, is_in = inside(previous), inside(current)
        if was_in != is_in:
            result.append(meet(previous, current))
        if is_in:
            result.append(current)
        previous = current
    return result


def visible_area(points: list[tuple[float, float]], box: tuple[int, int, int, int]) -> float:
    x1, y1, x2, y2 = box
    for axis, bound, keep_above in ((0, x1, True), (0, x2, False), (1, y1, True), (1, y2, False)):
        points = clip(points, axis, bound, keep_above)
        if len(points) < 3:
            return 0.0
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))) / 2


def labels(path: Path, shape: list[int]):
    height, width = shape
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = tuple(map(float, line.split()))
        if len(parts) < 7 or (len(parts) - 1) % 2:
            raise ValueError(f"Invalid segmentation row: {path}")
        rows.append((int(parts[0]), [(parts[i] * width, parts[i + 1] * height) for i in range(1, len(parts), 2)]))
    return rows


def summarize(items: list[dict]) -> dict:
    if not items:
        return {}
    valid = [x for x in items if x["aligned_gt_rows"] and x["best_mask_iou"] >= 0.5]
    return {
        "sample_candidates": len(items),
        "aligned_gt_rows": sum(x["aligned_gt_rows"] for x in items),
        "localized_iou_ge_0_5_with_aligned_gt": len(valid),
        "crop_contains_another_annotated_polygon": sum(x["other_gt_visible_area"] > 0 for x in valid),
        "other_gt_area_ge_10pct_target_area": sum(x["other_gt_visible_area"] >= 0.1 * x["target_gt_visible_area"] for x in valid),
        "other_gt_area_ge_25pct_target_area": sum(x["other_gt_visible_area"] >= 0.25 * x["target_gt_visible_area"] for x in valid),
        "other_gt_area_ge_50pct_target_area": sum(x["other_gt_visible_area"] >= 0.5 * x["target_gt_visible_area"] for x in valid),
        "target_gt_area_less_than_half_annotated_area_in_crop": sum(x["target_gt_area_share"] < 0.5 for x in valid),
    }


def main() -> None:
    manifest = read(ART / "manifest.json")
    cache = read(CACHE)
    records = {r["image"]: r for r in cache["records"]}
    data_dir = Path(cache["dataset"])
    groups: dict[str, list[dict]] = defaultdict(list)
    items = []
    for item in manifest["items"]:
        record = records[item["image"]]
        predictions = {int(p["candidate"]): p for p in record["predictions"]}
        prediction = predictions[int(item["candidate"])]
        gt_rows = labels(data_dir / "labels" / "val" / f"{Path(item['image']).stem}.txt", record["shape"])
        row_order_matches_cache = (
            len(gt_rows) == len(record["gt_classes"])
            and [row[0] for row in gt_rows] == [int(c) for c in record["gt_classes"]]
        )
        matrix = record["mask_iou"]
        pred_index = next(i for i, pred in enumerate(record["predictions"]) if int(pred["candidate"]) == int(item["candidate"]))
        best_gt = max(range(len(matrix)), key=lambda g: matrix[g][pred_index]) if matrix else None
        best_iou = float(matrix[best_gt][pred_index]) if best_gt is not None else 0.0
        result = {
            "id": item["id"], "image": item["image"], "candidate": item["candidate"],
            "confidence_band": item["confidence_band"], "best_mask_iou": best_iou,
            "aligned_gt_rows": row_order_matches_cache,
        }
        if row_order_matches_cache and best_gt is not None:
            box = crop_box(prediction["bbox_xyxy"], record["shape"])
            areas = [visible_area(points, box) for _, points in gt_rows]
            target_area = areas[best_gt]
            others = sum(area for index, area in enumerate(areas) if index != best_gt)
            result.update({
                "crop_box_xyxy": box,
                "target_gt_visible_area": target_area,
                "other_gt_visible_area": others,
                "other_gt_visible_count": sum(area > 0 for index, area in enumerate(areas) if index != best_gt),
                "target_gt_area_share": target_area / (target_area + others) if target_area + others else None,
            })
        items.append(result)
        groups[item["confidence_band"]].append(result)
    out = {
        "status": "offline GT polygon crop-composition proxy; not proof of single-object perception",
        "protocol": "Existing 30%-expanded rectangular crop; clip original annotated GT polygons to crop; best GT from cached mask IoU. GT rows must align exactly with cached class order. Area can double-count overlapping masks.",
        "overall": summarize(items),
        "by_confidence_band": {key: summarize(value) for key, value in groups.items()},
        "items": items,
    }
    path = ART / "crop_purity_gt_proxy_audit.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "items"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
