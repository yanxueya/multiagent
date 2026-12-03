"""Export a target-focused KG transition from one measured E4 image pair."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wastekg import (  # noqa: E402
    KnowledgeGraph,
    SceneTransitionFeedback,
    VisionPacket,
    apply_scene_transition_feedback,
    graph_events_to_jsonl,
    graph_to_json_snapshot,
    graph_to_mermaid,
    graph_to_neo4j_cypher,
    seed_default_categories,
    selective_qwen_to_vision_detection,
    vision_packet_to_observation,
)
from wastekg.perception.pure_qwen_verifier import Thresholds  # noqa: E402


THRESHOLDS = Thresholds(tp=0.02, tr=0.40, ta=0.80)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--capture-root", type=Path, required=True)
    parser.add_argument("--pair-id", default="comparison_scene_001_20260717_003218")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    rows = list(csv.DictReader((args.results / "target_transition_results.csv").open(encoding="utf-8-sig")))
    row = next(item for item in rows if item["pair_id"] == args.pair_id)
    if row["intended_transition"] != "removed":
        raise ValueError("The measured KG demo requires a removal pair")
    if row["target_transition_detected"] != "True":
        raise ValueError("The selected target does not have a measured removed transition")

    records = json.loads(
        (args.results / args.pair_id / "before_yolo_records.json").read_text(encoding="utf-8")
    )
    record = next(item for item in records if item["temp_id"] == row["target_detection_id"])
    bbox = record.get("bbox_xyxy") or record.get("metadata", {}).get("bbox_xyxy")
    polygon = record.get("mask_polygon") or record.get("boundary_points") or []
    before_rgb = (args.capture_root / args.pair_id / "rgb/C0_fixed_scene.jpg").resolve()
    after_rgb = (args.capture_root / args.pair_id / "rgb/C1_variant_scene.jpg").resolve()

    detection = selective_qwen_to_vision_detection(
        temp_id=row["target_detection_id"],
        yolo_class_name=row["target_yolo_class"],
        yolo_confidence=float(row["target_yolo_confidence"]),
        thresholds=THRESHOLDS,
        bbox_2d=tuple(float(value) for value in bbox),
        mask_ref=str((args.results / args.pair_id / "before_yolo_records.json").resolve()),
        crop_ref=str(before_rgb),
    )
    if detection is None:
        raise RuntimeError("Selected target fell below the frozen candidate threshold")
    detection.mask_polygon = [(float(x), float(y)) for x, y in polygon]
    detection.metadata.update(
        {
            "evidence_level": "measured_model_c_target_projection",
            "pair_id": args.pair_id,
            "target_route": row["target_route"],
        }
    )

    graph = KnowledgeGraph(id_namespace="e4_measured")
    seed_default_categories(graph)
    before_scene_id = f"{args.pair_id}:C0"
    after_scene_id = f"{args.pair_id}:C1"
    before_result = graph.apply_observation(
        vision_packet_to_observation(
            VisionPacket(
                frame_id=before_scene_id,
                source="model_c_e4_rgb_measurement",
                detections=[detection],
                metadata={
                    "rgb_ref": str(before_rgb),
                    "projection": "action_target_only",
                    "full_scene_detection_count": len(records),
                },
            )
        )
    )
    target_instance_id = before_result["resolved_ids"][row["target_detection_id"]]
    graph.apply_observation(
        vision_packet_to_observation(
            VisionPacket(
                frame_id=after_scene_id,
                source="model_c_e4_rgb_measurement",
                detections=[],
                metadata={
                    "rgb_ref": str(after_rgb),
                    "projection": "action_target_only",
                    "target_geometric_match": False,
                },
            )
        )
    )
    transition = apply_scene_transition_feedback(
        graph,
        SceneTransitionFeedback(
            before_scene_id=before_scene_id,
            after_scene_id=after_scene_id,
            target_instance_id=target_instance_id,
            transition_type="manual_removal",
            observed_outcome="removed",
            matching_method="mask_iou",
            change_summary={
                "temporal_iou_threshold": 0.30,
                "target_correspondence": "manual_visual_audit",
                "target_transition_detected": True,
                "rgb_only": True,
                "physical_robot_attempt": False,
            },
        ),
    )

    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    summary = {
        "pair_id": args.pair_id,
        "target_instance_id": target_instance_id,
        "yolo_class": row["target_yolo_class"],
        "yolo_confidence": float(row["target_yolo_confidence"]),
        "target_route": row["target_route"],
        "task_status_after_transition": graph.instances[target_instance_id].task_status,
        "attempt_count": graph.instances[target_instance_id].attempt_count,
        "scene_transition": transition,
        "evidence_boundary": (
            "Measured RGB/model-C target projection with manual target correspondence; "
            "not a robot execution or autonomous target-discovery result."
        ),
    }
    (output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (output / "graph_snapshot.json").write_text(
        json.dumps(graph_to_json_snapshot(graph), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (output / "events.jsonl").write_text(graph_events_to_jsonl(graph) + "\n", encoding="utf-8")
    (output / "graph.mmd").write_text(graph_to_mermaid(graph) + "\n", encoding="utf-8")
    (output / "neo4j_import.cypher").write_text(
        "\n".join(graph_to_neo4j_cypher(graph)) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
