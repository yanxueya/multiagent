"""Score every frozen image; GT never affects requests or acceptance."""
from __future__ import annotations

import argparse
from collections import Counter,defaultdict
import csv
import hashlib
import json
from pathlib import Path
import statistics
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from wastekg.paper.whole_target_ablation import (score_boxes,selective_counts,validate_whole_response,
    parse_json_content,whole_coordinate_sensitivity)
from wastekg.perception.pure_qwen_verifier import decide,Thresholds,validate_response_v3

OUT=ROOT/'artifacts/whole_target_v3_same_images_20261016'
T=Thresholds(.02,.4,.8)

def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,obj):Path(p).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8')
def ratio(n,d):return {'numerator':n,'denominator':d,'value':n/d if d else None}


def aggregate_boxes(rows):
    z={k:sum(r[k] for r in rows) for k in ('D','G','M','T')}
    return {'images':len(rows),**z,'localization_recall':ratio(z['M'],z['G']),
            'correct_recognition_recall':ratio(z['T'],z['G']),
            'output_precision':ratio(z['T'],z['D']),
            'class_accuracy_on_matched':ratio(z['T'],z['M'])}


def matched_retention(rows,accepts):
    result=selective_counts(rows,accepts)
    ordered=sorted(rows,key=lambda r:(-r['confidence'],r['id']))
    k=hits=0
    while hits<result['a'] and k<len(ordered):hits+=int(ordered[k]['correct']);k+=1
    y=selective_counts(ordered,[i<k for i in range(len(ordered))])
    samek=selective_counts(ordered,[i<result['accepted'] for i in range(len(ordered))])
    return {**result,'same_correct_retention_yolo':y,'wrong_reduction_equal_correct':y['b']-result['b'],
            'same_output_count_yolo':samek}


def cost(items,responses):
    records=[responses[i['id']] for i in items if i['id'] in responses]
    with_usage=[r for r in records if isinstance(r.get('raw',{}).get('usage',{}).get('total_tokens'),(int,float))]
    seconds=[r['seconds'] for r in records if isinstance(r.get('seconds'),(int,float))]
    modelcounts=Counter(r.get('raw',{}).get('model','unavailable') for r in records)
    return {'required_requests':len(items),'recorded_requests':len(records),
        'completed':sum(r['state']=='completed' for r in records),'failed':sum(r['state']!='completed' for r in records),
        'new_http_attempts':sum(r.get('http_attempts_this_run',1) for r in records),
        'usage_coverage':len(with_usage),'usage_records_without_usage':len(records)-len(with_usage),
        'known_input_tokens':sum(r['raw']['usage'].get('prompt_tokens',0) for r in with_usage),
        'known_output_tokens':sum(r['raw']['usage'].get('completion_tokens',0) for r in with_usage),
        'known_total_tokens':sum(r['raw']['usage']['total_tokens'] for r in with_usage),
        'latency_records':len(seconds),'seconds_median':statistics.median(seconds) if seconds else None,
        'seconds_p95':float(np.percentile(seconds,95)) if seconds else None,
        'summed_request_seconds_not_wall_time':sum(seconds),'actual_response_model_counts':dict(modelcounts)}


def failure_diagnostics(items,responses):
    result=[]
    for item in items:
        rec=responses.get(item['id'])
        if not rec or rec['state']=='completed':continue
        reason=rec.get('provider_error_code') or rec.get('error_type','unavailable')
        raw=rec.get('raw')
        if raw:
            try:
                choice=raw['choices'][0]
                if choice.get('finish_reason')!='stop':reason='finish_reason_'+str(choice.get('finish_reason'))
                else:
                    payload=parse_json_content(choice['message']['content'])
                    if item['task']=='whole':validate_whole_response(payload)
                    else:validate_response_v3(payload)
            except (ValueError,KeyError,TypeError) as exc:
                reason=str(exc) if type(exc) is ValueError else type(exc).__name__
        result.append({'id':item['id'],'task':item['task'],'reason':reason,
                       'http_status':rec.get('http_status')})
    return result


