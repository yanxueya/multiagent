"""Immutable Ta=.90 extension of the same-image experiment; exact request reuse."""
from pathlib import Path
import json,sys,shutil,argparse
import run_whole_target_ablation_20261016 as base
from concurrent.futures import ThreadPoolExecutor
ROOT=base.ROOT
OLD=base.OUT
OUT=ROOT/'artifacts/whole_target_ta90_20261019'

def prepare():
    if (OUT/'manifest.json').exists(): return
    OUT.mkdir(parents=True,exist_ok=True); (OUT/'pairs').mkdir(exist_ok=True)
    m=base.load(OLD/'manifest.json'); k=base.load(OLD/'evaluation_key.json')
    helper=base.helper_module('crop90','calibrate_model_c_vlm_thresholds.py')
    extra=[]
    for im in k['images']:
        for p in im['predictions']:
            if .8<=p['confidence']<.9:
                paths=helper.make_pair(Path(im['image']),p,OUT/'pairs',p['id'])
                extra.append(dict(id=p['id'],task='target',image_id=im['id'],paths=paths,hashes=[base.sha(x) for x in paths]))
    m.update(protocol='same_images_ta90_20261019',created_utc=base.now(),thresholds=dict(tp=.02,tr=.4,ta=.9),
        parent_manifest_sha256=base.sha(OLD/'manifest.json'),test_used_to_select_ta=False,
        interpretation='Post-original-test configuration revision; same60 is a reused evaluation panel, not a new untouched test.',
        execution='serial one attempt per exact request; reuse failures as well as valid responses')
    m['items']+=extra
    for item in extra: item['request_sha256']=base.request_hash(base.make_payload(m,item))
    base.save(OUT/'manifest.json',m);shutil.copy2(OLD/'evaluation_key.json',OUT/'evaluation_key.json')
    pre=base.load(OLD/'preflight.json');pre.update(new_target_requests=len(extra),requests={'whole':60,'target':sum(x['task']=='target' for x in m['items'])})
    base.save(OUT/'preflight.json',pre)
    print(json.dumps(pre,ensure_ascii=False),flush=True)

def prepare_test():
    import prepare_frozen_public_test_qwen_sample as sample
    if (OUT/'manifest.json').exists():return
    OUT.mkdir(parents=True,exist_ok=True);(OUT/'pairs').mkdir(exist_ok=True)
    cache=sample.load(sample.CACHE_PATH);rows=sample.inventory(cache)
    old=sample.load(sample.OUT/'manifest.json'); lookup={(i['image'],i['candidate']):i for i in old['items']}
    prompts=base.load(OLD/'manifest.json')['prompts'];items=[];labels=[];strata=[]
    helper=sample.load_helper()
    for lo,hi in ((.4,.5),(.5,.6),(.6,.7),(.7,.8),(.8,.85),(.85,.9)):
        pool=sorted([r for r in rows if lo<=r['confidence']<hi],key=lambda r:r['selection_rank'])
        picked=pool[:100];assert len(picked)==100
        band=f'{lo:.2f}-{hi:.2f}'
        strata.append(dict(band=band,population=len(pool),sample=100))
        for r in picked:
            ident=f'T90{len(items)+1:04d}'; previous=lookup.get((r['image'],r['candidate']))
            if previous:paths=previous['paths']
            else:paths=helper.make_pair(Path(cache['dataset'])/'images/test'/r['image'],r['prediction'],OUT/'pairs',ident)
            items.append(dict(id=ident,task='target',image_id=r['image'],paths=paths,hashes=[base.sha(x) for x in paths]))
            labels.append({k:v for k,v in r.items() if k!='prediction'}|dict(id=ident,band=band,weight=len(pool)/100))
    m=dict(protocol='ta90_public_test_probability_20261019',created_utc=base.now(),model=base.MODEL,
        thresholds=dict(tp=.02,tr=.4,ta=.9),prompts=prompts,items=items,strata=strata,
        seed=sample.SEED,selection='SHA256 rank within six confidence strata, 100 each; previous lower400 preserved',
        selection_uses_gt=False,size_edge_filter=False,extra_mask_nms=False,
        test_used_for_retuning=False,reused_test_corpus=True,
        source_cache_sha256=base.sha(sample.CACHE_PATH))
    for item in items:item['request_sha256']=base.request_hash(base.make_payload(m,item))
    base.save(OUT/'manifest.json',m)
    base.save(OUT/'evaluation_key.json',dict(items=labels,population=[{k:v for k,v in r.items() if k!='prediction'} for r in rows]))
    base.save(OUT/'preflight.json',dict(requests=600,images=len({x['image_id'] for x in items}),strata=strata))
    print('prepared test600',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['prepare','run']);p.add_argument('--test',action='store_true');a=p.parse_args()
    if a.test:OUT=ROOT/'artifacts/threshold_ta90_test600_20261019';prepare_test()
    else:prepare()
    base.OUT=OUT
    if a.mode=='run':
        import run_frozen_v3_r1_r2_20260928 as worker
        m=base.verify_manifest(); audit=base.index_caches(m); pending=[]
        for item in m['items']:
            dst=OUT/'responses_qwen'/f'{item["id"]}.json'
            if dst.exists():
                assert base.load(dst)['request_sha256']==item['request_sha256']; continue
            src=audit['requests'].get(item['id'])
            if src:
                assert base.sha(src['path'])==src['sha256']
                r=base.load(src['path']);r.update(id=item['id'],cache_reused_from=src['path'],http_attempts_this_run=0)
                base.save(dst,r)
            else: pending.append(item)
        assert all(x['task']=='target' for x in pending)
        base.save(OUT/'execution_amendment.json',dict(workers=2,no_retries=True,pending=len(pending),exact_reuse=len(m['items'])-len(pending)))
        print('pending',len(pending),'exact reuse',len(m['items'])-len(pending),flush=True)
        worker.OUT=OUT; cfg=worker.pilot_config('qwen');assert cfg.model==base.MODEL
        pm={'system':m['prompts']['instance_system'],'user':m['prompts']['instance_user']}
        # Refresh the other running experiment at dispatch time, not only at startup.
        live_sources={}
        for directory in [ROOT/'artifacts/whole_target_ta90_20261019',ROOT/'artifacts/threshold_ta90_test600_20261019']:
            if directory==OUT or not (directory/'manifest.json').exists():continue
            for entry in base.load(directory/'manifest.json')['items']:
                live_sources.setdefault(entry['request_sha256'],[]).append(directory/'responses_qwen'/f'{entry["id"]}.json')
        with ThreadPoolExecutor(max_workers=2) as pool:
            for offset in range(0,len(pending),2):
                batch=[]
                for item in pending[offset:offset+2]:
                    ready=[p for p in live_sources.get(item['request_sha256'],[]) if p.exists()]
                    if ready:
                        source=sorted(ready)[0];r=base.load(source)
                        assert r['request_sha256']==item['request_sha256'] and r['model']==base.MODEL
                        r.update(id=item['id'],cache_reused_from=str(source),cache_source_sha256=base.sha(source),http_attempts_this_run=0,late_cache_reused=True)
                        base.save(OUT/'responses_qwen'/f'{item["id"]}.json',r)
                    else:batch.append(item)
                futures=[pool.submit(worker.run_one,pm,x,cfg) for x in batch]
                for f in futures:
                    ident,state,reused=f.result();rec=base.load(OUT/'responses_qwen'/f'{ident}.json')
                    print(offset,ident,state,round(rec.get('seconds',0),2),flush=True)
                    if rec.get('http_status') in (401,403,404,429):raise RuntimeError('Provider error; stopped without retry')
