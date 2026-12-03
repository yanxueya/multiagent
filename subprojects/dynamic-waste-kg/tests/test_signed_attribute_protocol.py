import json
import tempfile
import unittest
from pathlib import Path
from PIL import Image

from wastekg.llm.attribute_reviewer import (
    QWEN_BASE, QWEN_MODEL, SignedAttributeReviewer,
    parse_signed_attribute_response, pilot_config,
)
from wastekg.llm.reviewer import LLMReviewerConfig


def response():
    data = {
        'schema_version':'signed_attributes_v2',
        'target_status':'clear',
        'target_reason':'标记对应单个目标',
        'visual_attributes':{
            'transparency':['opaque',1,'连续表面遮挡背景'],
            'glossiness':['low',1,'表面以漫反射为主'],
            'surface_texture':['rough',1,'表面可见粗糙起伏'],
            'edge_shape':['angular',.5,'局部边缘呈角状'],
            'shape_hint':['block_like',.5,'可见部分近块状'],
        },
    }
    return {'choices':[{'finish_reason':'stop','message':{'content':json.dumps(data)}}]}


class SignedProtocolTests(unittest.TestCase):
    def test_strict_five_field_parse(self):
        result=parse_signed_attribute_response(response(),'brick')
        self.assertEqual(result.protocol_version,'signed_attributes_v2')
        self.assertEqual(result.visual_attributes['edge_shape'],'angular')
        self.assertEqual(result.attribute_observability['edge_shape'],.5)
        self.assertEqual(result.structure_cues,{})

    def test_unknown_and_zero_are_bidirectional(self):
        raw=response(); data=json.loads(raw['choices'][0]['message']['content'])
        data['visual_attributes']['transparency']=['unknown',.5,'矛盾']
        raw['choices'][0]['message']['content']=json.dumps(data)
        with self.assertRaises(ValueError):
            parse_signed_attribute_response(raw,'brick')

    def test_extra_color_or_deformation_is_rejected(self):
        for field in ('dominant_color','deformation'):
            raw=response(); data=json.loads(raw['choices'][0]['message']['content'])
            data['visual_attributes'][field]=['unknown',0,'不使用']
            raw['choices'][0]['message']['content']=json.dumps(data)
            with self.assertRaises(ValueError):
                parse_signed_attribute_response(raw,'brick')

    def test_payload_is_blind_and_keeps_double_image_location(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); a=root/'a.png'; b=root/'b.png'
            Image.new('RGB',(20,20)).save(a); Image.new('RGB',(20,20)).save(b)
            from wastekg.llm.attribute_reviewer import digest
            ev={'protocol_version':'attribute_evidence_v1','crop_image':str(a),
                'mask_overlay_image':str(b),'sha256':{'crop_image':digest(a),'mask_overlay_image':digest(b)}}
            payload=SignedAttributeReviewer(pilot_config()).build_payload(ev)
            serial=json.dumps(payload,ensure_ascii=False)
            self.assertEqual(len(payload['messages'][1]['content']),3)
            self.assertNotIn('brick',serial)
            self.assertNotIn('dominant_color',serial)
            self.assertNotIn('deformation',serial)
            self.assertIn('洋红色',serial)

    def test_qwen_uses_same_semantic_prompt_with_thinking_disabled(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); a=root/'a.png'; b=root/'b.png'
            Image.new('RGB',(20,20)).save(a); Image.new('RGB',(20,20)).save(b)
            from wastekg.llm.attribute_reviewer import digest
            ev={'protocol_version':'attribute_evidence_v1','crop_image':str(a),
                'mask_overlay_image':str(b),'sha256':{'crop_image':digest(a),'mask_overlay_image':digest(b)}}
            config=LLMReviewerConfig(provider_name='qwen',api_key='offline',base_url=QWEN_BASE,model=QWEN_MODEL)
            reviewer=SignedAttributeReviewer(config)
            payload=reviewer.build_payload(ev)
            self.assertEqual(payload['model'],QWEN_MODEL)
            self.assertIs(payload['enable_thinking'],False)
            reviewer.last_audit={}
            reviewer._validate_config()
            self.assertEqual(reviewer.last_audit['provider'],'qwen')

    def test_pipeline_scores_only_the_yolo_hypothesis(self):
        from wastekg.perception.pipeline import build_records_with_optional_review
        class Reviewer:
            def review(self,*args,**kwargs):
                return parse_signed_attribute_response(response(),kwargs['yolo_class_name'])
        row=build_records_with_optional_review(
            [{'class_name':'mineral_aggregate','confidence':.62,'image_ref':'x'}], reviewer=Reviewer(),
        )[0]
        self.assertEqual(row['yolo_class_name'],'mineral_aggregate')
        self.assertEqual(row['llm_class_name'],'')
        self.assertEqual(row['metadata']['consistency_category'],'mineral_aggregate')
        self.assertNotIn('rule_consistency_scores',row['metadata'])
        self.assertAlmostEqual(row['metadata']['semantic_consistency'],1)
        self.assertAlmostEqual(row['metadata']['fused_score'],.81)


if __name__=='__main__': unittest.main()
