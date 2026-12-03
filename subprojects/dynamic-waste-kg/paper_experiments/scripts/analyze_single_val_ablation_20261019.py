"""Reanalyse the original threshold-development sample, without new API calls."""
from pathlib import Path
import json, csv, hashlib
from analyze_whole_target_ablation_20261016 import matched_retention, cost

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'artifacts/single_val_manuscript_20261019'
SRC=ROOT/'artifacts/waste10_full_C_vlm_probability_recalibration_20260923'
def load(p): return json.loads(p.read_text(encoding='utf-8'))
cal=load(ROOT/'artifacts/joint_threshold_revision_20261019/calibration.json')
rows=cal['rows']; manifest=load(SRC/'manifest.json')['items']
items={x['id']:x for x in manifest}
responses={p.stem:load(p) for p in (SRC/'qwen_run/responses_qwen').glob('*.json')}
assert len(rows)==len(items)==len(responses)==700
for r in rows:
    x=responses[r['id']]
    agrees=x['state']=='completed' and x['result']['top_1_class']==items[r['id']]['yolo_class']
    assert agrees==r['accepted'], (r['id'], agrees, r['accepted'])
strategies={}
for scope,pool in [('all',rows),('localized',[r for r in rows if r['localized']])]:
    strategies[scope]={
        'R0':matched_retention(pool,[True]*len(pool)),
        'R1':matched_retention(pool,[r['accepted'] for r in pool]),
        'R2':matched_retention(pool,[r['confidence']>=.8 or (.4<=r['confidence']<.8 and r['accepted']) for r in pool])}
medium=[r for r in rows if .4<=r['confidence']<.8]
medium_results={scope:matched_retention(pool,[r['accepted'] for r in pool])
    for scope,pool in [('all',medium),('localized',[r for r in medium if r['localized']])]}
costs={k:cost([items[r['id']] for r in pool],responses) for k,pool in [('R1',rows),('R2',medium)]}
for c in costs.values(): c.pop('new_http_attempts',None)
branches={name:matched_retention(pool,[r['accepted'] for r in pool]) for name,pool in [
    ('low',[r for r in rows if r['confidence']<.4]),('medium',medium),('high',[r for r in rows if r['confidence']>=.8])]}
sources=[ROOT/'artifacts/joint_threshold_revision_20261019/calibration.json',SRC/'manifest.json']
result={'sample':{'candidates':700,'images':len(set(r['image'] for r in rows)),
    'localized':sum(r['localized'] for r in rows),'correct':sum(r['correct'] for r in rows)},
    'strategies':strategies,'medium':medium_results,'branches':branches,'costs':costs,
    'rows':rows,'new_api_requests':0,
    'cost_scope':'Final saved attempt per candidate; retry_archive excluded; not total billed retry cost.',
    'retry_archive_files':len(list((SRC/'qwen_run/retry_archive').rglob('*.json'))),
    'source_sha256':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}}
OUT.mkdir(exist_ok=True)
(OUT/'analysis.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
with (OUT/'val700_candidates.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
print(json.dumps({k:v for k,v in result.items() if k not in ('rows','source_sha256')},ensure_ascii=False,indent=2))
