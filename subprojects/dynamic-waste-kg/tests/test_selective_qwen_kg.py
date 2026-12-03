"""验证冻结三阈值纯 Qwen 主线写入知识图谱的状态语义。"""

import unittest

from wastekg import (
    KnowledgeGraph,
    VLMCallAudit,
    VisionPacket,
    seed_default_categories,
    selective_qwen_to_vision_detection,
    vision_packet_to_observation,
)
from wastekg.perception.pure_qwen_verifier import Thresholds


THRESHOLDS = Thresholds(tp=0.02, tr=0.40, ta=0.80)


def response(top_1: str, top_2: str = "tile") -> dict:
    return {
        "top_1_class": top_1,
        "top_2_class": top_2,
        "evidence_for_top_1": ["rough granular broken surface"],
        "evidence_against_top_1": [],
    }


class SelectiveQwenKGTests(unittest.TestCase):
    def setUp(self) -> None:
        self.graph = KnowledgeGraph()
        seed_default_categories(self.graph)

    def write(self, detection):
        packet = VisionPacket(frame_id="scene_001", source="unit", detections=[detection])
        return self.graph.apply_observation(vision_packet_to_observation(packet))

    def test_below_tp_candidate_does_not_enter_graph(self) -> None:
        detection = selective_qwen_to_vision_detection(
            temp_id="d0", yolo_class_name="wood", yolo_confidence=0.01,
            thresholds=THRESHOLDS,
        )
        self.assertIsNone(detection)

    def test_high_confidence_yolo_is_confirmed_without_vlm_event(self) -> None:
        detection = selective_qwen_to_vision_detection(
            temp_id="d1", yolo_class_name="wood", yolo_confidence=0.91,
            thresholds=THRESHOLDS,
        )
        self.assertIsNotNone(detection)
        self.write(detection)
        instance = self.graph.instances["wood_01"]
        self.assertEqual(instance.recognition_status, "accepted")
        self.assertEqual(instance.vlm_consistency, "not_checked")
        self.assertIn(("wood_01", "CONFIRMED_AS", "wood"), self.graph.edges)
        self.assertFalse(any(event.event_type == "VLMReviewEvent" for event in self.graph.events))

    def test_top1_agreement_confirms_original_yolo_class_and_records_audit(self) -> None:
        detection = selective_qwen_to_vision_detection(
            temp_id="d2", yolo_class_name="brick", yolo_confidence=0.60,
            thresholds=THRESHOLDS,
            response=response("mineral_aggregate"),
            call_audit=VLMCallAudit(
                model_name="qwen-test", attempted=True, latency_ms=1234.0,
                input_tokens=810, output_tokens=42,
            ),
        )
        self.write(detection)
        instance = self.graph.instances["mineral_aggregate_01"]
        self.assertEqual(instance.recognition_status, "accepted")
        self.assertEqual(instance.vlm_consistency, "agree")
        self.assertIn((instance.instance_id, "CONFIRMED_AS", "mineral_aggregate"), self.graph.edges)
        event = next(event for event in self.graph.events if event.event_type == "VLMReviewEvent")
        self.assertEqual(event.attributes["agreement"], "agree")
        self.assertEqual(event.attributes["top_1_class"], "mineral_aggregate")
        self.assertEqual(event.attributes["model_name"], "qwen-test")
        self.assertEqual(event.attributes["input_tokens"], 810)

    def test_top1_disagreement_requires_review_but_is_not_unknown(self) -> None:
        detection = selective_qwen_to_vision_detection(
            temp_id="d3", yolo_class_name="wood", yolo_confidence=0.60,
            thresholds=THRESHOLDS,
            response=response("metal"),
            call_audit=VLMCallAudit(model_name="qwen-test", attempted=True),
        )
        self.write(detection)
        instance = self.graph.instances["wood_01"]
        self.assertEqual(instance.recognition_status, "review_required")
        self.assertEqual(instance.vlm_consistency, "disagree")
        self.assertEqual(instance.current_handling_policy, "human_review_required")
        self.assertNotIn((instance.instance_id, "CONFIRMED_AS", "wood"), self.graph.edges)
        self.assertFalse(self.graph.unknown_samples)

    def test_failed_or_invalid_response_requires_review_and_remains_auditable(self) -> None:
        detection = selective_qwen_to_vision_detection(
            temp_id="d4", yolo_class_name="glass", yolo_confidence=0.60,
            thresholds=THRESHOLDS,
            response=None,
            call_audit=VLMCallAudit(
                model_name="qwen-test", attempted=True, error_type="TimeoutError"
            ),
        )
        self.write(detection)
        instance = self.graph.instances["glass_01"]
        self.assertEqual(instance.recognition_status, "review_required")
        self.assertEqual(instance.vlm_consistency, "invalid")
        event = next(event for event in self.graph.events if event.event_type == "VLMReviewEvent")
        self.assertFalse(event.attributes["response_valid"])
        self.assertEqual(event.attributes["agreement"], "invalid")
        self.assertFalse(self.graph.unknown_samples)


if __name__ == "__main__":
    unittest.main()
