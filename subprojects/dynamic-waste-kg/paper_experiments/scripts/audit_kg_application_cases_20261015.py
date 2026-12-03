"""Reproduce two historical-response graph writes and query one saved RGB case.

No API, model inference, database mutation or physical execution.
"""
from pathlib import Path
import sys,json,hashlib
from datetime import datetime,timezone
from collections import Counter
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from wastekg.graph.store import KnowledgeGraph
from wastekg.core.knowledge_base import seed_default_categories
from wastekg.interfaces.selective_qwen import VLMCallAudit,selective_qwen_to_vision_detection
from wastekg.interfaces.contracts import VisionPacket,vision_packet_to_observation
from wastekg.perception.pure_qwen_verifier import Thresholds,validate_response

ART=ROOT/'artifacts/aei_kg_revision_20261015';ART.mkdir(parents=True,exist_ok=True)
def load(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
base=ROOT/'artifacts/waste10_full_C_vlm_probability_recalibration_20260923'
manifest=load(base/'manifest.json')
cache=load(ROOT/'artifacts/waste10_full_C_validation_thresholds_20260923/public_cache.json')
byimage={r['image']:r for r in cache['records']}
chosen={}
for item in sorted(manifest['items'],key=lambda r:r['id']):
    if not .4<=item['confidence']<.8:continue
    rp=base/'qwen_run/responses_qwen'/f"{item['id']}.json"
    if not rp.exists():continue
    response=load(rp)
    try:validated=validate_response(response.get('result'))
    except (ValueError,TypeError):continue
    if validated['top_1_class']=='unknown':continue
    branch='agree' if validated['top_1_class']==item['yolo_class'] else 'disagree'
    if branch not in chosen:chosen[branch]=(item,response,rp)
    if len(chosen)==2:break
assert len(chosen)==2
records=[]
for branch,(item,response,rp) in chosen.items():
    prediction=next(p for p in byimage[item['image']]['predictions'] if p['candidate']==item['candidate'])
    assert abs(prediction['confidence']-item['confidence'])<1e-6
    usage=response.get('raw',{}).get('usage',{})
    g=KnowledgeGraph(id_namespace=f'paper_replay_{item["id"]}');seed_default_categories(g)
    det=selective_qwen_to_vision_detection(temp_id=item['id'],yolo_class_name=item['yolo_class'],yolo_confidence=item['confidence'],thresholds=Thresholds(.02,.4,.8),response=response['result'],call_audit=VLMCallAudit(model_name=response['model'],prompt_version='historical_V1_manifest_'+sha(base/'manifest.json')[:12],attempted=True,latency_ms=response.get('seconds',0)*1000,input_tokens=usage.get('prompt_tokens'),output_tokens=usage.get('completion_tokens')),bbox_2d=tuple(prediction['bbox_xyxy']),mask_ref=str(ROOT/'artifacts/waste10_full_C_validation_thresholds_20260923/public_cache.json')+f"#image={item['image']}&candidate={item['candidate']}",crop_ref=item['paths'][1].replace('\\\\','\\'))
    packet=VisionPacket(frame_id='replay_'+item['id'],source='historical_V1_response_offline_replay',detections=[det],metadata={'rgb_ref':str(ROOT/'datasets/waste10_public_full_seqsplit_20260922_v1/images/val'/item['image'])})
    g.apply_observation(vision_packet_to_observation(packet))
    gd=g.to_dict();inst=next(iter(gd['instances'].values()))
    review=[e for e in gd['events'] if e['event_type']=='VLMReviewEvent']
    assert len(review)==1 and review[0]['prompt_version'].startswith('historical_V1')
    confirmed=[e for e in gd['edges'] if e['relation']=='CONFIRMED_AS']
    assert inst['recognition_status']==('accepted' if branch=='agree' else 'review_required')
    assert bool(confirmed)==(branch=='agree')
    assert not any(e['event_type']=='ExecutionEvent' for e in gd['events'])
    assert inst['attempt_count']==0
    output={'provenance':{'mode':'offline_replay_of_real_historical_V1_response','new_api_calls':0,'not_a_new_visual_accuracy_experiment':True,'selection':'first schema-valid non-unknown response per agreement branch in ID order within 0.40<=C<0.80; no GT criterion','source_response':str(rp),'source_response_sha256':sha(rp),'source_manifest_sha256':sha(base/'manifest.json'),'original_api_created':response.get('raw',{}).get('created'),'replayed_at':datetime.now(timezone.utc).isoformat()},'graph':gd}
    (ART/f'{item["id"]}_{branch}_graph.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8')
    records.append({'candidate_id':item['id'],'image':item['image'],'yolo_class':item['yolo_class'],'confidence':item['confidence'],'vlm_top1':response['result']['top_1_class'],'branch':branch,'instance_id':inst['instance_id'],'recognition_status':inst['recognition_status'],'handling_policy':inst['current_handling_policy'],'confirmed_edges':len(confirmed),'event_counts':dict(Counter(e['event_type'] for e in gd['events'])),'attempt_count':inst['attempt_count'],'source_response':str(rp),'source_response_sha256':sha(rp)})

saved=ROOT/'artifacts/e4_windows_capture_model_c_20260926/kg_demo_003218/graph_snapshot.json'
g=load(saved);inst=g['instances']['ins_e4_measured_01'];edges=g['edges']
cid=next(e['target_id'] for e in edges if e['source_id']==inst['instance_id'] and e['relation']=='CONFIRMED_AS')
category=g['categories'][cid]
transition=next(e for e in g['events'] if e['event_type']=='SceneTransitionEvent')
fromscene=next(e['target_id'] for e in edges if e['source_id']==transition['event_id'] and e['relation']=='FROM_SCENE')
toscene=next(e['target_id'] for e in edges if e['source_id']==transition['event_id'] and e['relation']=='TO_SCENE')
queries={'source_snapshot':str(saved),'source_sha256':sha(saved),'confirmed_category':cid,'confidence':inst['yolo_confidence'],'recognition_status':inst['recognition_status'],'vlm_consistency':inst['vlm_consistency'],'default_handling_policy':category['default_handling_policy'],'current_handling_policy':inst['current_handling_policy'],'risk_level':category['risk_level'],'task_status':inst['task_status'],'attempt_count':inst['attempt_count'],'transition_type':transition['transition_type'],'observed_outcome':transition['observed_outcome'],'target_correspondence':transition['change_summary']['target_correspondence'],'before_rgb':g['scenes'][fromscene]['rgb_ref'],'after_rgb':g['scenes'][toscene]['rgb_ref'],'event_counts':dict(Counter(e['event_type'] for e in g['events'])),'timestamp_note':'captured_at is historical import time in this snapshot, not original camera acquisition time; do not infer operation duration'}
assert queries['transition_type']=='manual_removal' and queries['attempt_count']==0
report={'new_api_calls':0,'database_mutation':False,'visual_metrics_recomputed':False,'replay_cases':records,'saved_rgb_case_queries':queries,'limitations':'Two branch-selected examples demonstrate data lineage and rule execution, not accuracy, generalization or graph-storage superiority.'}
(ART/'kg_application_audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2))
