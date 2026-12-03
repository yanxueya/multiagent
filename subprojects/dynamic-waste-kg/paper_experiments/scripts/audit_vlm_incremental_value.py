"""Offline attribution audit; fixed caches, no calls, training or threshold search."""
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'artifacts/val_pure_qwen_unweighted_20260916_v2'
OUT = ROOT / 'artifacts/vlm_incremental_value_20260922'
NAMES = ['concrete','brick','tile','wood','gypsum_board','foam','metal','soft_plastic','hard_plastic','paperboard','glass']

def load(p):
    return json.loads(p.read_text(encoding='utf-8'))

def fold(c, taxonomy):
    return 'mineral_aggregate' if taxonomy == 'mineral10' and c in {'brick','concrete'} else c

def compare(rows):
    ordered = sorted(rows, key=lambda r: (-r['confidence'], r['id']))
    k = sum(r['accept'] for r in rows)
    chosen = {r['id'] for r in ordered[:k]}
    for r in rows:
        r['yolo_same_count'] = r['id'] in chosen
    a = sum(r['correct'] and r['accept'] for r in rows)
    b = sum(r['correct'] and r['yolo_same_count'] for r in rows)
    t = sum(r['correct'] for r in rows)
    return dict(n=len(rows), accepted=k, correct_total=t, vlm_correct=a,
                yolo_same_count_correct=b, net_correct=a-b,
                vlm_precision=a/k if k else None, yolo_precision=b/k if k else None,
                correct_retention=a/t if t else None,
                error_interception=1-(k-a)/(len(rows)-t) if len(rows)>t else None,
                shared=sum(r['accept'] and r['yolo_same_count'] for r in rows),
                vlm_only_correct=sum(r['correct'] and r['accept'] and not r['yolo_same_count'] for r in rows),
                yolo_only_correct=sum(r['correct'] and not r['accept'] and r['yolo_same_count'] for r in rows))

def bootstrap(rows, repetitions=2000):
    # Resample whole images and re-select the confidence baseline at each draw.
    ordered = sorted(rows, key=lambda r: (-r['confidence'], r['id']))
    groups = sorted({r['image'] for r in rows})
    ix = {g:i for i,g in enumerate(groups)}
    gi = np.array([ix[r['image']] for r in ordered])
    y = np.array([r['correct'] for r in ordered], dtype=int)
    v = np.array([r['accept'] for r in ordered], dtype=int)
    rng = np.random.default_rng(20260922)
    differences = []
    for _ in range(repetitions):
        multiplicity = rng.multinomial(len(groups), np.full(len(groups),1/len(groups)))[gi]
        k = int(np.dot(multiplicity, v))
        if not k:
            continue
        take = np.clip(k-(np.cumsum(multiplicity)-multiplicity),0,multiplicity)
        differences.append(100*(np.dot(multiplicity,y*v)-np.dot(take,y))/k)
    return {'unit':'image, conditional on images represented in this candidate scope',
            'groups':len(groups), 'repetitions':repetitions,
            'precision_gain_pp_percentile95':np.quantile(differences,[.025,.975]).tolist()}

def band_control(rows):
    # Preserve VLM acceptance counts within confidence deciles; compare both
    # highest confidence and random acceptance, without selecting on truth.
    bands = defaultdict(list)
    for r in rows:
        bands[min(9,int(r['confidence']*10))].append(r)
    rng = np.random.default_rng(7321)
    null = np.zeros(10000,dtype=int)
    target = 0
    details = []
    for band, rs in sorted(bands.items()):
        k = sum(r['accept'] for r in rs)
        t = sum(r['correct'] for r in rs)
        b = sum(r['correct'] for r in sorted(rs,key=lambda r:(-r['confidence'],r['id']))[:k])
        target += b
        null += rng.hypergeometric(t,len(rs)-t,k,size=10000)
        details.append(dict(band=band/10,n=len(rs),accepted=k,correct=t,top_conf_correct=b))
    actual = sum(r['correct'] and r['accept'] for r in rows)
    return {'same_band_top_conf_correct':target,'vlm_minus_same_band_top_conf':actual-target,
            'random_within_band_correct_mean':float(null.mean()),
            'descriptive_permutation_p_one_sided':float((1+sum(null>=actual))/(1+len(null))),
            'warning':'Exploratory candidate-level exchangeability; not independent evidence with repeated objects.',
            'bands':details}

def main():
    OUT.mkdir(exist_ok=True)
    mp = BASE/'manifest.json'
    hp = ROOT/'artifacts/full_medium262_human_review_20260916/result.json'
    cp = ROOT/'artifacts/current_c_lowconf_fullval_max300_20260916/cache.json'
    m,h,cache = load(mp),load(hp),load(cp)
    truths=[]
    for im,rec in zip(m['images'],cache['records'],strict=True):
        assert im['image']==rec['image']
        truths.append([NAMES[rec['gt_classes'][i]] for i in im['gt_ids']])
    output={'status':'offline exploratory cache audit','api_calls':0,'thresholds':[.1,.2,.8],
            'hashes':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [mp,hp,cp]},'scopes':{}}
    all_rows=[]
    for taxonomy in ['waste11','mineral10']:
        f=lambda c:fold(c,taxonomy)
        full=[]
        for item in m['items']:
            conf=item['confidence']
            if conf<.1: continue
            v=None
            if .2<=conf<.8:
                rec=load(BASE/'responses_qwen'/f"{item['id']}.json")
                assert rec['state']=='completed'
                v=rec['result']
            accept=conf>=.8 or bool(v and v['decision']=='supported' and f(v['top_1_class'])==f(item['yolo_class']))
            g=item['gt_index']
            correct=g is not None and f(item['yolo_class'])==f(truths[item['image_index']][g])
            full.append(dict(id=item['id'],image=item['image'],confidence=conf,correct=correct,accept=accept))
        human=[]
        for r in h['rows']:
            v=r['qwen']
            human.append(dict(id=r['id'],image=r['image'],confidence=r['confidence'],
                correct=bool(r['common_eligible'] and f(r['yolo_class'])==f(r['human_class'])),
                accept=v['decision']=='supported' and f(v['top_1_class'])==f(r['yolo_class']),eligible=r['common_eligible']))
        scopes={'full_original_gt':full,'medium_original_gt':[r.copy() for r in full if .2<=r['confidence']<.8],
                'medium_human_all':human,'medium_human_eligible':[r.copy() for r in human if r['eligible']]}
        for scope,rows in scopes.items():
            key=taxonomy+'/'+scope
            result=compare(rows)
            result['image_bootstrap']=bootstrap(rows)
            result['confidence_band_control']=band_control(rows)
            sources=defaultdict(list)
            for r in rows:
                source='instseg' if r['image'].startswith('instseg_') else 'codd' if r['image'].startswith('codd_') else 'other'
                sources[source].append(r.copy())
                all_rows.append({'scope':key,**r})
            result['by_source']={s:compare(rs) for s,rs in sources.items()}
            output['scopes'][key]=result
    (OUT/'result.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8')
    with (OUT/'candidate_comparison.csv').open('w',encoding='utf-8-sig',newline='') as handle:
        fields=sorted(set().union(*(r.keys() for r in all_rows)))
        writer=csv.DictWriter(handle,fieldnames=fields);writer.writeheader();writer.writerows(all_rows)
    for k,r in output['scopes'].items():
        print(k,{x:r[x] for x in ['n','accepted','vlm_correct','yolo_same_count_correct','net_correct']},r['image_bootstrap'],flush=True)

if __name__=='__main__': main()
