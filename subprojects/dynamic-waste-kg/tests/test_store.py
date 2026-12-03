"""验证 test store 相关功能。"""

import unittest

from wastekg.core.models import CategorySpec, DetectedObject, Observation
from wastekg.graph.store import KnowledgeGraph


class StoreTests(unittest.TestCase):
    def test_register_category_and_ingest_observation(self) -> None:
        graph = KnowledgeGraph()
        graph.register_category(CategorySpec(name="brick"))
        summary = graph.apply_observation(Observation(frame_id="f1", source="realsense"))

        self.assertIn("brick", graph.categories)
        self.assertEqual(summary["frame_id"], "f1")
        self.assertIn("f1", graph.scenes)

    def test_create_instances_from_observation(self) -> None:
        graph = KnowledgeGraph()
        graph.register_category(CategorySpec(name="brick"))
        summary = graph.apply_observation(
            Observation(
                frame_id="f2",
                source="realsense",
            )
        )
        self.assertEqual(summary["relation_count"], 0)

    def test_same_class_without_depth_creates_distinct_instances(self) -> None:
        graph = KnowledgeGraph()
        graph.register_category(CategorySpec(name="glass"))

        graph.apply_observation(
            Observation(
                frame_id="f3",
                source="annotation",
                objects=[
                    DetectedObject("glass_a", "glass", 0.9),
                    DetectedObject("glass_b", "glass", 0.9),
                ],
            )
        )

        self.assertEqual(set(graph.instances), {"glass_01", "glass_02"})
        self.assertFalse(any(edge.relation == "NEAR" for edge in graph.edges.values()))

    def test_repeated_frame_local_id_does_not_merge_different_scenes(self) -> None:
        graph = KnowledgeGraph()
        graph.register_category(CategorySpec(name="glass"))

        first = graph.apply_observation(
            Observation(
                frame_id="f4",
                source="yolo",
                objects=[DetectedObject("det_001", "glass", 0.95)],
            )
        )
        second = graph.apply_observation(
            Observation(
                frame_id="f5",
                source="yolo",
                objects=[DetectedObject("det_001", "glass", 0.81)],
            )
        )

        self.assertEqual(first["created_instances"], ["glass_01"])
        self.assertEqual(second["created_instances"], ["glass_02"])
        self.assertEqual(set(graph.instances), {"glass_01", "glass_02"})

    def test_explicit_stable_track_updates_latest_confidence_and_preserves_events(self) -> None:
        graph = KnowledgeGraph()
        graph.register_category(CategorySpec(name="glass"))

        graph.apply_observation(
            Observation(
                frame_id="f6",
                source="tracker",
                objects=[
                    DetectedObject(
                        "det_001",
                        "glass",
                        0.95,
                        stable_track_id="glass_track",
                    )
                ],
            )
        )
        summary = graph.apply_observation(
            Observation(
                frame_id="f7",
                source="tracker",
                objects=[
                    DetectedObject(
                        "det_004",
                        "glass",
                        0.81,
                        stable_track_id="glass_track",
                    )
                ],
            )
        )

        self.assertEqual(summary["updated_instances"], ["glass_01"])
        self.assertAlmostEqual(graph.instances["glass_01"].yolo_confidence, 0.81)
        detection_confidences = [
            event.attributes["yolo_confidence"]
            for event in graph.events
            if event.event_type == "DetectionEvent"
        ]
        self.assertEqual(detection_confidences, [0.95, 0.81])


if __name__ == "__main__":
    unittest.main()
