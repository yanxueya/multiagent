"""Build fixed gap samples and optionally call Qwen. Inference/API only; resumable."""
from __future__ import annotations
import argparse, base64, csv, hashlib, json, math, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[2]; sys.path.insert(0,str(ROOT))
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES
from wastekg.llm.attribute_reviewer import normalize_transport_content, pilot_config
BASE=ROOT/'artifacts/qwen_threshold_gaps_20260916'
LOW=ROOT/'artifacts/current_c_lowconf_fullval_max300_20260916/cache.json'
HIGH=ROOT/'artifacts/high_confidence_ta_audit100_20260915'
PROMPT=ROOT/'artifacts/actionable_val_medium_vlm_pilot_20260915/tightened_prompt_v2_manifest.json'
DATA=ROOT/'datasets/waste11_public_actionable_seqsplit_20260914_v1/images/val'

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def load(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def save(p,x): Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')

def prepare():
    if BASE.exists(): raise FileExistsError(BASE)
    BASE.mkdir(); (BASE/'pairs').mkdir(); (BASE/'responses_qwen').mkdir()
    cache=load(LOW); prompt=load(PROMPT); items=[]
    for record in cache['records']:
        source=DATA/record['image']
        for pred_index,pred in enumerate(record['predictions']):
            if not .20<=pred['confidence']<.30: continue
            rid=f'L{len(items)+1:03d}';
            with Image.open(source) as im: rgb=im.convert('RGB')
            full=rgb.copy(); draw=ImageDraw.Draw(full); pts=[tuple(p) for p in pred['mask_polygon']]
            if len(pts)>=3: draw.line(pts+[pts[0]],fill=(255,0,255),width=max(2,round(max(rgb.size)/350)))
            else: draw.rectangle(pred['bbox_xyxy'],outline=(255,0,255),width=max(2,round(max(rgb.size)/350)))
            x1,y1,x2,y2=pred['bbox_xyxy']; bw=x2-x1; bh=y2-y1
            box=(max(0,math.floor(x1-.3*bw)),max(0,math.floor(y1-.3*bh)),min(rgb.width,math.ceil(x2+.3*bw)),min(rgb.height,math.ceil(y2+.3*bh)))
            crop=rgb.crop(box); full.thumbnail((900,700)); crop.thumbnail((900,700))
            fp=BASE/'pairs'/f'{rid}_full.jpg'; cp=BASE/'pairs'/f'{rid}_crop.jpg'; full.save(fp,quality=93); crop.save(cp,quality=93)
            ious=[row[pred_index] for row in record['mask_iou']]
            best=max(range(len(ious)),key=lambda i:ious[i]) if ious else None
            items.append({'id':rid,'band':'low_020_030_full','image':record['image'],'candidate':pred['candidate'],
                'yolo_class':pred['class'],'confidence':pred['confidence'],'short_side_at_640':pred['short_side_at_640'],
                'reference_class':None if best is None or ious[best]<.5 else cache['records'][cache['records'].index(record)]['gt_classes'][best],
                'best_mask_iou':None if best is None else ious[best], 'paths':[str(fp),str(cp)],'hashes':[sha(fp),sha(cp)]})
    high=load(HIGH/'answer_key.json')
    for row in high:
        rid='H'+row['review_id'][1:]
        paths=[]
        for suffix,src in zip(('full','crop'),row['paths']):
            dst=BASE/'pairs'/f'{rid}_{suffix}.jpg'; dst.write_bytes(Path(src).read_bytes()); paths.append(str(dst))
        items.append({'id':rid,'band':'high_'+row['band'],'image':row['image'],'candidate':row['candidate'],
            'yolo_class':row['yolo_class'],'confidence':row['confidence'],'short_side_at_640':row['short_side_at_640'],
            'paths':paths,'hashes':[sha(p) for p in paths]})
    manifest={'status':'frozen Qwen threshold-gap inputs','model':'qwen3.8-max','system':prompt['system'],'user':prompt['user'],
        'source_hashes':{'low_cache':sha(LOW),'high_answer_key':sha(HIGH/'answer_key.json'),'prompt':sha(PROMPT)},
        'sampling':{'low_020_030':'complete actionable population at max_det=300','high':'existing blinded stratified sample; 25 unique images per confidence band'},'items':items}
    save(BASE/'manifest.json',manifest); print({'items':len(items),'low':sum(x['id'].startswith('L') for x in items),'high':sum(x['id'].startswith('H') for x in items)})

def parse(raw):
    if raw['choices'][0].get('finish_reason')!='stop': raise ValueError('incomplete response')
    text,_=normalize_transport_content(raw['choices'][0]['message']['content']); text=text.strip()
    if text.startswith('```json') and text.endswith('```'): text=text.split('\n',1)[1][:-3].strip()
    value=json.loads(text); required={'top_1_class','top_2_class','decision','evidence_for_top_1','evidence_against_top_1'}
    if set(value)!=required or value['decision'] not in {'supported','ambiguous','unknown'}: raise ValueError('invalid schema')
    if value['top_1_class'] not in {*KNOWN_VISUAL_CLASSES,'unknown'}: raise ValueError('invalid class')
    return value

def run_one(item,manifest,config):
    target=BASE/'responses_qwen'/(item['id']+'.json')
    if target.exists(): return item['id'],'cached'
    if [sha(p) for p in item['paths']]!=item['hashes']: raise ValueError('input drift '+item['id'])
    content=[{'type':'text','text':manifest['user']}]+[{'type':'image_url','image_url':{'url':'data:image/jpeg;base64,'+base64.b64encode(Path(p).read_bytes()).decode()}} for p in item['paths']]
    payload={'model':config.model,'temperature':0,'enable_thinking':False,'max_tokens':1536,'messages':[{'role':'system','content':manifest['system']},{'role':'user','content':content}]}
    rec={'id':item['id'],'provider':'qwen','model':config.model,'state':'pending','request_sha256':hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()}; start=time.perf_counter()
    try:
        req=urllib.request.Request(config.base_url+'/chat/completions',data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+config.api_key,'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=config.timeout) as response: raw=json.loads(response.read())
        rec.update(state='completed',result=parse(raw),raw=raw)
    except Exception as exc: rec.update(state='failed',error=f'{type(exc).__name__}: {exc}')
    rec['seconds']=time.perf_counter()-start; save(target,rec); return item['id'],rec['state']

def run(workers):
    manifest=load(BASE/'manifest.json'); config=pilot_config('qwen')
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures=[pool.submit(run_one,x,manifest,config) for x in manifest['items']]
        for n,f in enumerate(as_completed(futures),1): print(n,len(futures),*f.result(),flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('mode',choices=['prepare','run']); ap.add_argument('--allow-api',action='store_true'); ap.add_argument('--workers',type=int,default=3); a=ap.parse_args()
    if a.mode=='prepare': prepare()
    elif not a.allow_api: ap.error('run requires --allow-api because it incurs API usage')
    else: run(a.workers)
