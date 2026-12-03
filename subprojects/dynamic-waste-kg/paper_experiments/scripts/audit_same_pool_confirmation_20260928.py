"""Paired semantic confirmation audit; historical V1 evidence, no API calls.

Observable size eligibility and oracle GT eligibility are reported separately.
No production gates or thresholds are changed.
"""
from pathlib import Path
import json
import numpy as np
from analyze_class_agnostic_mask_nms import maximum_cardinality_matches
from evaluate_shape_aware_confirmation_gate import geometry

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'artifacts/same_pool_confirmation_20260928'
def load(p): return json.loads(p.read_text(encoding='utf-8'))
def ratio(a,b): return a/b if b else None

def metrics(rows):
    a=sum(r['correct'] and r['accept'] for r in rows)
    b=sum(not r['correct'] and r['accept'] for r in rows)
    c=sum(r['correct'] and not r['accept'] for r in rows)
    d=sum(not r['correct'] and not r['accept'] for r in rows)
    rank=sorted(rows,key=lambda r:(-r['confidence'],r['image'],r['candidate']))
    correct_k=sum(r['correct'] for r in rank[:a+b])
    return dict(n=len(rows),yolo_correct=a+c,yolo_precision=ratio(a+c,len(rows)),
        a_correct_accept=a,b_wrong_accept=b,c_correct_reject=c,d_wrong_reject=d,
        accepted=a+b,accepted_precision=ratio(a,a+b),coverage=ratio(a+b,len(rows)),
        correct_retention=ratio(a,a+c),error_rejection=ratio(d,b+d),
        same_pool_same_k_yolo_correct=correct_k,delta_correct_at_k=a-correct_k,
        invalid_responses=sum(not r['response_valid'] for r in rows))

def main():
    if OUT.exists(): raise FileExistsError(OUT)
    cache=load(ROOT/'artifacts/waste10_full_C_validation_thresholds_20260923/public_cache.json')
    base=ROOT/'artifacts/waste10_full_C_vlm_probability_recalibration_20260923'
    manifest=load(base/'manifest.json'); replay=load(base/'qwen_replay_final/result.json')
    responses={r['id']:r for r in replay['items']}
    result={'split':'public val','api_calls':0,'prompt':'historical V1, valid Top-1 agreement; ignore decision',
        'scope':'raw fixed-sample paired diagnostic, no population expansion; not V3 calibration',
        'matching':'one-to-one class-agnostic maximum-cardinality IoU50 within eligible Tp>=0.02 full population, fixed before interval selection and VLM decisions',
        'size_rule':'short side at 640 >=64 OR (aspect>=3 AND long side>=128 AND mask area>=1024); historical sensitivity rule, not proven localization or physical graspability',
        'results':[],'items':{}}
    for eligible in ('all','historical_size'):
        lookup={}
        for record in cache['records']:
            preds=record['predictions']; names=record.get('class_names',cache['classes'])
            keep=[i for i,p in enumerate(preds) if p['confidence']>=.02 and (eligible=='all' or geometry(record['shape'],p)['shape_eligible'])]
            keep.sort(key=lambda i:(-preds[i]['confidence'],preds[i]['candidate']))
            mat=np.asarray(record['mask_iou'],dtype=np.float32)
            sub=mat[:,keep] if keep and mat.size else np.zeros((len(record['gt_classes']),len(keep)))
            owner={keep[p]:g for g,p in maximum_cardinality_matches(sub)}
            for i in keep:
                p=preds[i]; g=owner.get(i)
                lookup[(record['image'],int(p['candidate']))]=dict(localized=g is not None,
                    correct=g is not None and p['class']==names[str(record['gt_classes'][g])])
        items=[]
        for item in manifest['items']:
            key=(item['image'],int(item['candidate']))
            if key not in lookup: continue
            response=responses[item['id']]; evidence=response.get('vlm_evidence') or {}
            valid=bool(response['vlm_response_valid'])
            items.append(dict(id=item['id'],image=item['image'],candidate=int(item['candidate']),
                confidence=item['confidence'],response_valid=valid,
                accept=valid and evidence.get('top_1_class')==item['yolo_class'],**lookup[key]))
        result['items'][eligible]=items
        for tr in (.3,.4,.5,.6,.7):
            for ta in (.8,.85):
                pool=[r for r in items if tr<=r['confidence']<ta]
                for oracle in (False,True):
                    rows=[r for r in pool if not oracle or r['localized']]
                    result['results'].append(dict(eligibility=eligible,gt_localized_only=oracle,tr=tr,ta=ta,**metrics(rows)))
    OUT.mkdir()
    (OUT/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps([r for r in result['results'] if r['tr'] in (.3,.4) and r['ta']==.8],ensure_ascii=False,indent=2))

if __name__=='__main__': main()
