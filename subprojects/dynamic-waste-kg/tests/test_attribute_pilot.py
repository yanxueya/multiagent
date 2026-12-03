import unittest
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
from wastekg.paper.attribute_pilot import match_boxes, collect
from wastekg.llm.attribute_reviewer import digest, pilot_config
from wastekg.perception.evidence import ReviewResult


class PilotMatchingTests(unittest.TestCase):
    def test_one_candidate_cannot_serve_two_targets(self):
        self.assertEqual(match_boxes([[0,0,10,10],[1,1,9,9]], [[0,0,10,10]]), {0:0})

    def test_matching_ignores_material_and_rejects_low_overlap(self):
        self.assertEqual(match_boxes([[0,0,10,10],[30,30,40,40]],
                                     [[30,30,40,40],[100,100,110,110]]), {1:0})

    def test_ties_are_deterministic(self):
        self.assertEqual(match_boxes([[0,0,10,10]]*2, [[0,0,10,10]]*2), {0:0,1:1})

    def test_collection_reuses_completed_responses_and_blocks_pending(self):
        config = pilot_config(); config.api_key = 'offline-only'
        prepared = {'items':[{'id':'P01_gt1','record':{'yolo_class_name':'wood','yolo_confidence':.5},'evidence':{}}],
                    'call_order':['P01_gt1']}
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder); (p/'prepared.json').write_text('{}')
            with patch('wastekg.paper.attribute_pilot.inspect_prepared',return_value=prepared), patch('wastekg.paper.attribute_pilot.pilot_config',return_value=config), patch('wastekg.paper.attribute_pilot.SignedAttributeReviewer') as factory:
                reader = factory.return_value
                reader.config = config
                reader.last_audit = {'attempts':[]}
                reader.review.return_value = ReviewResult(class_name='wood',confidence=0,decision='signed_attribute_evidence')
                collect(p,1); collect(p,1)
                self.assertEqual(reader.review.call_count,1)
                cache=p/'responses/P01_gt1.json'
                cache.write_text(json.dumps({'state':'pending','prepared_sha256':digest(p/'prepared.json')}))
                with self.assertRaises(RuntimeError):
                    collect(p,1)
                self.assertEqual(reader.review.call_count,1)
