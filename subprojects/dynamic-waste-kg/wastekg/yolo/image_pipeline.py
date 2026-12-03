"""将 Ultralytics 图像预测结果转换为感知记录。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple


def _to_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if hasattr(value, "cpu"):
        value = value.cpu()
    if hasattr(value, "numpy"):
        value = value.numpy()
    if hasattr(value, "tolist"):
        return value.tolist()
    return list(value)


def _mask_to_points(mask: Any) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    for point in _to_list(mask):
        if len(point) >= 2:
            points.append((float(point[0]), float(point[1])))
    return points


def records_from_yolo_result(result: Any, *, max_detections: Optional[int] = None) -> List[Dict[str, Any]]:
    """把 Ultralytics 单张图片预测结果转换为本项目图谱可接收的 yolo_records。"""

    boxes = getattr(result, "boxes", None)
    if boxes is None:
        return []

    class_ids = _to_list(getattr(boxes, "cls", []))
    confidences = _to_list(getattr(boxes, "conf", []))
    xyxy_values = _to_list(getattr(boxes, "xyxy", []))
    mask_values = _to_list(getattr(getattr(result, "masks", None), "xy", []))
    names = getattr(result, "names", {})

    records: List[Dict[str, Any]] = []
    ordered_indices = list(range(len(class_ids)))
    ordered_indices.sort(key=lambda item: float(confidences[item]), reverse=True)
    if max_detections is not None:
        ordered_indices = ordered_indices[:max(0, int(max_detections))]

    for output_index, index in enumerate(ordered_indices):
        class_id = class_ids[index]
        bbox = [float(value) for value in xyxy_values[index]]
        x1, y1, x2, y2 = bbox[:4]
        center_x = (x1 + x2) / 2.0
        center_y = (y1 + y2) / 2.0
        class_name = names.get(int(class_id), str(int(class_id))) if isinstance(names, dict) else str(int(class_id))
        mask_polygon = _mask_to_points(mask_values[index]) if index < len(mask_values) else []
        records.append(
            {
                "temp_id": f"det_{output_index + 1:03d}",
                "yolo_class_name": class_name,
                "yolo_confidence": float(confidences[index]),
                "bbox_xyxy": bbox,
                "mask_polygon": mask_polygon,
                "boundary_points": mask_polygon,
                "visible_area_ratio": 1.0,
                "occlusion_state": "unknown",
                "metadata": {
                    **candidate_score_metadata(result, index),
                    "bbox_xyxy": bbox,
                    "pixel_center_xy": [center_x, center_y],
                    "note": "single RGB image demo; z=0 because no RealSense depth is available",
                },
            }
        )
    return records


def partition_actionable_records(
    records: Sequence[Dict[str, Any]],
    *,
    image_shape: Tuple[int, int],
    min_short_side_at_640: float = 64.0,
) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Split candidates with the same visual-size proxy used by dataset filtering.

    ``image_shape`` is ``(height, width)``.  Ignored records remain available for
    audit, but should not be sent to VLM review or robot action planning.
    """

    import cv2
    import numpy as np

    if min_short_side_at_640 <= 0:
        raise ValueError("min_short_side_at_640 must be positive")
    height, width = image_shape
    if height <= 0 or width <= 0:
        raise ValueError("image_shape values must be positive")
    scale = min(640.0 / width, 640.0 / height)
    actionable: List[Dict[str, Any]] = []
    ignored: List[Dict[str, Any]] = []
    for record in records:
        points = record.get("mask_polygon") or []
        if len(points) >= 3:
            array = np.asarray(points, dtype=np.float32)
            short_side = float(min(cv2.minAreaRect(array)[1]))
            measurement = "mask_min_area_rect"
        else:
            x1, y1, x2, y2 = record["bbox_xyxy"][:4]
            short_side = float(min(max(0.0, x2 - x1), max(0.0, y2 - y1)))
            measurement = "bbox_fallback"
        short_side_640 = short_side * scale
        annotated = {**record, "metadata": dict(record.get("metadata", {}))}
        annotated["metadata"].update({
            "short_side_at_640": short_side_640,
            "actionability_measurement": measurement,
            "actionability_threshold": min_short_side_at_640,
        })
        if short_side_640 < min_short_side_at_640:
            annotated["metadata"]["actionability_status"] = "non_actionable_small"
            ignored.append(annotated)
        else:
            annotated["metadata"]["actionability_status"] = "actionable_visual_size"
            actionable.append(annotated)
    return actionable, ignored


def candidate_score_metadata(result: Any, index: int) -> dict[str, Any]:
    """Retain same-anchor class evidence without importing the GPU runtime."""
    all_scores = getattr(result, 'candidate_class_scores', None)
    if all_scores is None:
        return {}
    ids = result.candidate_anchor_indices
    if len(all_scores) != len(result.boxes) or len(ids) != len(result.boxes):
        raise ValueError('Candidate scores and boxes are not aligned')
    scores = all_scores[index]
    names = result.names
    if len(scores) != len(names):
        raise ValueError('Candidate class vector does not match taxonomy')
    top = sorted(range(len(scores)), key=lambda c: (-scores[c], c))[:3]
    return {
        'anchor_index': int(ids[index]),
        'class_scores': [float(s) for s in scores],
        'class_score_names': [names[c] for c in range(len(scores))],
        'top3': [{'class_id': c, 'class_name': names[c], 'score': float(scores[c])} for c in top],
        'score_semantics': 'independent_sigmoid_not_calibrated_probabilities',
        'score_provenance': 'same_pre_nms_anchor_with_native_nms_and_nonempty_mask_filter',
    }
