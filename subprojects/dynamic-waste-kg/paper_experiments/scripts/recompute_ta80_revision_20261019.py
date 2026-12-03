"""Read-only cache reanalysis for the retained .02/.40/.80 working point.

No inference or network requests are issued. Original manifests and responses
remain unchanged. All new results carry their source hashes.
"""
from pathlib import Path
import csv, hashlib, json, sys
import analyze_whole_target_ablation_20261016 as common

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'artifacts/ta80_revision_20261019'
OUT.mkdir(exist_ok=True)

def load(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def save(n, x): (OUT/n).write_text(json.dumps(x, ensure_ascii=False, indent=2), encoding='utf-8')
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def same():
    # Score the original .80 panel with an added .25 baseline and pooled domain.
    # Read from its original directory, write to this revision only.
    src = Path(common.__file__).read_text(encoding='utf-8')
    src = src.replace("T=Thresholds(.02,.4,.8)", "T=Thresholds(.02,.4,.8)\nINPUT=OUT\nOUT=ROOT/'artifacts/ta80_revision_20261019'")
    for fragment in ["load(OUT/'manifest.json')", "load(OUT/'evaluation_key.json')", "load(OUT/'preflight.json')", "sha(OUT/'evaluation_key.json')", "OUT/'responses_qwen'", "sha(OUT/'manifest.json')", "load(OUT/'execution_amendment.json')", "(OUT/'execution_amendment.json').exists()"]:
        src = src.replace(fragment, fragment.replace('OUT/', 'INPUT/'))
    src = src.replace("methods={'M0_Tp':yolo,", "methods={'M0_Tp':yolo,'M0_0.25':[p for p in yolo if p['confidence']>=.25],")
    src = src.replace("scopes={'public':", "scopes={'all':boxes,'public':")
    src = src.replace("for domain in ('public','lab'):", "for domain in ('all','public','lab'):")
    src = src.replace("if r['domain']==domain]", "if domain=='all' or r['domain']==domain]")
    src = src.replace("if (x['source']=='lab')==(domain=='lab')}", "if domain=='all' or (x['source']=='lab')==(domain=='lab')}")
    env={'__file__':common.__file__, '__name__':'ta80_offline_scorer'}
    exec(compile(src, common.__file__, 'exec'), env)
    env['main']()

def analysis():
    val_source = ROOT/'artifacts/frozen_v3_r1_r2_val700_20260928/summary.json'
    val = load(val_source)['rows']
    def stats(rows, flags): return common.matched_retention(rows, flags)
    panel=[]
    for tr in [.3,.4,.5,.6,.7]:
        for ta in [.8,.85,.9]:
            yes=[r['confidence']>=ta or (tr<=r['confidence']<ta and r['vlm_agrees']) for r in val]
            panel.append(dict(tr=tr,ta=ta,calls=sum(tr<=r['confidence']<ta for r in val), **stats(val,yes)))
    bands=[]
    for lo,hi in [(.3,.4),(.4,.5),(.8,.85),(.85,.9),(.8,.9)]:
        for loc in [False, True]:
            rr=[r for r in val if lo<=r['confidence']<hi and (not loc or r['localized'])]
            bands.append(dict(lo=lo,hi=hi,scope='localized' if loc else 'all', **stats(rr,[r['vlm_agrees'] for r in rr])))
    methods=[dict(method='YOLO_all',calls=0,**stats(val,[True]*len(val))),
             dict(method='R1_all_target',calls=700,**stats(val,[r['vlm_agrees'] for r in val]))]
    for tr,ta,name in [(.4,.8,'R2_retained'),(.3,.8,'lower_03'),(.5,.8,'lower_05'),(.4,.85,'upper_085'),(.4,.9,'upper_09')]:
        methods.append(dict(method=name,calls=sum(tr<=r['confidence']<ta for r in val),**stats(val,[r['confidence']>=ta or (tr<=r['confidence']<ta and r['vlm_agrees']) for r in val])))
    v=load(ROOT/'artifacts/ta90_analysis_20261019/validation.json')
    save('validation.json',dict(census=v['census'],scans=v['scans'],joint_panel=panel,incremental_bands=bands,ablation=methods,n=700,images=len({r['image'] for r in val}),source_sha256=sha(val_source),thresholds=dict(tp=.02,tr=.4,ta=.8)))
    test_source=ROOT/'artifacts/ta90_analysis_20261019/test600.json'
    raw=load(test_source); rr=[r for r in raw['rows'] if .4<=r['confidence']<.8]
    key=load(ROOT/'artifacts/threshold_ta90_test600_20261019/evaluation_key.json');pop=key['population']
    manifest=load(ROOT/'artifacts/threshold_ta90_test600_20261019/manifest.json')
    ids={r['id'] for r in rr};items=[i for i in manifest['items'] if i['id'] in ids]
    responses={i['id']:load(ROOT/'artifacts/threshold_ta90_test600_20261019/responses_qwen'/f'{i["id"]}.json') for i in items}
    high=[r for r in pop if r['confidence']>=.8];low=[r for r in pop if r['confidence']<.4]
    census_correct=sum(r['yolo_correct'] for r in pop)
    a_review=sum(r['weight'] for r in rr if r['correct'] and r['accepted'])
    b_review=sum(r['weight'] for r in rr if not r['correct'] and r['accepted'])
    a_high=sum(r['yolo_correct'] for r in high);b_high=len(high)-a_high
    a=a_high+a_review;b=b_high+b_review
    full=dict(N=len(pop),a=a,b=b,c=census_correct-a,d=len(pop)-census_correct-b,accepted=a+b,precision=a/(a+b),coverage=(a+b)/len(pop),correct_retention=a/census_correct,wrong_interception=(len(pop)-census_correct-b)/(len(pop)-census_correct),calls=sum(.4<=r['confidence']<.8 for r in pop),direct=len(high),direct_correct=a_high,direct_wrong=b_high,low_deferred=len(low),census_correct=census_correct,census_wrong=len(pop)-census_correct,review_correct_estimate=a_review,review_wrong_estimate=b_review,estimated_not_census=True)
    strata=[]
    for s in manifest['strata']:
        if float(s['band'].split('-')[0])>=.8:continue
        pool=[r for r in rr if r['band']==s['band']]
        z=stats(pool,[r['accepted'] for r in pool]);strata.append(dict(**s,**z,weight=s['population']/s['sample'],estimated_a=z['a']*s['population']/s['sample'],estimated_b=z['b']*s['population']/s['sample']))
    assert len(rr)==len(items)==400
    assert abs(a-raw['threshold_comparison'][0]['a'])<1e-8
    save('test400.json',dict(scopes={name:stats(pool,[r['accepted'] for r in pool]) for name,pool in [('all',rr),('localized',[r for r in rr if r['localized']])]},rows=rr,strata=strata,images=len({r['image'] for r in rr}),population_estimate=full,threshold_comparison=raw['threshold_comparison'],cost=common.cost(items,responses),source_sha256=sha(test_source),thresholds=dict(tp=.02,tr=.4,ta=.8)))
    export=[]
    for r in rr: export.append(r)
    with (OUT/'test400_candidate_audit.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(export[0]));w.writeheader();w.writerows(export)
    save('provenance.json',dict(new_http_attempts=0,source_files={str(p.relative_to(ROOT)):sha(p) for p in [val_source,test_source,ROOT/'artifacts/whole_target_v3_same_images_20261016/manifest.json']},thresholds=dict(tp=.02,tr=.4,ta=.8)))
    print(json.dumps(dict(test_images=len({r['image'] for r in rr}),test_counts=stats(rr,[r['accepted'] for r in rr]),population=full),ensure_ascii=False,indent=2))

if __name__=='__main__':
    {'same':same,'analysis':analysis}[sys.argv[1]]()
