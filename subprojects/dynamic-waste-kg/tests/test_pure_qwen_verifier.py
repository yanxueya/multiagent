import unittest
from wastekg.perception import pure_qwen_verifier as verifier


class PureQwenTests(unittest.TestCase):
    def setUp(self):
        self.policy = verifier.Thresholds(.25, .30, .85)

    def test_boundaries_and_no_category_exceptions(self):
        for category in ['mineral_aggregate', 'glass', 'gypsum_board']:
            for confidence, expected in [(.249, 'discarded'), (.25, 'review_required'),
                                         (.299, 'review_required'), (.30, 'vlm_review'),
                                         (.849, 'vlm_review'), (.85, 'accepted')]:
                self.assertEqual(verifier.route(confidence, self.policy), expected)
                if confidence >= .85:
                    row = verifier.decide(category, confidence, self.policy)
                    self.assertEqual(row['final_class'], category)
                    self.assertFalse(row['vlm_required'])

    def test_conflicting_supported_response_never_changes_yolo(self):
        response = dict(top_1_class='wood', top_2_class='mineral_aggregate',
                        evidence_for_top_1=['visible grain'], evidence_against_top_1=[])
        row = verifier.decide('mineral_aggregate', .6, self.policy, response)
        self.assertEqual(row['status'], 'review_required')
        self.assertIsNone(row['final_class'])
        self.assertEqual(row['yolo_class'], 'mineral_aggregate')

    def test_top1_agreement_is_accepted(self):
        response = dict(top_1_class='mineral_aggregate', top_2_class='wood',
                        evidence_for_top_1=[], evidence_against_top_1=[])
        row = verifier.decide('mineral_aggregate', .6, self.policy, response)
        self.assertEqual(row['status'], 'accepted')
        self.assertEqual(row['reason'], 'top1_agreement')
        self.assertEqual(verifier.decide('mineral_aggregate', .6, self.policy)['status'], 'review_required')
        self.assertEqual(verifier.decide('mineral_aggregate', .6, self.policy, {})['status'], 'review_required')

    def test_top1_disagreement_is_reviewed(self):
        response = dict(top_1_class='wood', top_2_class='mineral_aggregate',
                        evidence_for_top_1=[], evidence_against_top_1=[])
        row = verifier.decide('mineral_aggregate', .6, self.policy, response)
        self.assertEqual(row['status'], 'review_required')
        self.assertEqual(row['reason'], 'top1_disagreement')

    def test_v2_cache_can_be_replayed_but_normalizes_to_v3(self):
        response = dict(top_1_class='wood', top_2_class='mineral_aggregate', decision='ambiguous',
                        evidence_for_top_1=['grain'], evidence_against_top_1=[])
        normalized = verifier.validate_response_v2_legacy(response)
        self.assertNotIn('decision', normalized)
        self.assertEqual(normalized['top_1_class'], 'wood')
        with self.assertRaises(ValueError):
            verifier.validate_response_v3(response)

    def test_invalid_thresholds_and_scores_rejected(self):
        for values in [(.3,.3,.85), (.25,.2,.85), (.25,.3,1.1)]:
            with self.assertRaises(ValueError): verifier.Thresholds(*values)
        for score in [float('nan'), -1, 1.1]:
            with self.assertRaises(ValueError): verifier.route(score, self.policy)


if __name__ == '__main__':
    unittest.main()
