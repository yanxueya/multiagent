"""Collect existing final mineral10 and V1 evidence, with no new API inference."""
from pathlib import Path
from collections import Counter
import json
import urllib.request

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'artifacts/manuscript_1012_audit_20261013'
def load(path):return json.loads(path.read_text(encoding='utf-8'))
def metrics(rows,accept):
    a=sum(r['correct'] and accept(r) for r in rows)
    b=sum(not r['correct'] and accept(r) for r in rows)
    c=sum(r['correct'] and not accept(r) for r in rows)
    d=sum(not r['correct'] and not accept(r) for r in rows)
    rank=sorted(rows,key=lambda r:(-r['confidence'],r['image'],r['candidate']))
    return dict(n=len(rows),a=a,b=b,c=c,d=d,k=a+b,topk=sum(r['correct'] for r in rank[:a+b]))
audit=load(ROOT/'artifacts/same_pool_confirmation_20260928/result.json')
rows=audit['items']['all']
manifest=load(ROOT/'artifacts/waste10_full_C_vlm_probability_recalibration_20260923/manifest.json')
evidence={'v1_sample':dict(n=len(rows),images=len({r['image'] for r in rows}),localized=sum(r['localized'] for r in rows),correct=sum(r['correct'] for r in rows),valid=sum(r['response_valid'] for r in rows)),
          'v1_system':manifest['system'],'v1_user':manifest['user'],'strata':manifest['selection']['strata']}
for name,pool in [('all700',rows),('common600',[r for r in rows if r['confidence']>=.4]),('medium400',[r for r in rows if .4<=r['confidence']<.8]),('medium_localized',[r for r in rows if .4<=r['confidence']<.8 and r['localized']]),('high200',[r for r in rows if r['confidence']>=.8])]:
    evidence[name]={'yolo':metrics(pool,lambda r:True),'R1':metrics(pool,lambda r:r['accept']),'R2':metrics(pool,lambda r:r['confidence']>=.8 or (.4<=r['confidence']<.8 and r['accept']))}
evidence['source_counts']=dict(Counter(item['source_group'].split('-')[0] for item in manifest['items']))
base=ROOT/'datasets/waste10_public_full_seqsplit_20260922_v1'
counts={}; source_counts={}
for split in ('train','val','test'):
    counts[split]=dict(Counter(int(line.split()[0]) for p in (base/'labels'/split).glob('*.txt') for line in p.read_text(encoding='utf-8-sig').splitlines() if line.strip()))
    source_counts[split]=dict(Counter(p.name.split('_')[0].lower() for p in (base/'images'/split).iterdir() if p.suffix.lower() in {'.jpg','.jpeg','.png','.bmp','.webp'}))
evidence['public_class_raw_counts']=counts; evidence['public_sources_by_split']=source_counts
response=load(ROOT/'artifacts/waste10_full_C_vlm_probability_recalibration_20260923/qwen_run/responses_qwen/PRB0001.json')
evidence['v1_response_keys']=list(response);evidence['v1_response_example']=response['result']
(OUT/'verified_evidence.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in evidence.items() if k not in {'v1_system','v1_user','v1_response_example'}},ensure_ascii=False,indent=2))
extra=[]
for url in ['https://api.crossref.org/works/10.1016/j.autcon.2022.104387','https://api.datacite.org/dois/10.17632/wds85kt64j.3']:
    try:
        with urllib.request.urlopen(url,timeout=18) as r: data=json.load(r)
        extra.append(dict(url=url,data=data))
    except Exception as e:extra.append(dict(url=url,error=str(e)))
(OUT/'reference_metadata_extra.json').write_text(json.dumps(extra,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(extra,ensure_ascii=False)[:5000])
