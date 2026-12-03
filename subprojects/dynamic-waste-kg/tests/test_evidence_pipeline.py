"""Regression checks for the imported evidence-to-KG decision path."""

import unittest

from wastekg import KnowledgeGraph, seed_default_categories
from wastekg.perception.pipeline import (
    ReviewResult, apply_perception_records_to_graph,
    build_records_with_optional_review, get_visual_prototype,
)


class EvidenceReviewer:
    def __init__(self, *, conflict=False, reliability='high'):
        self.conflict = conflict
        self.reliability = reliability
        self.calls = 0

    def review(self, image, *, yolo_class_name, **kwargs):
        self.calls += 1
        attrs = {key: values[0] for key, values in get_visual_prototype(yolo_class_name).items()}
        if self.conflict:
            attrs['surface_texture'] = 'smooth'
        return ReviewResult(
            class_name=yolo_class_name, confidence=0.0, decision='evidence_only',
            visual_attributes=attrs,
            evidence_reliability={key: self.reliability for key in attrs},
        )


class EvidencePipelineTests(unittest.TestCase):
    def record(self, confidence=0.6):
        return {'temp_id':'d1', 'yolo_class_name':'brick', 'yolo_confidence':confidence,
                'bbox_xyxy':[10,20,60,80]}

    def test_program_support_and_scores_survive_graph_write(self):
        graph=KnowledgeGraph()
        seed_default_categories(graph)
        packet, _ = apply_perception_records_to_graph(
            graph, frame_id='new-evidence', source='unit',
            yolo_records=[self.record()], reviewer=EvidenceReviewer(),
        )
        detection=packet.detections[0]
        self.assertEqual(detection.recognition_status(), 'accepted')
        self.assertEqual(detection.bbox_2d, (10.,20.,60.,80.))
        events=[e for e in graph.to_dict()['events'] if e['event_type']=='VLMReviewEvent']
        self.assertEqual(len(events),1)
        self.assertAlmostEqual(events[0]['visual_consistency_score'],1.0)
        self.assertAlmostEqual(events[0]['fusion_score'],0.76)

    def test_reliable_critical_conflict_is_unknown(self):
        records=build_records_with_optional_review([self.record()], reviewer=EvidenceReviewer(conflict=True))
        self.assertEqual(records[0]['metadata']['recognition_status'],'unknown')
        self.assertEqual(records[0]['metadata']['judged_by'],'program_kg')
        self.assertTrue(records[0]['metadata']['need_human_review'])

    def test_unobservable_evidence_cannot_accept(self):
        records=build_records_with_optional_review([self.record()], reviewer=EvidenceReviewer(reliability='unknown'))
        self.assertEqual(records[0]['metadata']['recognition_status'],'review_required')

    def test_support_below_fusion_threshold_still_requires_review(self):
        records=build_records_with_optional_review([self.record(.3)], reviewer=EvidenceReviewer())
        # Perfect evidence at the lower routing boundary can pass the default .55 gate.
        self.assertEqual(records[0]['metadata']['recognition_status'],'accepted')
        from wastekg.perception.pipeline import PerceptionPolicy
        records=build_records_with_optional_review(
            [self.record(.3)], reviewer=EvidenceReviewer(), policy=PerceptionPolicy(fusion_threshold=.65))
        self.assertEqual(records[0]['metadata']['review_decision'],'support')
        self.assertEqual(records[0]['metadata']['recognition_status'],'review_required')

    def test_low_confidence_never_calls_reviewer(self):
        reviewer=EvidenceReviewer()
        records=build_records_with_optional_review([self.record(.27)], reviewer=reviewer)
        self.assertEqual(reviewer.calls,0)
        self.assertEqual(records[0]['metadata']['recognition_status'],'review_required')

    def test_missing_reviewer_cannot_accept_mid_confidence(self):
        records=build_records_with_optional_review([self.record(.8)])
        self.assertEqual(records[0]['metadata']['recognition_status'],'review_required')
        records=build_records_with_optional_review([self.record(.85)])
        self.assertEqual(records[0]['metadata']['recognition_status'],'accepted')


if __name__=='__main__':
    unittest.main()
