"""Separate val development, reused test panel, and same60 comparison at Ta=.90."""
from pathlib import Path
import json,sys,csv
import numpy as np
import prepare_frozen_public_test_qwen_sample as sample
import analyze_whole_target_ablation_20261016 as common
ROOT=sample.ROOT;OUT=ROOT/'artifacts/ta90_analysis_20261019';OUT.mkdir(exist_ok=True)
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def save(n,x):(OUT/n).write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')
def metrics(rows,yes):
    q=common.matched_retention(rows,yes)
    return q
def val():
    source=ROOT/'artifacts/waste10_full_C_validation_thresholds_20260923/public_cache.json'
    pop=sample.inventory(load(source)); census=[]
    for t in [.7,.75,.8,.85,.9,.95]:
        rows=[dict(id=f'{r["image"]}:{r["candidate"]}',correct=r['yolo_correct'],confidence=r['confidence']) for r in pop if r['confidence']>=t]
        census.append(dict(ta=t,**metrics(rows,[True]*len(rows))))
    rows=load(ROOT/'artifacts/frozen_v3_r1_r2_val700_20260928/summary.json')['rows']; scans=[]
    for ta in [.8,.85,.9]:
        for tr in [.3,.4,.5,.6,.7,.8,.85]:
            if tr>=ta:continue
            for loc in [False,True]:
                p=[r for r in rows if tr<=r['confidence']<ta and (not loc or r['localized'])]
                scans.append(dict(tr=tr,ta=ta,scope='localized' if loc else 'all',**metrics(p,[r['vlm_agrees'] for r in p])))
    ablation=[dict(method='YOLO_all',calls=0,**metrics(rows,[True]*len(rows)))]
    for name,tr,ta in [('R1_all_target',.3,1.0),('R2_three_threshold',.4,.9),('R2_lower_03',.3,.9),('R2_upper_08',.4,.8)]:
        yes=[r['confidence']>=ta or (tr<=r['confidence']<ta and r['vlm_agrees']) for r in rows]
        ablation.append(dict(method=name,calls=sum(tr<=r['confidence']<ta for r in rows),**metrics(rows,yes)))
    save('validation.json',dict(census=census,scans=scans,ablation=ablation,n=700,images=len({r['image'] for r in rows}),
        caveat='No candidate >=.90 in this panel; R1 vs R2 contrasts lower routing only at Ta=.90. Census supplies high branch evidence.',
        tr_selection='Tr=.40 retained as predeclared configuration, not claimed unique minimum satisfying .95 under new upper bound.'))
    print('val census',[(x['ta'],x['a'],x['b']) for x in census],flush=True)
def same():
    # Execute the existing scorer with only explicit parameter/scope additions.
    src=Path(common.__file__).read_text(encoding='utf-8')
    src=src.replace("OUT=ROOT/'artifacts/whole_target_v3_same_images_20261016'","OUT=ROOT/'artifacts/whole_target_ta90_20261019'")
    src=src.replace('T=Thresholds(.02,.4,.8)','T=Thresholds(.02,.4,.9)')
    src=src.replace("methods={'M0_Tp':yolo,","methods={'M0_Tp':yolo,'M0_0.25':[p for p in yolo if p['confidence']>=.25],")
    src=src.replace("<.8]","<.9]").replace("<.8 and","<.9 and")
    src=src.replace("scopes={'public':","scopes={'all':boxes,'public':")
    src=src.replace("for domain in ('public','lab'):","for domain in ('all','public','lab'):")
    src=src.replace("if r['domain']==domain]","if domain=='all' or r['domain']==domain]")
    src=src.replace("if (x['source']=='lab')==(domain=='lab')}","if domain=='all' or (x['source']=='lab')==(domain=='lab')}")
    env={'__file__':common.__file__,'__name__':'ta90_scorer'};exec(compile(src,common.__file__,'exec'),env);env['main']()
def test():
    d=ROOT/'artifacts/threshold_ta90_test600_20261019';m=load(d/'manifest.json');k=load(d/'evaluation_key.json')
    rows=[]
    for item,label in zip(m['items'],k['items']):
        rec=load(d/'responses_qwen'/f'{item["id"]}.json');assert rec['request_sha256']==item['request_sha256']
        yes=rec['state']=='completed' and rec['result']['top_1_class']==label['yolo_class']
        rows.append(dict(id=label['id'],image=label['image'],confidence=label['confidence'],correct=label['yolo_correct'],localized=label['localization_valid'],accepted=yes,weight=label['weight'],band=label['band'],state=rec['state']))
    scopes={name:metrics(p,[r['accepted'] for r in p]) for name,p in [('all',rows),('localized',[r for r in rows if r['localized']])]}
    strata={s['band']:metrics(p:=[r for r in rows if r['band']==s['band']],[r['accepted'] for r in p]) for s in m['strata']}
    pop=k['population'];high=[r for r in pop if r['confidence']>=.9];low=[r for r in pop if r['confidence']<.4]
    a=sum(r['yolo_correct'] for r in high)+sum(r['weight'] for r in rows if r['correct'] and r['accepted'])
    b=sum(not r['yolo_correct'] for r in high)+sum(r['weight'] for r in rows if not r['correct'] and r['accepted'])
    total_correct=sum(r['yolo_correct'] for r in pop);total_wrong=len(pop)-total_correct
    # Correctness is known for the full offline cache. Only acceptance needs sampling.
    c=total_correct-a;dd=total_wrong-b
    estimate=dict(a=a,b=b,c=c,d=dd,n=len(pop),precision=a/(a+b),risk=b/(a+b),coverage=(a+b)/len(pop),correct_retention=a/(a+c),wrong_interception=dd/(b+dd),calls=sum(.4<=r['confidence']<.9 for r in pop),direct=len(high),direct_correct=sum(r['yolo_correct'] for r in high),estimated_not_census=True)
    responses={i['id']:load(d/'responses_qwen'/f'{i["id"]}.json') for i in m['items']}
    comparisons=[]
    for ta in [.8,.9]:
        high=[r for r in pop if r['confidence']>=ta];mid=[r for r in rows if r['confidence']<ta]
        aa=sum(r['yolo_correct'] for r in high)+sum(r['weight'] for r in mid if r['correct'] and r['accepted'])
        bb=sum(not r['yolo_correct'] for r in high)+sum(r['weight'] for r in mid if not r['correct'] and r['accepted'])
        cc=total_correct-aa;de=total_wrong-bb
        assert abs(aa+bb+cc+de-len(pop))<1e-6
        comparisons.append(dict(ta=ta,a=aa,b=bb,c=cc,d=de,N=len(pop),precision=aa/(aa+bb),coverage=(aa+bb)/len(pop),correct_retention=aa/(aa+cc),wrong_interception=de/(bb+de),calls=sum(.4<=r['confidence']<ta for r in pop)))
    save('test600.json',dict(scopes=scopes,strata=strata,population_estimate=estimate,threshold_comparison=comparisons,rows=rows,cost=common.cost(m['items'],responses),images=len({r['image'] for r in rows})))
if __name__=='__main__':
    mode=sys.argv[1] if len(sys.argv)>1 else 'val'
    {'val':val,'same':same,'test':test}[mode]()
