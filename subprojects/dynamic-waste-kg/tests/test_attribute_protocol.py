import copy
import json
import tempfile
import unittest
import urllib.error
from unittest.mock import patch
from pathlib import Path

import numpy as np
from PIL import Image

from wastekg.llm.attribute_reviewer import AttributeReviewer, parse_attribute_response, pilot_config
from wastekg.yolo.attribute_evidence import create_attribute_evidence
from wastekg.perception.pipeline import build_records_with_optional_review

ROOT = Path(__file__).resolve().parents[1]


class AttributeProtocolTests(unittest.TestCase):
    def sample(self):
        return json.loads((ROOT / 'paper_experiments/protocols/three_threshold_v1/attribute_response_example_v1.json').read_text(encoding='utf-8'))

    def response(self, data, finish='stop'):
        return {'id': 'offline', 'model': 'offline', 'usage': {'total_tokens': 9},
                'choices': [{'finish_reason': finish, 'message': {'content': json.dumps(data)}}]}

    def pair(self, path):
        source = path / 'source.png'
        Image.new('RGB', (100, 80), (90, 100, 110)).save(source)
        mask = np.zeros((80, 100), dtype=np.uint8)
        mask[20:30, 20:30] = 1
        mask[40:50, 40:50] = 1
        return create_attribute_evidence(source, [20, 20, 50, 50], mask, path / 'pair')

    def test_new_schema_preserves_missing_as_unresolved(self):
        result = parse_attribute_response(self.response(self.sample()), 'wood')
        self.assertEqual(result.decision, 'attribute_pilot')
        self.assertEqual(len(result.visual_attributes), 7)
        self.assertEqual(len(result.structure_cues), 6)
        self.assertEqual(result.target_status, 'unobservable')

    def test_exact_glm_box_transport_wrapper_only(self):
        response = self.response(self.sample())
        body = response['choices'][0]['message']['content']
        response['choices'][0]['message']['content'] = '<|begin_of_box|>'+body+'<|end_of_box|>'
        result = parse_attribute_response(response, 'foam')
        self.assertEqual(result.decision, 'attribute_pilot')
        for invalid in ['explanation '+body, '```json\n'+body+'\n```', '<|begin_of_box|>'+body]:
            response['choices'][0]['message']['content'] = invalid
            with self.assertRaises(ValueError):
                parse_attribute_response(response,'foam')

    def test_rejects_wrong_protocol_and_truncation(self):
        x = self.sample()
        variants = []
        y = copy.deepcopy(x); y['class_name'] = 'wood'; variants.append(y)
        y = copy.deepcopy(x); y['visual_attributes']['dominant_color']['observability'] = 'high'; variants.append(y)
        y = copy.deepcopy(x); del y['structure_cues']['parallel_grain']; variants.append(y)
        y = copy.deepcopy(x); y['target_reason'] = ' '; variants.append(y)
        for value in variants:
            with self.assertRaises(ValueError):
                parse_attribute_response(self.response(value), 'wood')
        with self.assertRaises(ValueError):
            parse_attribute_response(self.response(x, 'length'), 'wood')

    def test_pair_and_request_are_blind(self):
        with tempfile.TemporaryDirectory() as folder:
            evidence = self.pair(Path(folder))
            self.assertEqual(evidence['crop_box'], [14, 14, 56, 56])
            self.assertEqual(evidence['contour_count'], 2)
            reader = AttributeReviewer(pilot_config())
            a = reader.build_payload({'visual_evidence': evidence})
            self.assertEqual(len(a['messages'][1]['content']), 3)
            self.assertNotIn('response_format', a)
            self.assertNotIn('hypothesis_check', json.dumps(a))
            self.assertNotIn('yolo_class_name', json.dumps(a))

    def test_pilot_cannot_be_accepted_by_old_fusion(self):
        class Stub:
            def review(inner, *args, **kwargs):
                x = self.sample(); x['target_status'] = 'clear'
                x['visual_attributes']['dominant_color'] = {'value': 'gray', 'observability': 'high', 'evidence': '表面灰色'}
                return parse_attribute_response(self.response(x), 'concrete')
        result = build_records_with_optional_review([{'class_name': 'concrete', 'confidence': .5}], reviewer=Stub())[0]
        self.assertEqual(result['metadata']['recognition_status'], 'review_required')
        self.assertNotIn('fusion_score', result['metadata'])
        self.assertEqual(len(result['metadata']['structure_cues']), 6)

    def test_missing_input_does_not_count_http_request(self):
        reader = AttributeReviewer(pilot_config())
        result = build_records_with_optional_review([{'class_name': 'wood', 'confidence': .5}], reviewer=reader)[0]
        self.assertFalse(result['metadata']['actual_vlm_called'])
        self.assertEqual(reader.last_audit['attempts'], [])

    def test_valid_response_logs_usage_and_does_not_send_class(self):
        with tempfile.TemporaryDirectory() as folder:
            reader = AttributeReviewer(pilot_config()); reader.config.api_key = 'offline-only'
            pair = self.pair(Path(folder))
            with patch.object(reader, '_send', return_value=self.response(self.sample())) as send:
                result = reader.review(pair, yolo_class_name='wood', yolo_confidence=.1, allowed_classes=['wood'])
            self.assertEqual(send.call_count, 1)
            self.assertNotIn('wood', json.dumps(send.call_args.args[0]))
            self.assertEqual(result.call_audit['attempts'][0]['usage']['total_tokens'], 9)

    def test_retry_only_transport_not_invalid_response(self):
        with tempfile.TemporaryDirectory() as folder:
            reader = AttributeReviewer(pilot_config()); reader.config.api_key = 'offline-only'
            pair = self.pair(Path(folder))
            transient = urllib.error.HTTPError('offline', 429, 'offline', {}, None)
            with patch.object(reader, '_send', side_effect=[transient,self.response(self.sample())]) as send, patch('wastekg.llm.attribute_reviewer.time.sleep'):
                reader.review(pair, yolo_class_name='wood', yolo_confidence=.5, allowed_classes=[])
            self.assertEqual(send.call_count, 2)
            self.assertEqual(len(reader.last_audit['attempts']), 2)
            with patch.object(reader, '_send', return_value=self.response(self.sample(), 'length')) as send:
                with self.assertRaises(ValueError):
                    reader.review(pair, yolo_class_name='wood', yolo_confidence=.5, allowed_classes=[])
            self.assertEqual(send.call_count, 1)
            self.assertFalse(reader.last_audit['response_valid'])

    def test_duplicate_json_and_modified_image_rejected(self):
        response = self.response(self.sample())
        response['choices'][0]['message']['content'] = '{"a":1,"a":2}'
        with self.assertRaises(ValueError):
            parse_attribute_response(response,'wood')
        with tempfile.TemporaryDirectory() as folder:
            reader = AttributeReviewer(pilot_config())
            pair = self.pair(Path(folder))
            Path(pair['crop_image']).write_bytes(b'modified')
            with self.assertRaises(ValueError):
                reader.build_payload(pair)

    def test_empty_mask_falls_back_to_predicted_box(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder); Image.new('RGB',(50,50)).save(p/'x.png')
            result = create_attribute_evidence(p/'x.png',[0,0,10,10],None,p/'out')
            self.assertEqual(result['marker_mode'],'bbox_fallback')
            self.assertEqual(result['crop_box'],[0,0,12,12])


if __name__ == '__main__':
    unittest.main()
