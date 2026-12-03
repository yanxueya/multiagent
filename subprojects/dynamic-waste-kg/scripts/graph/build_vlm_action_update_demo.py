"""构建 VLM 复核与动作后场景更新的可审计离线示例。

该脚本不调用远程 VLM，也不声明真实机械臂执行。VLM 响应是固定夹具；
动作采用人工移除前后图的语义，用于验证 KG 状态迁移和导出接口。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wastekg import (
    KnowledgeGraph,
    SceneTransitionFeedback,
    VLMCallAudit,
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
from wastekg.perception.pure_qwen_verifier import Thresholds


THRESHOLDS = Thresholds(tp=0.02, tr=0.40, ta=0.80)


def _vlm_response(top_1: str, top_2: str, evidence: str) -> dict:
    return {
        "top_1_class": top_1,
        "top_2_class": top_2,
        "evidence_for_top_1": [evidence],
        "evidence_against_top_1": [],
    }


def build_demo() -> tuple[KnowledgeGraph, dict]:
    graph = KnowledgeGraph(id_namespace="paper_demo")
    seed_default_categories(graph)

    high_confidence = selective_qwen_to_vision_detection(
        temp_id="target_wood",
        yolo_class_name="wood",
        yolo_confidence=0.91,
        thresholds=THRESHOLDS,
        bbox_2d=(80, 60, 250, 260),
        mask_ref="fixture://before/wood_mask.png",
        crop_ref="fixture://before/wood_crop.png",
    )
    vlm_agreement = selective_qwen_to_vision_detection(
        temp_id="target_plastic",
        yolo_class_name="hard_plastic",
        yolo_confidence=0.63,
        thresholds=THRESHOLDS,
        response=_vlm_response("hard_plastic", "metal", "smooth rigid tubular object"),
        call_audit=VLMCallAudit(
            model_name="qwen_fixture",
            attempted=True,
            latency_ms=842.0,
            input_tokens=516,
            output_tokens=31,
        ),
        bbox_2d=(280, 90, 430, 300),
        mask_ref="fixture://before/hard_plastic_mask.png",
        crop_ref="fixture://before/hard_plastic_crop.png",
    )
    vlm_disagreement = selective_qwen_to_vision_detection(
        temp_id="target_paperboard",
        yolo_class_name="paperboard",
        yolo_confidence=0.57,
        thresholds=THRESHOLDS,
        response=_vlm_response("gypsum_board", "paperboard", "flat pale layered fragment"),
        call_audit=VLMCallAudit(
            model_name="qwen_fixture",
            attempted=True,
            latency_ms=915.0,
            input_tokens=524,
            output_tokens=34,
        ),
        bbox_2d=(450, 100, 610, 330),
        mask_ref="fixture://before/paperboard_mask.png",
        crop_ref="fixture://before/paperboard_crop.png",
    )
    detections = [item for item in (high_confidence, vlm_agreement, vlm_disagreement) if item is not None]
    before_result = graph.apply_observation(
        vision_packet_to_observation(
            VisionPacket(
                frame_id="scene_before_manual_removal",
                source="offline_fixture",
                detections=detections,
                metadata={
                    "rgb_ref": "fixture://scene_before_manual_removal.jpg",
                    "evidence_level": "logic_fixture_not_model_measurement",
                },
            )
        )
    )

    target_instance_id = before_result["resolved_ids"]["target_wood"]
    graph.apply_observation(
        vision_packet_to_observation(
            VisionPacket(
                frame_id="scene_after_manual_removal",
                source="offline_fixture",
                detections=[],
                metadata={
                    "rgb_ref": "fixture://scene_after_manual_removal.jpg",
                    "evidence_level": "logic_fixture_not_model_measurement",
                },
            )
        )
    )
    transition = apply_scene_transition_feedback(
        graph,
        SceneTransitionFeedback(
            before_scene_id="scene_before_manual_removal",
            after_scene_id="scene_after_manual_removal",
            target_instance_id=target_instance_id,
            transition_type="manual_removal",
            observed_outcome="removed",
            matching_method="manual_correspondence",
            change_summary={
                "target_present_before": True,
                "target_present_after": False,
                "operator_action": "removed_one_object_between_frames",
            },
        ),
    )
    summary = {
        "evidence_level": "logic_fixture_not_model_measurement",
        "thresholds": {"tp": THRESHOLDS.tp, "tr": THRESHOLDS.tr, "ta": THRESHOLDS.ta},
        "scene_count": len(graph.scenes),
        "instance_count": len(graph.instances),
        "event_counts": {
            event_type: sum(event.event_type == event_type for event in graph.events)
            for event_type in sorted({event.event_type for event in graph.events})
        },
        "states": {
            instance_id: {
                "category": graph.resolve_instance_category(instance_id),
                "recognition_status": instance.recognition_status,
                "vlm_consistency": instance.vlm_consistency,
                "task_status": instance.task_status,
                "attempt_count": instance.attempt_count,
            }
            for instance_id, instance in graph.instances.items()
        },
        "scene_transition": transition,
        "scientific_boundary": (
            "The demo validates state transitions and provenance only; it is not a VLM accuracy "
            "measurement or a physical robot-grasp experiment."
        ),
    }
    return graph, summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/kg_update_logic_demo_20260925"),
    )
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)

    graph, summary = build_demo()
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
    print(f"Exported to: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
