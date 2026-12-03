"""Historical C-20 smoke reproduction only.

Current C-60 blind-attribute pilot: scripts/llm/run_attribute_pilot.py.
This file intentionally preserves the old three-image protocol and old weights.
"""
from pathlib import Path
import sys,json,hashlib
from dataclasses import asdict
KG=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(KG))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
prepare_ultralytics_runtime(KG)
from ultralytics import YOLO
from wastekg.yolo.image_pipeline import records_from_yolo_result
from wastekg.yolo.visual_review_evidence import attach_visual_evidence_to_records
from wastekg.llm.reviewer import LLMReviewerConfig,OpenAICompatibleReviewer
from wastekg.perception.pipeline import build_records_with_optional_review
from wastekg.perception.routing import PerceptionPolicy
from wastekg.perception.vision_bridge import build_vision_packet_from_records
from wastekg.interfaces.contracts import vision_packet_to_observation
from wastekg.graph.store import KnowledgeGraph
from wastekg.core.knowledge_base import seed_default_categories
from wastekg.graph.exporters import graph_to_json_snapshot,graph_events_to_jsonl

def main():
    out=KG/'artifacts/model_c_vlm_smoke_20260904_r2';out.mkdir(exist_ok=False)
    config=LLMReviewerConfig.from_environment()
    assert config.api_key,'Missing configured API key'
    config.max_tokens=max(config.max_tokens,1200);config.timeout=max(config.timeout,60)
    source=KG/'datasets/waste11_lab_background_test_20260904/images/test'
    image=next(source.glob('train__0e5e0ca4029b1bc55ca863ef61c7bba7*'))
    weights=KG/'artifacts/model_c_mixed_evaluation_20260904/frozen/last.pt'
    r=YOLO(str(weights)).predict(str(image),imgsz=640,conf=.1,iou=.7,device=0,verbose=False)[0]
    r.save(filename=str(out/'prediction.jpg'))
    records=records_from_yolo_result(r)
    (out/'all_yolo_candidates.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
    policy=PerceptionPolicy()
    eligible=[x for x in records if float(x['yolo_confidence'])>=policy.review_confidence and policy.needs_review(x['yolo_class_name'],float(x['yolo_confidence']))]
    assert eligible,'No eligible candidate: do not claim VLM ran'
    selected=max(eligible,key=lambda x:float(x['yolo_confidence']))
    evidence=attach_visual_evidence_to_records([selected],image_path=image,output_dir=out/'visual_evidence')
    class AuditedReviewer(OpenAICompatibleReviewer):
        def _post_chat_completion(self,payload):
            response=super()._post_chat_completion(payload)
            (out/'raw_response.json').write_text(json.dumps(response,ensure_ascii=False,indent=2),encoding='utf-8')
            return response
    metadata={'image':str(image),'image_sha256':hashlib.sha256(image.read_bytes()).hexdigest(),
        'weights_sha256':hashlib.sha256(weights.read_bytes()).hexdigest(),'model':config.model,
        'base_url':config.base_url,'max_tokens':config.max_tokens,'timeout':config.timeout,
        'image_count':1,'total_yolo_candidates':len(records),'reviewed_candidates':1,'selected_id':selected['temp_id'],
        'selection':'Highest-confidence candidate eligible under existing policy; no GT used. One-object smoke, not full-scene evaluation.',
        'expected_image_inputs':3}
    (out/'request_manifest.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf-8')
    reviewed=build_records_with_optional_review(evidence,reviewer=AuditedReviewer(config))
    (out/'reviewed_records.json').write_text(json.dumps(reviewed,ensure_ascii=False,indent=2),encoding='utf-8')
    packet=build_vision_packet_from_records(frame_id='vlm_smoke_scene',source='model_c_visual_review_smoke',detections=reviewed)
    graph=KnowledgeGraph();seed_default_categories(graph)
    graph.apply_observation(vision_packet_to_observation(packet))
    (out/'graph_snapshot.json').write_text(json.dumps(graph_to_json_snapshot(graph),ensure_ascii=False,indent=2),encoding='utf-8')
    (out/'events.jsonl').write_text(graph_events_to_jsonl(graph),encoding='utf-8')
    result=reviewed[0]['metadata']
    summary={'model':config.model,'yolo_class':selected['yolo_class_name'],'yolo_confidence':selected['yolo_confidence'],
             'actual_vlm_called':result['actual_vlm_called'],'response_valid':result['vlm_response_valid'],
             'status':result['recognition_status'],'decision':result['review_decision'],
             'latency_seconds':result['vlm_latency_seconds'],'reason':result.get('review_reason'),
             'error_type':result.get('review_error_type'),'error_message':result.get('review_error_message'),
             'attributes':result.get('visual_attributes'),'reliability':result.get('evidence_reliability'),
             'judged_by':result.get('judged_by')}
    (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
