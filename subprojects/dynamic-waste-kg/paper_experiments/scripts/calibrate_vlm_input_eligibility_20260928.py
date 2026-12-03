"""Calibrate an observable VLM-input eligibility rule on public validation.

This script makes no model/API calls. Ground truth is used only after the
observable rule has been calculated, to report how well the rule enriches
class-agnostic one-to-one mask-IoU50 matches.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from analyze_class_agnostic_mask_nms import mask_nms_keep, maximum_cardinality_matches
from evaluate_shape_aware_confirmation_gate import geometry


ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "artifacts/waste10_full_C_validation_thresholds_20260923/public_cache.json"
OUT = ROOT / "artifacts/vlm_input_eligibility_calibration_20260928"
TP = 0.02
LOW, HIGH = 0.30, 0.90
NMS_IOU = 0.50
EDGE_MARGIN_AT_640 = 2.0
BANDS = ((.30, .40), (.40, .50), (.50, .60), (.60, .70), (.70, .80), (.80, .85), (.85, .90))


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def edge_margin_at_640(shape, prediction) -> float:
    height, width = map(float, shape)
    scale = 640.0 / max(height, width)
    points = prediction.get("mask_polygon") or []
    if points:
        xs = [float(p[0]) for p in points]
        ys = [float(p[1]) for p in points]
        margin = min(min(xs), min(ys), width - max(xs), height - max(ys))
    else:
        x1, y1, x2, y2 = map(float, prediction["bbox_xyxy"])
        margin = min(x1, y1, width - x2, height - y2)
    return max(0.0, margin * scale)


def summarize(rows, policy: str):
    chosen = [r for r in rows if r[policy]]
    matched = sum(r["localized"] for r in chosen)
    all_matched = sum(r["localized"] for r in rows)
    correct = sum(r["correct"] for r in chosen)
    return {
        "policy": policy,
        "selected": len(chosen),
        "localized": matched,
        "class_correct": correct,
        "candidate_localization_precision": matched / len(chosen) if chosen else None,
        "localized_candidate_retention": matched / all_matched if all_matched else None,
        "correct_candidate_retention": correct / sum(r["correct"] for r in rows) if rows else None,
    }


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"Refusing overwrite: {OUT}")
    cache = load(CACHE)
    rows = []
    for record in cache["records"]:
        predictions = record["predictions"]
        tp_keep = [i for i, p in enumerate(predictions) if float(p["confidence"]) >= TP]
        tp_keep.sort(key=lambda i: (-float(predictions[i]["confidence"]), i))
        matrix = np.asarray(record["mask_iou"], dtype=np.float32)
        selected_matrix = matrix[:, tp_keep] if tp_keep and matrix.size else np.zeros((len(record["gt_classes"]), len(tp_keep)))
        owner = {tp_keep[p]: g for g, p in maximum_cardinality_matches(selected_matrix)}
        nms_keep = set(mask_nms_keep(record, TP, NMS_IOU))
        names = record.get("class_names", cache["classes"])
        for index, prediction in enumerate(predictions):
            confidence = float(prediction["confidence"])
            if not (LOW <= confidence < HIGH):
                continue
            geom = geometry(record["shape"], prediction)
            gt = owner.get(index)
            localized = gt is not None
            correct = localized and prediction["class"] == names[str(record["gt_classes"][gt])]
            margin = edge_margin_at_640(record["shape"], prediction)
            shape = bool(geom["shape_eligible"])
            nms = index in nms_keep
            edge = margin >= EDGE_MARGIN_AT_640
            rows.append({
                "image": record["image"], "candidate": int(prediction["candidate"]),
                "confidence": confidence, "yolo_class": prediction["class"],
                "bbox_xyxy": prediction["bbox_xyxy"], "localized": localized,
                "correct": correct, "shape_eligible": shape, "nms05_keep": nms,
                "edge_complete_2px": edge, "edge_margin_at_640": margin,
                "p_all": True,
                "p_nms05": nms,
                "p_shape": shape,
                "p_shape_nms05": shape and nms,
                "p_shape_nms05_edge2": shape and nms and edge,
            })
    policies = ["p_all", "p_nms05", "p_shape", "p_shape_nms05", "p_shape_nms05_edge2"]
    result = {
        "status": "validation-only observable eligibility calibration; no VLM/API calls",
        "source_cache": str(CACHE), "tp_for_fixed_matching": TP,
        "candidate_scope": f"{LOW:.2f}<=confidence<{HIGH:.2f}",
        "matching": "class-agnostic one-to-one maximum-cardinality mask IoU>=0.50 on the full C>=Tp population, fixed before E",
        "observable_components": {
            "shape": "short side@640>=64 OR aspect>=3 and long side@640>=128 and predicted mask area@640>=1024",
            "duplicate": f"confidence-descending class-agnostic predicted-mask NMS at IoU {NMS_IOU:.2f}",
            "edge": f"predicted mask boundary margin at 640 scale >= {EDGE_MARGIN_AT_640:.1f}px",
        },
        "policies": [summarize(rows, p) for p in policies],
        "bands": [], "items": rows,
    }
    for low, high in BANDS:
        band_rows = [r for r in rows if low <= r["confidence"] < high]
        result["bands"].append({
            "band": f"{low:.2f}-{high:.2f}",
            "all": summarize(band_rows, "p_all"),
            "shape_nms05": summarize(band_rows, "p_shape_nms05"),
            "shape_nms05_edge2": summarize(band_rows, "p_shape_nms05_edge2"),
        })
    OUT.mkdir(parents=True)
    (OUT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"policies": result["policies"], "bands": result["bands"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
