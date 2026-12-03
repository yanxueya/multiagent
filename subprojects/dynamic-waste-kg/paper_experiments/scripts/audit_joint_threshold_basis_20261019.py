"""Reconstruct the original 700-item calibration under a shared fixed GT key.

The calibration archive and later 700-item reassessment are distinct panels.
No model inference, network request, or change to original evidence is made.
"""
from pathlib import Path
import csv,hashlib,json,sys,statistics
import numpy as np
import prepare_frozen_public_test_qwen_sample as sample
import analyze_whole_target_ablation_20261016 as common
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'artifacts/joint_threshold_revision_20261019';OUT.mkdir(exist_ok=True)
def load(p):return json.loads(Path(p).read_text(encoding='utf8'))
def save(n,x):(OUT/n).write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf8')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
src=ROOT/'artifacts/waste10_full_C_vlm_probability_recalibration_20260923'
m=load(src/'manifest.json');replay=load(src/'qwen_replay_final/result.json');old=load(ROOT/'artifacts/top1_agreement_threshold_reassessment_20260924/result.json')
byid={r['id']:r for r in replay['items']}
cache=ROOT/'artifacts/waste10_full_C_validation_thresholds_20260923/public_cache.json'
inventory={(r['image'],int(r['candidate'])):r for r in sample.inventory(load(cache))}
rows=[]
for r in m['items']:
    b=inventory[r['image'],int(r['candidate'])];ev=byid[r['id']].get('vlm_evidence') or {}
    yes=bool(ev) and ev.get('top_1_class')==r['yolo_class']
    rows.append(dict(id=r['id'],image=r['image'],candidate=r['candidate'],confidence=r['confidence'],localized=b['localization_valid'],correct=b['yolo_correct'],accepted=yes,old_localized=r['localization_valid'],old_correct=r['yolo_correct']))
grid=[]
for ta in [.7,.8,.85,.9]:
    for tr in [.3,.4,.5,.6,.7,.8]:
        if tr>=ta:continue
        loc=[r for r in rows if r['localized']]
        mid=[r for r in loc if tr<=r['confidence']<ta];high=[r for r in loc if r['confidence']>=ta]
        accepted=[r for r in mid if r['accepted']]
        ht=sum(r['correct'] for r in high);vt=sum(r['correct'] for r in accepted)
        full=common.matched_retention(loc,[r['confidence']>=ta or (tr<=r['confidence']<ta and r['accepted']) for r in loc])
        grid.append(dict(tr=tr,ta=ta,all_calls=sum(tr<=r['confidence']<ta for r in rows),localized_calls=len(mid),high_n=len(high),high_t=ht,high_precision=ht/len(high) if high else None,review_n=len(accepted),review_t=vt,review_precision=vt/len(accepted) if accepted else None,feasible=bool(high and accepted and ht/len(high)>=.95 and vt/len(accepted)>=.95),combined=full))
feasible=[r for r in grid if r['feasible']];choice=min(feasible,key=lambda r:(r['ta'],r['tr']))
assert choice['tr']==.4 and choice['ta']==.8
oldloc=[r for r in rows if r['old_localized']]; oldmid=[r for r in oldloc if .4<=r['confidence']<.8 and r['accepted']]
assert len(oldloc)==402 and sum(r['old_correct'] for r in oldmid)==103 and len(oldmid)==108
summary=dict(calibration=dict(N=700,images=len({r['image'] for r in rows}),localized=sum(r['localized'] for r in rows),correct=sum(r['correct'] for r in rows),original_localized=402,original_correct=345),criterion=dict(branch_precision_floor=.95,selection='lexicographically smallest (Ta,Tr) among pairs with two nonempty conditional branches reaching the development point-estimate target',not_a_population_or_safety_guarantee=True),chosen=choice,grid=grid,rows=rows,original_selected=old['selected_workpoint'],source_sha256={str(p.relative_to(ROOT)):sha(p) for p in [src/'manifest.json',src/'qwen_replay_final/result.json',cache]},new_api_calls=0)
save('calibration.json',summary)
with (OUT/'calibration_candidate_audit.csv').open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

# Compute actual historical API cost for the frozen later 700-item panel.
checkdir=ROOT/'artifacts/frozen_v3_r1_r2_val700_20260928';check=load(checkdir/'summary.json')
all_rows=check['rows'];all_records={r['id']:load(checkdir/'responses_qwen'/f'{r["id"]}.json') for r in all_rows}
costs={}
for name,pool in [('R1_all700',all_rows),('R2_review400',[r for r in all_rows if .4<=r['confidence']<.8])]:
    items=[dict(id=r['id']) for r in pool];z=common.cost(items,all_records)
    z.pop('new_http_attempts',None) # This revision does not send historical requests again.
    costs[name]=z
costs['savings']={k:1-costs['R2_review400'][k]/costs['R1_all700'][k] for k in ['required_requests','known_total_tokens','summed_request_seconds_not_wall_time']}
save('routing_costs.json',costs)
print(json.dumps(dict(calibration=summary['calibration'],choice={k:v for k,v in choice.items() if k!='combined'},combined=choice['combined'],cost_savings=costs['savings']),ensure_ascii=False,indent=2))
