"""Run the frozen four-field V3 on the fixed 700-item val sample, then replay R1/R2.

Never exposes GT, YOLO class, or confidence to the VLM. No retries. R2 is an
offline route over the same R1 cache, so R2 never incurs another API call.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics
import sys
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.llm.attribute_reviewer import pilot_config, normalize_transport_content
from wastekg.llm.pure_qwen_prompt import SYSTEM_PROMPT_V3, USER_PROMPT_V3, RESPONSE_SCHEMA_VERSION
from wastekg.perception.pure_qwen_verifier import Thresholds, route, validate_response_v3
from scripts.llm.run_pure_qwen_verifier import payload_for, request_hash

MANIFEST = ROOT / 'artifacts/v3_eligibility_validation_sample_20260928/manifest.json'
KEY = MANIFEST.with_name('evaluation_key.json')
BRIDGE = ROOT / 'artifacts/pure_qwen_v3_prompt_bridge_val_20260927'
AUDIT = ROOT / 'artifacts/v2_v3_prompt_review_20260928/cache_reuse_audit.json'
OUT = ROOT / 'artifacts/frozen_v3_r1_r2_val700_20260928'
MODEL = 'qwen3.8-max'
THRESHOLDS = Thresholds(.02, .40, .80)


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, record):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)


def checked_manifest():
    manifest = load(MANIFEST)
    if manifest['system'] != SYSTEM_PROMPT_V3 or manifest['user'] != USER_PROMPT_V3:
        raise ValueError('Frozen V3 prompt mismatch')
    if manifest['response_schema_version'] != RESPONSE_SCHEMA_VERSION or len(manifest['items']) != 700:
        raise ValueError('Frozen sample/schema mismatch')
    for item in manifest['items']:
        if [sha(p) for p in item['paths']] != item['hashes']:
            raise ValueError('Input pair changed: '+item['id'])
    if len({i['id'] for i in manifest['items']}) != 700:
        raise ValueError('Duplicate candidate IDs')
    return manifest


def response_path(item):
    return OUT / 'responses_qwen' / (item['id'] + '.json')


def valid_hashes(manifest, item):
    return {request_hash(payload_for(manifest, item, MODEL, mime))
            for mime in ('image/jpeg', 'image/png')}


def reuse_bridge(manifest):
    audit = load(AUDIT)
    if audit['v3']['verified_reusable_calls'] != len(audit['v3']['reusable']):
        raise ValueError('Bridge audit corrupt')
    items = {i['id']: i for i in manifest['items']}
    for match in audit['v3']['reusable']:
        item = items[match['current_id']]
        source = BRIDGE / 'run' / 'responses_qwen' / (match['historical_id'] + '.json')
        if sha(source) != match['response_sha256']:
            raise ValueError('Bridge response changed')
        rec = load(source)
        if rec.get('model') != MODEL or rec.get('request_sha256') not in valid_hashes(manifest,item):
            raise ValueError('Bridge request mismatch')
        destination = response_path(item)
        if destination.exists():
            old = load(destination)
            if old.get('request_sha256') not in valid_hashes(manifest,item):
                raise ValueError('Existing cache mismatch')
            continue
        rec['id'] = item['id']
        rec['cache_reused_from'] = str(source)
        rec['cache_source_sha256'] = sha(source)
        rec['http_attempts_this_run'] = 0
        write(destination, rec)


def strict_object(pairs):
    record = {}
    for key, value in pairs:
        if key in record:
            raise ValueError('Duplicate JSON key')
        record[key] = value
    return record


def run_one(manifest, item, config):
    cached = response_path(item)
    hashes = valid_hashes(manifest,item)
    if cached.exists():
        rec = load(cached)
        if rec.get('model') != MODEL or rec.get('request_sha256') not in hashes:
            raise ValueError('Existing response not identical request: '+item['id'])
        return item['id'], rec['state'], True
    inflight = cached.with_suffix('.inflight')
    inflight.parent.mkdir(parents=True,exist_ok=True)
    with inflight.open('x', encoding='utf-8') as handle:
        handle.write(item['id'])
    payload = payload_for(manifest,item,MODEL)
    rec = {'id':item['id'], 'model':MODEL, 'request_sha256':request_hash(payload),
           'response_schema_version':RESPONSE_SCHEMA_VERSION,
           'started_utc':datetime.now(timezone.utc).isoformat(),
           'http_attempts_this_run':1}
    started = time.perf_counter()
    try:
        req = urllib.request.Request(config.base_url.rstrip('/')+'/chat/completions',
            data=json.dumps(payload).encode(), headers={
                'Authorization':'Bearer '+config.api_key,'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=config.timeout) as response:
            raw=json.loads(response.read())
        rec['raw']=raw
        if raw['choices'][0].get('finish_reason')!='stop':
            raise ValueError('Incomplete response')
        text,_=normalize_transport_content(raw['choices'][0]['message']['content'])
        text=text.strip()
        if text.startswith('```json') and text.endswith('```'):
            text=text.split('\n',1)[1][:-3].strip()
        rec['result']=validate_response_v3(json.loads(text,object_pairs_hook=strict_object))
        rec['state']='completed'
    except Exception as exc:
        rec.update(state='failed',error_type=type(exc).__name__)
        if isinstance(exc,urllib.error.HTTPError):
            rec['http_status']=exc.code
    rec['seconds']=time.perf_counter()-started
    write(cached,rec)
    inflight.unlink()
    return item['id'],rec['state'],False


def run(manifest,limit,workers):
    config=pilot_config('qwen')
    if config.model != MODEL:
        raise ValueError('Model configuration changed')
    items=manifest['items'][:limit] if limit else manifest['items']
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures=[pool.submit(run_one,manifest,item,config) for item in items]
        for index,future in enumerate(as_completed(futures),1):
            identifier,state,reused=future.result()
            print(f'{index}/{len(items)} {identifier} {state} cache={reused}',flush=True)


def ratio(num,den):
    return {'numerator':num,'denominator':den,'value':num/den if den else None}


def measures(rows):
    a=sum(r['correct'] and r['accepted'] for r in rows)
    b=sum(not r['correct'] and r['accepted'] for r in rows)
    c=sum(r['correct'] and not r['accepted'] for r in rows)
    d=sum(not r['correct'] and not r['accepted'] for r in rows)
    k=a+b
    top=sorted(rows,key=lambda r:(-r['confidence'],r['id']))[:k]
    y=sum(r['correct'] for r in top)
    return {'n':len(rows),'a_correct_accepted':a,'b_wrong_accepted':b,
            'c_correct_not_accepted':c,'d_wrong_not_accepted':d,
            'yolo_correct':ratio(a+c,len(rows)),'accepted_precision':ratio(a,k),
            'coverage':ratio(k,len(rows)),'correct_retention':ratio(a,a+c),
            'wrong_interception':ratio(d,b+d),
            'same_count_yolo':ratio(y,k),'delta_correct_at_same_count':a-y}


def report(manifest):
    eval_key={row['id']:row for row in load(KEY)['items']}
    rows=[]
    for item in manifest['items']:
        path=response_path(item)
        rec=load(path) if path.exists() else {'state':'missing'}
        if path.exists() and rec['request_sha256'] not in valid_hashes(manifest,item):
            raise ValueError('Bad response hash: '+item['id'])
        evidence=rec.get('result') if rec['state']=='completed' else None
        agrees=bool(evidence and validate_response_v3(evidence)['top_1_class']==item['yolo_class'])
        low=route(item['confidence'],THRESHOLDS)
        rows.append({'id':item['id'],'source_group':item['source_group'],
            'image':item['image'],'confidence':item['confidence'],'band':item['confidence_band'],
            'localized':bool(eval_key[item['id']]['localized_iou50']),
            'correct':bool(eval_key[item['id']]['yolo_class_correct']),
            'vlm_state':rec['state'],'vlm_top1':evidence['top_1_class'] if evidence else None,
            'vlm_agrees':agrees,'r1_accepted':agrees,
            'r2_route':low,
            'r2_accepted':low=='accepted' or (low=='vlm_review' and agrees),
            'r2_calls':low=='vlm_review'})
    summaries={}
    for policy in ('r1','r2'):
        selected=[{**r,'accepted':r[policy+'_accepted']} for r in rows]
        summaries[policy]={
            'all_700_E_candidates':measures(selected),
            'localized_only_diagnostic':measures([r for r in selected if r['localized']]),
            'fixed_review_band_040_080':measures([r for r in selected if .4<=r['confidence']<.8]),
            'fixed_review_band_localized':measures([r for r in selected if .4<=r['confidence']<.8 and r['localized']]),
            'by_band':{band:measures([r for r in selected if r['band']==band]) for band in sorted({r['band'] for r in selected})},
            'calls':700 if policy=='r1' else sum(r['r2_calls'] for r in rows)}
    states=Counter(r['vlm_state'] for r in rows)
    usages=[load(response_path(item)).get('raw',{}).get('usage') for item in manifest['items'] if response_path(item).exists()]
    usages=[u for u in usages if isinstance(u,dict)]
    actual_attempts=sum(load(response_path(item)).get('http_attempts_this_run',0)
                        for item in manifest['items'] if response_path(item).exists())
    summary={'status':'complete' if 'missing' not in states else 'partial',
        'source_manifest_sha256':sha(MANIFEST),'evaluation_key_sha256':sha(KEY),
        'frozen_prompt':'pure_qwen_top1_v3','thresholds':{'tp':.02,'tr':.4,'ta':.8},
        'eligibility':'E=1 from class-agnostic predicted-mask NMS only; not GT localization',
        'states':dict(states),'actual_new_http_attempts':actual_attempts,
        'source_reused':700-actual_attempts-states.get('missing',0),
        'usage_known_responses':len(usages),
        'known_token_totals':{k:sum(u.get(k,0) for u in usages) for k in
                              ('prompt_tokens','completion_tokens','total_tokens')},
        'strategies':summaries,'rows':rows}
    write(OUT/'summary.json',summary)
    print(json.dumps({k:v for k,v in summary.items() if k!='rows'},ensure_ascii=False),flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['prepare','run','summarize'])
    parser.add_argument('--allow-api',action='store_true')
    parser.add_argument('--limit',type=int,default=0)
    parser.add_argument('--workers',type=int,choices=[1,2,3],default=3)
    args=parser.parse_args()
    manifest=checked_manifest()
    reuse_bridge(manifest)
    if args.mode=='run':
        if not args.allow_api:
            parser.error('Run requires --allow-api')
        run(manifest,args.limit,args.workers)
    elif args.mode=='summarize':
        report(manifest)
    else:
        print(json.dumps({'items':len(manifest['items']),'bridge_reused':5,
                          'currently_cached':sum(response_path(i).exists() for i in manifest['items']),
                          'new_calls_required':sum(not response_path(i).exists() for i in manifest['items'])},ensure_ascii=False))


if __name__=='__main__':
    main()
