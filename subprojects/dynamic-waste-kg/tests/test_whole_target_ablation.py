import unittest
import numpy as np
from wastekg.paper.whole_target_ablation import match_iou,score_boxes,validate_whole_response,parse_json_content,whole_coordinate_sensitivity


class TestWholeTargetAblation(unittest.TestCase):
    def test_maximum_cardinality_beats_greedy(self):
        self.assertEqual(set(match_iou([[.9,.7],[.8,0]])),{(0,1),(1,0)})

    def test_maximum_total_iou_secondary(self):
        self.assertEqual(set(match_iou([[.9,.6],[.7,.8]])),{(0,0),(1,1)})

    def test_empty_and_below_threshold(self):
        self.assertEqual(match_iou(np.zeros((3,0))),[])
        self.assertEqual(match_iou([[.49]]),[])

    def test_unknown_is_localized_but_not_correct(self):
        g=[{'bbox':[0,0,1,1],'class_name':'wood'}]
        r=score_boxes(g,[{'bbox':[0,0,1,1],'class_name':'unknown'}])
        self.assertEqual((r['D'],r['G'],r['M'],r['T']),(1,1,1,0))

    def test_reject_duplicate_keys_and_invalid_boxes(self):
        with self.assertRaises(ValueError):parse_json_content('{"objects":[],"objects":[]}')
        o={'bbox_xyxy':[0,0,2,1],'top_1_class':'wood','top_2_class':'unknown',
           'evidence_for_top_1':[],'evidence_against_top_1':[]}
        with self.assertRaises(ValueError):validate_whole_response({'objects':[o]})

    def test_coordinate_sensitivity_does_not_repair_other_fields(self):
        obj={'bbox_xyxy':[10,20,500,600],'top_1_class':'wood','top_2_class':'unknown',
             'evidence_for_top_1':[],'evidence_against_top_1':[]}
        result,changed=whole_coordinate_sensitivity({'objects':[obj]})
        self.assertTrue(changed)
        self.assertEqual(result['objects'][0]['bbox_xyxy'],[.01,.02,.5,.6])
        self.assertEqual(obj['bbox_xyxy'],[10,20,500,600])
        with self.assertRaises(ValueError):whole_coordinate_sensitivity({'objects':[{**obj,'top_1_class':'steel'}]})
