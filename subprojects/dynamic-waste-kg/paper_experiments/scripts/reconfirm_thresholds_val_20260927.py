"""Val-only historical Top-1 routing audit. No training, API calls or test reads.

Fixed-Tp matching is a diagnostic; final-set rematching is computed for the
fully observed direct branch only. Historical V1 responses are never called V3.
"""
from __future__ import annotations

import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from analyze_class_agnostic_mask_nms import mask_nms_keep, maximum_cardinality_matches

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'artifacts/threshold_reconfirmation_val_20260927'
VAL = ROOT / 'artifacts/waste10_full_C_validation_thresholds_20260923'
SAMPLE = ROOT / 'artifacts/waste10_full_C_vlm_probability_recalibration_20260923'
BANDS = ((.30,.40),(.40,.50),(.50,.60),(.60,.70),(.70,.80),(.80,.85),(.85,.90))
FLOORS = (.01,.02,.03,.04,.05)
TAS = (.70,.80,.85,.90,.95)

def load(path):
    return json.loads(path.read_text(encoding='utf-8'))

def band(conf):
    return next((f'{lo:.2f}-{hi:.2f}' for lo,hi in BANDS if lo<=conf<hi), None)

def safe(a,b):
    return a/b if b else None

def matches(record, indices):
    matrix=np.asarray(record['mask_iou'],dtype=np.float32)
    sub=matrix[:,indices] if len(indices) and matrix.size else np.zeros((len(record['gt_classes']),len(indices)))
    return {indices[p]:g for g,p in maximum_cardinality_matches(sub)}

def write_csv(path, rows):
    if not rows: return
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

