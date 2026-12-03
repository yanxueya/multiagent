import json
import unittest

from wastekg.llm.attribute_reviewer import FlatAttributeReviewer, parse_flat_attribute_response, pilot_config
from wastekg.perception.rule_consistency import (
    compute_rule_consistency, decide_rule_consistency, evaluate_review_result,
)


def flat_response():
    data = {
        'schema_version': 'attribute_evidence_flat_v1_3',
        'target_status': 'clear',
        'target_reason': '目标位置明确',
        'visual_attributes': {
            'dominant_color': ['white', 'high', '整体白色'],
            'transparency': ['opaque', 'high', '遮挡背景'],
            'glossiness': ['low', 'high', '表面无高光'],
            'surface_texture': ['porous', 'high', '表面可见孔隙'],
            'edge_fracture': ['smooth_edge', 'high', '边缘较圆滑'],
            'shape_form': ['rod_like', 'high', '呈细长条状'],
            'contamination_hint': ['clean', 'high', '无明显附着'],
        },
        'structure_cues': {
            'parallel_grain': ['unknown', 'unknown', '没有足够纹理证据'],
            'corrugated_core': ['unknown', 'unknown', '截面未暴露'],
            'facing_core_layers': ['unknown', 'unknown', '截面未暴露'],
            'bead_or_cell_structure': ['present', 'high', '表面可见泡孔'],
            'embedded_aggregate': ['unknown', 'unknown', '没有足够证据'],
            'surface_body_contrast': ['unknown', 'unknown', '本体未暴露'],
        },
    }
    return {'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(data)}}]}


class FlatProtocolTests(unittest.TestCase):
    def test_flat_triplets_keep_all_information_and_no_absent(self):
        result = parse_flat_attribute_response(flat_response(), 'foam')
        self.assertEqual(result.visual_attributes['surface_texture'], 'porous')
        self.assertEqual(result.attribute_evidence['surface_texture'], '表面可见孔隙')
        self.assertEqual(result.structure_cues['bead_or_cell_structure']['value'], 'present')
        self.assertNotIn('absent', json.dumps(result.structure_cues))

    def test_unknown_must_be_paired_and_structure_rejects_absent(self):
        response = flat_response()
        data = json.loads(response['choices'][0]['message']['content'])
        data['structure_cues']['corrugated_core'] = ['absent', 'high', '没有看到']
        response['choices'][0]['message']['content'] = json.dumps(data)
        with self.assertRaises(ValueError):
            parse_flat_attribute_response(response, 'foam')

    def test_single_general_score_penalizes_missing_evidence(self):
        evidence = {
            'surface_texture': ('porous', 'high'),
            'shape_form': ('block_like', 'high'),
            'glossiness': ('unknown', 'unknown'),
            'bead_or_cell_structure': ('present', 'high'),
        }
        result = compute_rule_consistency('foam', evidence)
        self.assertEqual(result.required_count, 3)
        self.assertAlmostEqual(result.score, 2 / 3, places=4)
        self.assertEqual(decide_rule_consistency({'foam': result}, threshold=.8).status, 'insufficient')

    def test_unique_highest_score_can_support_but_tie_abstains(self):
        foam = compute_rule_consistency('foam', {
            'bead_or_cell_structure': ('present', 'high'),
            'surface_texture': ('porous', 'high'),
            'glossiness': ('low', 'high'),
        })
        concrete = compute_rule_consistency('concrete', {
            'embedded_aggregate': ('unknown', 'unknown'),
            'shape_form': ('block_like', 'high'),
            'surface_texture': ('porous', 'high'),
        })
        decision = decide_rule_consistency({'foam': foam, 'concrete': concrete}, threshold=.8)
        self.assertEqual((decision.status, decision.class_name), ('supported', 'foam'))
        tied = decide_rule_consistency({'foam': foam, 'copy': foam}, threshold=.8)
        self.assertEqual(tied.status, 'ambiguous')

    def test_review_result_is_scored_for_all_classes_with_one_rule(self):
        review = parse_flat_attribute_response(flat_response(), 'foam')
        results, decision = evaluate_review_result(review, threshold=.8)
        self.assertEqual(set(results), {
            'concrete','brick','tile','wood','gypsum_board','foam','metal',
            'soft_plastic','hard_plastic','paperboard','glass',
        })
        self.assertEqual(results['foam'].score, 1.0)
        self.assertEqual((decision.status, decision.class_name), ('supported', 'foam'))

    def test_pilot_pipeline_records_scores_without_overwriting_yolo(self):
        from wastekg.perception.pipeline import build_records_with_optional_review
        class Reviewer:
            def review(self, *args, **kwargs):
                return parse_flat_attribute_response(flat_response(), 'foam')
        records = build_records_with_optional_review(
            [{'class_name':'foam','confidence':.5,'image_ref':'x'}], reviewer=Reviewer(),
        )
        self.assertEqual(records[0]['yolo_class_name'], 'foam')
        self.assertEqual(records[0]['llm_class_name'], '')
        self.assertEqual(records[0]['metadata']['recognition_status'], 'review_required')
        self.assertEqual(records[0]['metadata']['rule_supported_class'], 'foam')
        self.assertEqual(len(records[0]['metadata']['rule_consistency_scores']), 11)

    def test_flat_payload_is_blind_and_uses_two_images(self):
        import tempfile
        from pathlib import Path
        import numpy as np
        from PIL import Image
        from wastekg.yolo.attribute_evidence import create_attribute_evidence
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root/'source.png'
            Image.new('RGB',(100,80),(90,100,110)).save(source)
            mask = np.zeros((80,100),dtype=np.uint8); mask[20:30,20:30]=1
            pair = create_attribute_evidence(source,[20,20,50,50],mask,root/'pair')
            payload = FlatAttributeReviewer(pilot_config()).build_payload(pair)
            serialized = json.dumps(payload)
            self.assertEqual(len(payload['messages'][1]['content']), 3)
            self.assertNotIn('yolo_class_name', serialized)
            self.assertIn('value只允许present或unknown', payload['messages'][1]['content'][0]['text'])
            self.assertIn('attribute_evidence_flat_v1_3', serialized)


if __name__ == '__main__':
    unittest.main()
