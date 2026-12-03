"""提供知识图谱演示命令行入口。"""

from __future__ import annotations

import argparse
import json
from typing import Any, Dict

from wastekg.core.knowledge_base import seed_default_categories
from wastekg.graph.query import build_planning_context
from wastekg.graph.store import KnowledgeGraph
from wastekg.graph.exporters import stabilize_event_ids
from wastekg.interfaces.contracts import VisionPacket, vision_packet_to_observation
from wastekg.interfaces.selective_qwen import VLMCallAudit, selective_qwen_to_vision_detection
from wastekg.perception.pure_qwen_verifier import Thresholds


def build_demo_graph() -> KnowledgeGraph:
    # 这是一个最小演示图谱，用来帮助你理解“长期知识 + 短期记忆 + 关系”的整体结构。
    graph = KnowledgeGraph()
    seed_default_categories(graph)

    thresholds = Thresholds(tp=0.02, tr=0.40, ta=0.80)
    detections = [
        selective_qwen_to_vision_detection(
            temp_id="t1", yolo_class_name="wood", yolo_confidence=0.91,
            thresholds=thresholds,
        ),
        selective_qwen_to_vision_detection(
            temp_id="t2", yolo_class_name="metal", yolo_confidence=0.62,
            thresholds=thresholds,
            response={
                "top_1_class": "metal", "top_2_class": "hard_plastic",
                "evidence_for_top_1": ["folded reflective sheet edge"],
                "evidence_against_top_1": [],
            },
            call_audit=VLMCallAudit(
                model_name="qwen-demo", attempted=True, latency_ms=1380.0,
                input_tokens=820, output_tokens=46,
            ),
        ),
        selective_qwen_to_vision_detection(
            temp_id="t3", yolo_class_name="foam", yolo_confidence=0.57,
            thresholds=thresholds,
            response={
                "top_1_class": "hard_plastic", "top_2_class": "foam",
                "evidence_for_top_1": ["shape-retaining manufactured surface"],
                "evidence_against_top_1": ["cellular texture is not visible"],
            },
            call_audit=VLMCallAudit(
                model_name="qwen-demo", attempted=True, latency_ms=1450.0,
                input_tokens=805, output_tokens=51,
            ),
        ),
        selective_qwen_to_vision_detection(
            temp_id="t4", yolo_class_name="paperboard", yolo_confidence=0.18,
            thresholds=thresholds,
        ),
    ]
    packet = VisionPacket(
        frame_id="demo_frame_001",
        source="demo_sensor",
        detections=[detection for detection in detections if detection is not None],
        metadata={"rgb_ref": "demo/rgb_001.png"},
    )
    observation = vision_packet_to_observation(packet)
    graph.apply_observation(observation)
    stabilize_event_ids(graph, namespace="demo_frame_001")
    return graph


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Dynamic waste knowledge graph demo")
    parser.add_argument("--json", action="store_true", help="Print the graph snapshot as JSON")
    parser.add_argument("--task", default="", help="Optional task label for planning-context extraction")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    graph = build_demo_graph()
    context = build_planning_context(
        graph,
        task={"name": args.task} if args.task else {},
    )
    if args.json:
        print(json.dumps({"graph": graph.to_dict(), "planning_context": context}, ensure_ascii=False, indent=2))
        return 0

    print("Dynamic Waste Knowledge Graph Demo")
    print(f"Categories: {len(graph.categories)}")
    print(f"Instances: {len(graph.instances)}")
    print(f"Relations: {len(graph.edges)}")
    print(f"Events: {len(graph.events)}")
    print("Top planning candidates:")
    for item in context["candidates"]:
        print(f"- {item['instance_id']} | {item['candidate_class']} | executable={item['can_attempt_now']} | status={item['task_status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