def analyze(cache, manifest, replay, nms, domain):
    names=cache['classes']; rows=[]; labels={}
    floor_totals={t:dict(candidates=0,matched=0,gt=0) for t in FLOORS}
    direct={t:dict(candidates=0,matched=0,correct=0) for t in TAS}
    for record in cache['records']:
        preds=record['predictions']
        keep=mask_nms_keep(record,.01,.80) if nms else list(range(len(preds)))
        keep.sort(key=lambda i:(-float(preds[i]['confidence']),int(preds[i]['candidate'])))
        cn=record.get('class_names',names)
        owner02=None
        for t in FLOORS:
            ids=[i for i in keep if preds[i]['confidence']>=t]
            owner=matches(record,ids)
            for k,v in [('gt',len(record['gt_classes'])),('candidates',len(ids)),('matched',len(owner))]:
                floor_totals[t][k]+=v
            if t==.02: owner02=owner
        for i in keep:
            pred=preds[i]; conf=float(pred['confidence'])
            if conf<.02: continue
            gi=owner02.get(i)
            row=dict(image=record['image'],candidate=int(pred['candidate']),confidence=conf,
                     localized=gi is not None,correct=gi is not None and pred['class']==cn[str(record['gt_classes'][gi])])
            rows.append(row); labels[(row['image'],row['candidate'])]=row
        for ta in TAS:
            ids=[i for i in keep if preds[i]['confidence']>=ta]
            owner=matches(record,ids)
            direct[ta]['candidates']+=len(ids); direct[ta]['matched']+=len(owner)
            direct[ta]['correct']+=sum(preds[i]['class']==cn[str(record['gt_classes'][g])] for i,g in owner.items())
    floor_curve=[]
    for t,counts in floor_totals.items():
        loss=floor_totals[.01]['matched']-counts['matched']
        floor_curve.append(dict(tp=t,**counts,recall=safe(counts['matched'],counts['gt']),
                                lost_vs_001=loss,budget_gt=int(counts['gt']*.01),eligible=loss<=int(counts['gt']*.01)))
    direct_curve=[]
    for ta,counts in direct.items():
        fixed=sum(r['correct'] for r in rows if r['confidence']>=ta)
        direct_curve.append(dict(ta=ta,**counts,precision_rematched=safe(counts['correct'],counts['candidates']),
                                 correct_fixed=fixed,precision_fixed=safe(fixed,counts['candidates'])))
    if domain!='public': return dict(tp_curve=floor_curve,direct_curve=direct_curve)
    pop=defaultdict(list); sampled=defaultdict(list)
    for row in rows:
        if band(row['confidence']): pop[band(row['confidence'])].append(row)
    for item in manifest['items']:
        key=(item['image'],int(item['candidate']))
        if key not in labels: continue
        response=replay[item['id']]; evidence=response.get('vlm_evidence') or {}
        assert 'vlm_response_valid' in response
        accepted=bool(response['vlm_response_valid'] and evidence.get('top_1_class')==item['yolo_class'])
        sampled[item['confidence_band']].append(dict(**labels[key],accepted=accepted))
    bin_rows=[]
    for low,high in BANDS:
        b=f'{low:.2f}-{high:.2f}'; rs=sampled[b]
        assert rs, f'Unobserved stratum {b}'
        n=len(rs); a=sum(r['accepted'] for r in rs); good=sum(r['correct'] for r in rs)
        ac=sum(r['accepted'] and r['correct'] for r in rs)
        av=sum(r['accepted'] and r['localized'] for r in rs)
        n_pop=len(pop[b]); weight=n_pop/n
        bin_rows.append(dict(band=b,low=low,high=high,population=n_pop,sample=n,
            original_correct=good,accepted=a,accepted_correct=ac,accepted_localized=av,
            correct_rejected=good-ac,error_blocked=n-good-(a-ac),
            precision=safe(ac,a),semantic_precision=safe(ac,av),retention=safe(ac,good),
            estimated_accepted=a*weight,estimated_correct=ac*weight,estimated_localized=av*weight,
            expected_correct_per_call=safe(ac,n),population_correct=sum(r['correct'] for r in pop[b])))
    ranked=sorted(rows,key=lambda r:(-r['confidence'],r['image'],r['candidate']))
    cumulative=np.r_[0,np.cumsum([r['correct'] for r in ranked])]
    policies=[]
    for tr in (.30,.40,.50,.60,.70,.80,.85):
        for ta in (.70,.80,.85,.90):
            if tr>=ta: continue
            bs=[r for r in bin_rows if r['low']>=tr and r['high']<=ta]
            high=[r for r in rows if r['confidence']>=ta]
            calls=sum(b['population'] for b in bs)
            accepted=sum(b['estimated_accepted'] for b in bs)
            correct=sum(b['estimated_correct'] for b in bs)
            localized=sum(b['estimated_localized'] for b in bs)
            k=len(high)+accepted; total=sum(r['correct'] for r in high)+correct
            baseline=int(cumulative[round(k)])
            policies.append(dict(tr=tr,ta=ta,calls=calls,sample=sum(b['sample'] for b in bs),
                medium_accepted=accepted,medium_correct=correct,medium_precision=safe(correct,accepted),
                medium_semantic_precision=safe(correct,localized),
                outputs=k,correct=total,precision=safe(total,k),
                gt_coverage=safe(total,floor_totals[.02]['gt']),same_k_yolo_correct=baseline,
                same_k_yolo_precision=safe(baseline,round(k)),delta_correct_fixed=total-baseline))
    for p in policies:
        # No hand-selected scalar objective: describe the complete tradeoff set.
        p['pareto']=not any(q['precision']>=p['precision'] and q['correct']>=p['correct'] and q['calls']<=p['calls']
            and (q['precision']>p['precision'] or q['correct']>p['correct'] or q['calls']<p['calls'])
            for q in policies)
    return dict(tp_curve=floor_curve,direct_curve=direct_curve,bins=bin_rows,policies=policies)

def main():
    if OUT.exists(): raise FileExistsError(OUT)
    OUT.mkdir(parents=True)
    manifest=load(SAMPLE/'manifest.json'); raw=load(SAMPLE/'qwen_replay_final/result.json')
    assert manifest['split']=='public val' and not manifest['test_split_used']
    replay={r['id']:r for r in raw['items']}
    result=dict(status='validation-only historical V1 Top-1 audit; not V3 calibration',api_calls=0,
        test_used=False,source_manifest_sha256=hashlib.sha256((SAMPLE/'manifest.json').read_bytes()).hexdigest(),
        matching='class-agnostic maximum-cardinality mask IoU50, stable confidence-descending input order',
        limitation='Policy totals use fixed Tp=0.02 pairing, stratified ratio estimates; no final-set joint rematching or selection-adjusted confidence interval.',variants={})
    for domain in ('public','lab'):
        cache=load(VAL/f'{domain}_cache.json')
        assert cache['weights_sha256']==manifest['weights_sha256']
        for nms in (False,True):
            name=f'{domain}_'+('mask_nms080' if nms else 'original')
            result['variants'][name]=analyze(cache,manifest,replay,nms,domain)
            for table,rs in result['variants'][name].items(): write_csv(OUT/f'{name}_{table}.csv',rs)
            print('Completed',name,flush=True)
    (OUT/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(str(OUT))

if __name__=='__main__': main()