def main(partial=False):
    manifest=load(OUT/'manifest.json');key=load(OUT/'evaluation_key.json')
    pre=load(OUT/'preflight.json');assert sha(OUT/'evaluation_key.json')==pre['evaluation_key_sha256']
    responses={}
    for item in manifest['items']:
        path=OUT/'responses_qwen'/f'{item["id"]}.json'
        if path.exists():
            r=load(path);assert r['request_sha256']==item['request_sha256'];responses[item['id']]=r
    if not partial and len(responses)!=len(manifest['items']):
        raise RuntimeError(f'Incomplete calls: {len(responses)}/{len(manifest["items"])}')
    boxes=[];candidates=[];details=[];unit_adapted=[];object_audit=[]
    labelbyid={r['id']:r for r in key['candidates']}
    for image in key['images']:
        iid=image['id'];whole=responses.get(iid+'_whole')
        wholepred=[]
        if whole and whole['state']=='completed':
            wholepred=[{'class_name':x['top_1_class'],'bbox':x['bbox_xyxy'],
                        'evidence':x} for x in validate_whole_response(whole['result'])['objects']]
        compatible=wholepred
        if whole and whole['state']!='completed' and whole.get('raw',{}).get('choices',[{}])[0].get('finish_reason')=='stop':
            try:
                fixed,changed=whole_coordinate_sensitivity(parse_json_content(whole['raw']['choices'][0]['message']['content']))
                compatible=[{'class_name':x['top_1_class'],'bbox':x['bbox_xyxy'],'evidence':x} for x in fixed['objects']]
                if changed:unit_adapted.append(iid)
            except (ValueError,TypeError,KeyError):pass
        yolo=[{'id':p['id'],'class_name':p['class'],'bbox':p['bbox'],'confidence':p['confidence'],
               'mask_polygon':p['mask_polygon']} for p in image['predictions']]
        accepted=[]
        for p in yolo:
            rec=responses.get(p['id']);ev=validate_response_v3(rec['result']) if rec and rec['state']=='completed' else None
            decision=decide(p['class_name'],p['confidence'],T,ev)
            yes=decision['status']=='accepted'
            if yes:accepted.append(p)
            candidates.append({**labelbyid[p['id']],'source':image['source'],'domain':'lab' if image['source']=='lab' else 'public',
                'yolo_class':p['class_name'],'route':decision['reason'],'accepted':yes,
                'vlm_required':decision['vlm_required'],'response_state':rec['state'] if rec else 'not_called',
                'vlm_top1':ev['top_1_class'] if ev else None})
        methods={'M0_Tp':yolo,'M0_0.40':[p for p in yolo if p['confidence']>=.4],
                 'M0_0.80':[p for p in yolo if p['confidence']>=.8],
                 'M1_whole_VLM':wholepred,'M1_coordinate_sensitivity':compatible,'M2_selective':accepted}
        for method,predictions in methods.items():
            score=score_boxes(image['gt'],predictions)
            boxes.append({'image_id':iid,'source':image['source'],'domain':'lab' if image['source']=='lab' else 'public',
                'method':method,**score})
            owner={r['prediction']:r['gt'] for r in score['pairs']}
            for pi,pred in enumerate(predictions):
                gi=owner.get(pi)
                object_audit.append({'image_id':iid,'source':image['source'],'method':method,
                    'prediction_id':pred.get('id',f'{iid}_o{pi+1:03d}'),'class_name':pred['class_name'],
                    'confidence':pred.get('confidence'),'box_xyxy_normalized':json.dumps(pred['bbox']),
                    'matched_gt_index':gi,'matched_gt_class':image['gt'][gi]['class_name'] if gi is not None else None,
                    'correct_relative_to_original_GT':gi is not None and image['gt'][gi]['class_name']==pred['class_name']})
        details.append({'id':iid,'source':image['source'],'image':image['image'],'gt':image['gt'],
            'whole_state':whole['state'] if whole else 'pending','methods':methods})
    scopes={'public':[r for r in boxes if r['domain']=='public'],
            'lab':[r for r in boxes if r['domain']=='lab']}
    for source in ['codd','instseg','glassdebris']:scopes[source]=[r for r in boxes if r['source']==source]
    common={scope:{method:aggregate_boxes([r for r in rows if r['method']==method])
                   for method in methods} for scope,rows in scopes.items()}
    valid_ids={x['id'] for x in key['images'] if responses.get(x['id']+'_whole',{}).get('state')=='completed'}
    valid_subset={domain:{method:aggregate_boxes([r for r in boxes if r['domain']==domain and
        r['image_id'] in valid_ids and r['method']==method]) for method in methods} for domain in ('public','lab')}
    selective={}
    for domain in ('public','lab'):
        domainrows=[r for r in candidates if r['domain']==domain]
        for scope,pool in [('full',domainrows),('localized',[r for r in domainrows if r['localized']]),
            ('medium',[r for r in domainrows if .4<=r['confidence']<.8]),
            ('medium_localized',[r for r in domainrows if .4<=r['confidence']<.8 and r['localized']])]:
            selective[f'{domain}_{scope}']=matched_retention(pool,[r['accepted'] for r in pool])
    costs={}
    for domain in ('public','lab'):
        ids={x['id'] for x in key['images'] if (x['source']=='lab')==(domain=='lab')}
        costs[domain]={task:cost([i for i in manifest['items'] if i['image_id'] in ids and i['task']==task],responses)
                       for task in ('whole','target')}
    existing=load(ROOT/'artifacts/frozen_v3_r1_r2_val700_20260928/summary.json')
    result={'status':'partial_not_final' if partial else 'complete','frozen_manifest_sha256':sha(OUT/'manifest.json'),
        'scoring':'class-agnostic maximum-cardinality then maximum-total-IoU Box matching, cutoff=.50; fixed mask matching for candidate accounting',
        'test_used_for_retuning':False,'new_manual_review':False,'common_box_results':common,
        'whole_valid_response_subset_diagnostic':valid_subset,
        'same_candidate_mask_results':selective,'costs':costs,
        'progress':{'recorded':len(responses),'required':len(manifest['items']),
                    'states':dict(Counter(r['state'] for r in responses.values()))},
        'whole_coordinate_sensitivity':{'rule':'Only consistent integer 0..1000 coordinates divided by 1000; no other repair',
            'adapted_image_ids':unit_adapted,'count':len(unit_adapted),'not_primary_protocol_result':True},
        'execution_amendment':load(OUT/'execution_amendment.json') if (OUT/'execution_amendment.json').exists() else None,
        'failure_diagnostics':failure_diagnostics(manifest['items'],responses),
        'historical_val700_R1_R2':{'source_sha256':sha(ROOT/'artifacts/frozen_v3_r1_r2_val700_20260928/summary.json'),
            'different_sample_not_pooled_with_60':True,'strategies':existing['strategies']},
        'per_image':boxes,'candidates':candidates}
    save(OUT/('partial_result.json' if partial else 'result.json'),result)
    if not partial:
        save(OUT/'visualization_data.json',details)
        for name,rows in [('per_image',boxes),('per_candidate',candidates),('per_output_object_audit',object_audit)]:
            simple=[{k:v for k,v in r.items() if not isinstance(v,(list,dict))} for r in rows]
            with (OUT/f'{name}.csv').open('w',encoding='utf-8-sig',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(simple[0]));w.writeheader();w.writerows(simple)
    print(json.dumps({'progress':result['progress'],'public':common['public'],'lab':common['lab']},ensure_ascii=False,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--partial',action='store_true');a=p.parse_args();main(a.partial)
