"""验证 test paper e4 image sequence 相关功能。"""

import unittest

from wastekg.paper.e4_image_sequence import (
    SequenceDetection,
    best_geometric_correspondence,
    bbox_iou,
    match_image_sequence_detections,
    polygon_iou,
    summarize_image_sequence,
)


class PaperE4ImageSequenceTests(unittest.TestCase):
    def test_bbox_iou_returns_one_for_identical_boxes(self) -> None:
        self.assertAlmostEqual(bbox_iou((10, 10, 30, 30), (10, 10, 30, 30)), 1.0)

    def test_match_image_sequence_marks_persisted_removed_and_appeared(self) -> None:
        before = [
            SequenceDetection("before", "b1", "wood", 0.91, (10, 10, 40, 40)),
            SequenceDetection("before", "b2", "brick", 0.88, (100, 100, 150, 150)),
        ]
        after = [
            SequenceDetection("after", "a1", "wood", 0.90, (12, 12, 42, 42)),
            SequenceDetection("after", "a2", "glass", 0.76, (200, 200, 260, 260)),
        ]

        result = match_image_sequence_detections(before, after, iou_threshold=0.30)

        self.assertEqual([(m.before_id, m.after_id, m.class_name) for m in result.matches], [("b1", "a1", "wood")])
        self.assertEqual([item.temp_id for item in result.removed_candidates], ["b2"])
        self.assertEqual([item.temp_id for item in result.appeared_candidates], ["a2"])

    def test_class_agnostic_match_does_not_turn_class_flip_into_removal(self) -> None:
        before = [SequenceDetection("before", "b1", "wood", 0.70, (10, 10, 40, 40))]
        after = [SequenceDetection("after", "a1", "paperboard", 0.71, (11, 11, 41, 41))]

        semantic = match_image_sequence_detections(before, after, iou_threshold=0.30)
        geometric = match_image_sequence_detections(
            before,
            after,
            iou_threshold=0.30,
            require_same_class=False,
        )

        self.assertEqual(len(semantic.removed_candidates), 1)
        self.assertEqual(len(geometric.matches), 1)
        self.assertEqual(geometric.matches[0].after_class_name, "paperboard")

    def test_polygon_iou_uses_mask_shape(self) -> None:
        square = ((0, 0), (10, 0), (10, 10), (0, 10))
        shifted = ((5, 0), (15, 0), (15, 10), (5, 10))
        self.assertGreater(polygon_iou(square, shifted), 0.30)
        self.assertLess(polygon_iou(square, shifted), 0.40)

    def test_known_target_correspondence_is_independent_of_greedy_competition(self) -> None:
        target = SequenceDetection("before", "target", "wood", 0.60, (2, 0, 12, 10))
        competing = SequenceDetection("before", "competitor", "tile", 0.90, (0, 0, 10, 10))
        after = SequenceDetection("after", "a1", "metal", 0.80, (0, 0, 10, 10))

        whole_frame = match_image_sequence_detections(
            [competing, target],
            [after],
            iou_threshold=0.30,
            require_same_class=False,
        )
        match, overlap, source = best_geometric_correspondence(
            target,
            [after],
            iou_threshold=0.30,
        )

        self.assertIn("target", [item.temp_id for item in whole_frame.removed_candidates])
        self.assertEqual(match, after)
        self.assertAlmostEqual(overlap, 2.0 / 3.0)
        self.assertEqual(source, "bbox_iou")

    def test_summarize_image_sequence_counts_events(self) -> None:
        before = [SequenceDetection("before", "b1", "wood", 0.91, (10, 10, 40, 40))]
        after: list[SequenceDetection] = []
        result = match_image_sequence_detections(before, after, iou_threshold=0.30)

        summary = summarize_image_sequence(before, after, result)

        self.assertEqual(summary["before_detection_count"], 1)
        self.assertEqual(summary["after_detection_count"], 0)
        self.assertEqual(summary["removed_candidate_count"], 1)
        self.assertEqual(summary["event_count"], 3)


if __name__ == "__main__":
    unittest.main()
