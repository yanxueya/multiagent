"""Frozen domain-stratified image pilot: all candidates, cached VLM, paired routing."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys
import time
import urllib.request

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from PIL import Image, ImageDraw
import numpy as np
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES
from wastekg.llm.attribute_reviewer import pilot_config
from wastekg.yolo.image_pipeline import records_from_yolo_result
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
spec=importlib.util.spec_from_file_location('probe',Path(__file__).with_name('probe_semantic_review.py'))
probe=importlib.util.module_from_spec(spec); spec.loader.exec_module(probe)
OUT=ROOT/'artifacts/selective_review_natural6_20260914'
WEIGHTS=ROOT/'artifacts/replay_bc60_evaluation_20260908/c/frozen/last.pt'
SEED='selective-review-20260914-v1'

def save(p,d): p.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p): return json.loads(Path(p).read_text(encoding='utf-8'))

def prepare():
    if OUT.exists(): raise FileExistsError(OUT)
    # Freeze image identities before loading any model or inspecting labels.
    images=[]
    for domain,dataset in [('lab','waste11_lab_20260904'),('public','waste11_public_nocdw_20260904_v1')]:
        folder=ROOT/'datasets'/dataset/'images/val'
        paths=sorted([p for p in folder.iterdir() if p.suffix.lower() in {'.jpg','.jpeg','.png'}],key=lambda p:hashlib.sha256((SEED+'|'+domain+'|'+p.name).encode()).hexdigest())[:3]
        for path in paths:
            label=path.parents[2]/'labels/val'/(path.stem+'.txt')
            images.append({'id':f'N{len(images)+1:02d}','domain':domain,'path':str(path),'sha256':sha(path),'label_path':str(label),'label_sha256':sha(label)})
    OUT.mkdir(); save(OUT/'selection.json',{'seed':SEED,'sampling':'3 per domain ranked by seeded filename hash; all candidates retained; not deployment domain proportions','images':images})
    prepare_ultralytics_runtime(ROOT)
    from ultralytics import YOLO
    model=YOLO(str(WEIGHTS)); items=[]
    for source in images:
        with Image.open(source['path']) as im: rgb=im.convert('RGB')
        w,h=rgb.size
        # Square input removes batch-dependent rectangular padding differences.
        r=model.predict(source['path'],imgsz=640,rect=False,conf=.05,iou=.7,max_det=100,device=0,verbose=False)[0]
        records=records_from_yolo_result(r)
        save(OUT/(source['id']+'_candidates.json'),records)
        gts=[]
        for line in Path(source['label_path']).read_text().splitlines():
            v=list(map(float,line.split()))
            gts.append({'class':KNOWN_VISUAL_CLASSES[int(v[0])],'poly':list(zip(v[1::2],v[2::2]))})
        def raster(poly):
            canvas=Image.new('1',(640,640)); ImageDraw.Draw(canvas).polygon([(x*640,y*640) for x,y in poly],fill=1)
            return np.asarray(canvas,dtype=bool)
        gm=[raster(g['poly']) for g in gts]
        pm=[raster([(x/w,y/h) for x,y in d['mask_polygon']]) if len(d['mask_polygon'])>=3 else np.zeros((640,640),dtype=bool) for d in records]
        def iou(a,b):
            union=np.logical_or(a,b).sum()
            return float(np.logical_and(a,b).sum()/union) if union else 0.
        conflicts=set(); conflicting_pairs=[]
        for a in range(len(gm)):
            for b in range(a):
                overlap=iou(gm[a],gm[b])
                if gts[a]['class']!=gts[b]['class'] and overlap>=.8:
                    conflicts.update((a,b)); conflicting_pairs.append([a+1,b+1,overlap])
        edges=[(-iou(g,p),gi,pi) for gi,g in enumerate(gm) for pi,p in enumerate(pm)]
        matches={}; used=set()
        for neg,gi,pi in sorted(edges):
            if -neg<.5: break
            if gi not in used and pi not in matches: matches[pi]=(gi,-neg); used.add(gi)
        source.update(gt_count=len(gts),candidate_count=len(records),mask_matches=len(matches),conflicting_gt_pairs=conflicting_pairs,inference_speed_ms=r.speed)
        for pi,d in enumerate(records):
            ident=f"{source['id']}_d{pi+1:03d}"; folder=OUT/ident; folder.mkdir()
            bbox=d['bbox_xyxy']; x1,y1,x2,y2=bbox; bw=x2-x1; bh=y2-y1
            box=[max(0,math.floor(x1-.3*bw)),max(0,math.floor(y1-.3*bh)),min(w,math.ceil(x2+.3*bw)),min(h,math.ceil(y2+.3*bh))]
            crop=rgb.crop(box); crop.thumbnail((1024,1024)); crop.save(folder/'crop.png')
            full=rgb.copy(); pts=[tuple(p) for p in d['mask_polygon']]; draw=ImageDraw.Draw(full)
            if len(pts)>=3: draw.line(pts+[pts[0]],fill=(255,0,255),width=max(2,round(max(rgb.size)/350)))
            else: draw.rectangle(bbox,outline=(255,0,255),width=2)
            full.thumbnail((1600,1600)); full.save(folder/'full.png')
            gi,overlap=matches.get(pi,(None,0.))
            # Conflict-overlapping unmatched predictions also lack an unambiguous label.
            disputed=(gi in conflicts) or any(iou(pm[pi],gm[g])>=.5 for g in conflicts)
            correct=None if disputed else gi is not None and d['yolo_class_name']==gts[gi]['class']
            paths=[str(folder/'full.png'),str(folder/'crop.png')]
            items.append({'id':ident,'image_id':source['id'],'domain':source['domain'],'paths':paths,'hashes':[sha(p) for p in paths],
                          'yolo_class':d['yolo_class_name'],'confidence':d['yolo_confidence'],'gt_line':None if gi is None else gi+1,
                          'gt_class':None if gi is None else gts[gi]['class'],'mask_iou':overlap,'label_disputed':disputed,'correct':correct,
                          'unmatched':gi is None,'crop_size':crop.size,'crop_box':box})
        print(source['id'],len(records),'candidates',flush=True)
    user='Image 1 locates the magenta-outlined target. Image 2 is its unmarked expanded crop. Judge only the same target. Category reference:\n'+json.dumps({k:[] for k in KNOWN_VISUAL_CLASSES})
    manifest={'status':'development_pilot_not_final_test','seed':SEED,'weights':str(WEIGHTS),'weights_sha256':sha(WEIGHTS),
              'inference':{'imgsz':640,'rect':False,'batch':1,'conf':.05,'iou':.7,'max_det':100},
              'evaluation':'class-blind greedy mask IoU >= .5 at 640x640 polygon raster; unmatched counts incorrect; conflicting labels remain unknown',
              'fixed_thresholds':{'proposal':.05,'review':.30,'accept':.85},'images':images,'items':items,'system':probe.SYSTEM,'user':user}
    save(OUT/'manifest.json',manifest)
    print('TOTAL',len(items),'ROUTED',sum(.3<=x['confidence']<.85 for x in items),flush=True)

def run():
    manifest=read(OUT/'manifest.json'); config=pilot_config('qwen'); folder=OUT/'responses'; folder.mkdir(exist_ok=True)
    mh=sha(OUT/'manifest.json')
    def one(item):
        path=folder/(item['id']+'.json')
        if path.exists(): return item['id'],'cached'
        if [sha(p) for p in item['paths']]!=item['hashes']: raise ValueError('Input drift')
        content=[{'type':'text','text':manifest['user']}]+[{'type':'image_url','image_url':{'url':'data:image/png;base64,'+base64.b64encode(Path(p).read_bytes()).decode()}} for p in item['paths']]
        payload={'model':config.model,'temperature':0,'enable_thinking':False,'max_tokens':1536,'messages':[{'role':'system','content':manifest['system']},{'role':'user','content':content}]}
        rec={'id':item['id'],'state':'pending','model':config.model,'manifest_sha256':mh,'request_sha256':hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()}
        with path.open('x',encoding='utf-8') as f: json.dump(rec,f)
        start=time.perf_counter()
        try:
            req=urllib.request.Request(config.base_url+'/chat/completions',data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+config.api_key,'Content-Type':'application/json'})
            with urllib.request.urlopen(req,timeout=config.timeout) as response: rec['raw']=json.loads(response.read())
            rec['result']=probe.parse(rec['raw']); rec['state']='completed'
        except Exception as exc: rec.update(state='failed',error=type(exc).__name__)
        rec['seconds']=time.perf_counter()-start; save(path,rec)
        return item['id'],rec['state']
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs=[pool.submit(one,item) for item in manifest['items']]
        for n,future in enumerate(as_completed(jobs),1): print(n,len(jobs),*future.result(),flush=True)

def summarize():
    m=read(OUT/'manifest.json'); records=[]
    for item in m['items']:
        p=OUT/'responses'/(item['id']+'.json'); rec=read(p) if p.exists() else {'state':'missing'}
        result=rec.get('result',{})
        records.append({**item,'response_state':rec['state'],'agreement':rec['state']=='completed' and result.get('decision')=='supported' and result.get('top_1_class')==item['yolo_class'],
                        'vlm_class':result.get('top_1_class'),'seconds':rec.get('seconds'), 'tokens':rec.get('raw',{}).get('usage',{}).get('total_tokens')})
    if any(r['response_state'] in ('missing','pending') for r in records): raise ValueError('Incomplete pilot')
    def metric(name,accepted,called,subset):
        chosen=[r for r in subset if accepted(r)]; known=[r for r in chosen if r['correct'] is not None]; unknown=len(chosen)-len(known)
        errors=sum(not r['correct'] for r in known); correct_total=sum(r['correct'] is True for r in subset)
        wrong_total=sum(r['correct'] is False for r in subset)
        calls=[r for r in subset if called(r)]
        accepted_matched=[r for r in chosen if not r['unmatched'] and not r['label_disputed']]
        return {'name':name,'candidates':len(subset),'accepted':len(chosen),'coverage':len(chosen)/len(subset) if subset else None,
                'accepted_correct':sum(r['correct'] is True for r in chosen),'accepted_wrong':errors,'accepted_label_unknown':unknown,
                'accepted_error_rate_known':errors/len(known) if known else None,'error_rate_lower_bound':errors/len(chosen) if chosen else None,
                'error_rate_upper_bound':(errors+unknown)/len(chosen) if chosen else None,
                'correct_total':correct_total,'wrong_total':wrong_total,'correct_deferred':correct_total-sum(r['correct'] is True for r in chosen),
                'wrong_deferred':wrong_total-errors,'vlm_calls':len(calls),'vlm_failures_in_route':sum(r['response_state']!='completed' for r in calls),
                'accepted_unmatched':sum(r['unmatched'] for r in chosen),'accepted_matched_count':len(accepted_matched),
                'accepted_matched_wrong_class':sum(not r['correct'] for r in accepted_matched),
                'serial_http_seconds_sum':sum(r['seconds'] or 0 for r in calls),'tokens_sum':sum(r['tokens'] or 0 for r in calls)}
    def fixed(rows):
        return [metric('YOLO_conf030',lambda r:r['confidence']>=.3,lambda r:False,rows),
                metric('YOLO_conf085',lambda r:r['confidence']>=.85,lambda r:False,rows),
                metric('all_review',lambda r:r['agreement'],lambda r:True,rows),
                metric('selective_030_085',lambda r:r['confidence']>=.85 or (.3<=r['confidence']<.85 and r['agreement']),lambda r:.3<=r['confidence']<.85,rows)]
    grid=[]
    for t in [.05,.1,.2,.3,.4,.5,.6,.7,.8,.85,.9,.95]: grid.append(metric(f'YOLO_{t}',lambda r:r['confidence']>=t,lambda r:False,records))
    for low in [.05,.1,.2,.3,.4,.5]:
        for high in [.6,.7,.8,.85,.9,.95]:
            if low>=high: continue
            grid.append(metric(f'selective_{low}_{high}',lambda r:r['confidence']>=high or (low<=r['confidence']<high and r['agreement']),lambda r:low<=r['confidence']<high,records))
    summary={'status':'same-development-data exploratory; grid is descriptive only, no frozen threshold selection',
             'fixed':fixed(records),'by_domain':{d:fixed([r for r in records if r['domain']==d]) for d in ('lab','public')},
             'by_image':{im['id']:fixed([r for r in records if r['image_id']==im['id']]) for im in m['images']},
             'response_counts':{s:sum(r['response_state']==s for r in records) for s in ('completed','failed')},
             'label_unknown':sum(r['correct'] is None for r in records),'grid':grid,'items':records}
    same_coverage=[]
    ordered=sorted((r['confidence'] for r in records),reverse=True)
    for reference in summary['fixed']:
        if reference['name'] not in ('all_review','selective_030_085'): continue
        count=reference['accepted']; cutoff=ordered[count-1] if count else 1.1
        baseline=metric('YOLO_same_count_as_'+reference['name'],lambda r:r['confidence']>=cutoff,lambda r:False,records)
        baseline['posthoc_cutoff']=cutoff
        baseline['exact_count_match']=baseline['accepted']==count
        same_coverage.append(baseline)
    summary['same_coverage_diagnostic']=same_coverage
    save(OUT/'summary.json',summary); print(json.dumps({k:v for k,v in summary.items() if k not in ('items','grid','by_image')},ensure_ascii=False,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('mode',choices=['prepare','run','summarize']); p.add_argument('--allow-api',action='store_true'); a=p.parse_args()
    if a.mode=='prepare': prepare()
    elif a.mode=='summarize': summarize()
    elif a.allow_api: run()
    else: p.error('run requires --allow-api')
