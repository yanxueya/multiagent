"""Ten-case actionable-val YOLO+GLM correction stress test.

This is a balanced development probe, not an accuracy estimate: five matched
YOLO class errors and five matched correct candidates are selected when the
pool permits.  Paid calls require the explicit ``--allow-api`` flag.
"""
from __future__ import annotations

import argparse, base64, hashlib, json, math, sys, time, urllib.request
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES
from wastekg.llm.attribute_reviewer import normalize_transport_content, pilot_config
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime

DATA=ROOT/'datasets/waste11_public_actionable_seqsplit_20260914_v1'
WEIGHTS=ROOT/'artifacts/replay_bc60_evaluation_20260908/c/frozen/last.pt'
OUT_MARGIN=ROOT/'artifacts/actionable_val_vlm_pilot_20260915'
OUT_MEDIUM=ROOT/'artifacts/actionable_val_medium_vlm_pilot_20260915'
OUT=OUT_MARGIN
SEED='actionable-val-vlm-pilot-20260915-v1'
SYSTEM='''You are a construction-waste visual verifier. Classify only the magenta-marked target. Image 1 shows its location in the whole scene; Image 2 is an expanded unmarked crop of the same target. Use visible target evidence, not nearby objects. Select one of the supplied categories or unknown. Descriptions are possible appearances, not mandatory features. Do not infer invisible composition or mechanical properties. Return JSON only with exactly: top_1_class, top_2_class, decision, evidence_for_top_1, evidence_against_top_1. decision is supported, ambiguous, or unknown. Do not output confidence. Evidence lists contain at most three short visible observations.'''
DESCRIPTIONS={
 'concrete':['broken cement-like fragment; may expose embedded stone-like particles in a dense granular matrix'],
 'brick':['manufactured masonry fragment; often fairly uniform fine-grained body with angular or straight remnants'],
 'tile':['thin flat fragment; may have a smooth face and sharp angular fracture edges'],
 'wood':['may show directional grain, elongated fibres, splinters, or a manufactured board form'],
 'gypsum_board':['board fragment; may show sheet-like facing over a fine core at a broken edge'],
 'foam':['light-looking cellular or bead-like structure; cells may appear on a surface or fracture'],
 'metal':['may show sheet folds, manufactured edges, concentrated reflections, coating, or oxidation'],
 'soft_plastic':['thin flexible-looking film or sheet with folds, wrinkles, overlap, or local translucency'],
 'hard_plastic':['formed or moulded object with smooth walls, seams, repeated curves, or rigid fragments'],
 'paperboard':['sheet or board with paper fibres, layered edges, corrugation, printing, or torn edges'],
 'glass':['may transmit background, show concentrated reflections, and have sharp fracture-like edges'],
}

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path,data): path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
def load(path): return json.loads(Path(path).read_text(encoding='utf-8'))
def rank(row): return hashlib.sha256((SEED+'|'+row['image']+'|'+str(row['candidate'])).encode()).hexdigest()

def raster(poly,w,h,size=320):
    arr=np.zeros((size,size),dtype=np.uint8)
    pts=np.asarray([[(round(x/w*(size-1)),round(y/h*(size-1))) for x,y in poly]],dtype=np.int32)
    if pts.shape[1]>=3: cv2.fillPoly(arr,pts,1)
    return arr.astype(bool)

def iou(a,b):
    union=np.logical_or(a,b).sum()
    return float(np.logical_and(a,b).sum()/union) if union else 0.0

def parse_response(raw):
    if raw['choices'][0].get('finish_reason')!='stop': raise ValueError('incomplete response')
    text,_=normalize_transport_content(raw['choices'][0]['message']['content']); text=text.strip()
    if text.startswith('```json') and text.endswith('```'): text=text.split('\n',1)[1][:-3].strip()
    value=json.loads(text)
    required={'top_1_class','top_2_class','decision','evidence_for_top_1','evidence_against_top_1'}
    if set(value)!=required or value['decision'] not in {'supported','ambiguous','unknown'}: raise ValueError('invalid schema')
    if value['top_1_class'] not in {*KNOWN_VISUAL_CLASSES,'unknown'}: raise ValueError('invalid class')
    return value

def prepare(route_mode='margin'):
    if OUT.exists(): raise FileExistsError(OUT)
    OUT.mkdir(); (OUT/'inputs').mkdir(); prepare_ultralytics_runtime(ROOT)
    from ultralytics import YOLO
    from wastekg.yolo.candidate_scores import CandidateScorePredictor
    from wastekg.yolo.image_pipeline import partition_actionable_records, records_from_yolo_result
    images=sorted((DATA/'images/val').glob('*'))
    model=YOLO(str(WEIGHTS)); pool=[]; totals={'images':len(images),'all_candidates':0,'actionable_candidates':0,'small_ignored':0,'route_candidates':0,'matched_route':0,'matched_wrong_route':0}
    # A path list is unexpectedly coalesced by this pinned Ultralytics/dev-Torch
    # combination and exceeds an 8 GB GPU even with batch=1.  Invoke one image
    # at a time so the requested batch size is also the actual resident batch.
    for image_index,image_path in enumerate(images,1):
        result=model.predict(str(image_path),predictor=CandidateScorePredictor,imgsz=640,rect=False,batch=1,conf=.05,iou=.7,max_det=100,device=0,verbose=False)[0]
        with Image.open(image_path) as im: w,h=im.size
        all_records=records_from_yolo_result(result); records,ignored=partition_actionable_records(all_records,image_shape=(h,w),min_short_side_at_640=64)
        totals['all_candidates']+=len(all_records); totals['actionable_candidates']+=len(records); totals['small_ignored']+=len(ignored)
        gt=[]
        for line_no,line in enumerate((DATA/'labels/val'/(image_path.stem+'.txt')).read_text().splitlines(),1):
            v=list(map(float,line.split())); poly=[(x*w,y*h) for x,y in zip(v[1::2],v[2::2])]
            gt.append({'line':line_no,'class':KNOWN_VISUAL_CLASSES[int(v[0])],'mask':raster(poly,w,h)})
        pred_masks=[raster(r['mask_polygon'],w,h) for r in records]
        edges=sorted([(iou(pm,g['mask']),pi,gi) for pi,pm in enumerate(pred_masks) for gi,g in enumerate(gt)],reverse=True)
        matches={}; used=set()
        for overlap,pi,gi in edges:
            if overlap<.5: break
            if pi not in matches and gi not in used: matches[pi]=(gi,overlap); used.add(gi)
        for pi,r in enumerate(records):
            top=r.get('metadata',{}).get('top3',[]); margin=(top[0]['score']-top[1]['score']) if len(top)>=2 else None
            routed=.30<=r['yolo_confidence']<.85
            if route_mode=='margin': routed=routed and margin is not None and margin<.15
            if not routed: continue
            totals['route_candidates']+=1
            match=matches.get(pi)
            if not match: continue
            totals['matched_route']+=1; gi,overlap=match; correct=r['yolo_class_name']==gt[gi]['class']
            totals['matched_wrong_route']+=int(not correct)
            pool.append({'image':image_path.name,'path':str(image_path),'candidate':pi,'record':r,'margin':margin,'gt':gt[gi]['class'],'gt_line':gt[gi]['line'],'mask_iou':overlap,'correct':correct})
        if image_index % 100 == 0: print(f'processed {image_index}/{len(images)}',flush=True)
    wrong=sorted((r for r in pool if not r['correct']),key=rank)[:5]
    correct=sorted((r for r in pool if r['correct'] and r['image'] not in {x['image'] for x in wrong}),key=rank)[:5]
    selected=wrong+correct
    if not wrong: raise RuntimeError('No matched wrong-class review candidates; VLM correction cannot be tested')
    items=[]
    for n,row in enumerate(selected,1):
        ident=f'A{n:02d}'; folder=OUT/'inputs'/ident; folder.mkdir()
        with Image.open(row['path']) as im: rgb=im.convert('RGB')
        x1,y1,x2,y2=row['record']['bbox_xyxy']; bw=x2-x1; bh=y2-y1
        box=[max(0,math.floor(x1-.3*bw)),max(0,math.floor(y1-.3*bh)),min(rgb.width,math.ceil(x2+.3*bw)),min(rgb.height,math.ceil(y2+.3*bh))]
        crop=rgb.crop(box); crop.thumbnail((1024,1024)); crop.save(folder/'crop.png')
        full=rgb.copy(); pts=[tuple(p) for p in row['record']['mask_polygon']]; draw=ImageDraw.Draw(full)
        if len(pts)>=3: draw.line(pts+[pts[0]],fill=(255,0,255),width=max(2,round(max(rgb.size)/350)))
        full.thumbnail((1600,1600)); full.save(folder/'full.png')
        item={k:row[k] for k in ('image','candidate','margin','gt','gt_line','mask_iou','correct')}
        item.update(id=ident,yolo=row['record']['yolo_class_name'],confidence=row['record']['yolo_confidence'],paths=[str(folder/'full.png'),str(folder/'crop.png')])
        item['hashes']=[sha(p) for p in item['paths']]; items.append(item)
    user='Identify the same marked target in both images. Category reference:\n'+json.dumps(DESCRIPTIONS,ensure_ascii=False)
    route={'confidence':'[0.30,0.85)'}
    if route_mode=='margin': route['same_anchor_sigmoid_margin_lt']=.15
    manifest={'status':'frozen_balanced_development_probe_not_accuracy_estimate','dataset':str(DATA),'weights':str(WEIGHTS),'weights_sha256':sha(WEIGHTS),'inference':{'imgsz':640,'rect':False,'batch':1,'conf':.05,'iou':.7,'max_det':100},'actionability':{'min_short_side_at_640':64},'route_mode':route_mode,'route':route,'selection':'up to 5 matched wrong and 5 matched correct; deterministic; one correct image cannot duplicate selected wrong image','pool_totals':totals,'system':SYSTEM,'user':user,'items':items}
    save(OUT/'manifest.json',manifest); print(json.dumps({'pool':totals,'selected_wrong':len(wrong),'selected_correct':len(correct)},ensure_ascii=False,indent=2))

def run(provider='glm'):
    manifest=load(OUT/'manifest.json'); config=pilot_config(provider); responses=OUT/('responses' if provider=='glm' else f'responses_{provider}'); responses.mkdir(exist_ok=True)
    for item in manifest['items']:
        target=responses/(item['id']+'.json')
        if target.exists(): continue
        content=[{'type':'text','text':manifest['user']}]+[{'type':'image_url','image_url':{'url':'data:image/png;base64,'+base64.b64encode(Path(p).read_bytes()).decode()}} for p in item['paths']]
        payload={'model':config.model,'temperature':0,'enable_thinking':False,'max_tokens':1536,'messages':[{'role':'system','content':manifest['system']},{'role':'user','content':content}]}
        start=time.perf_counter(); record={'id':item['id'],'state':'pending','provider':provider,'model':config.model}
        try:
            request=urllib.request.Request(config.base_url+'/chat/completions',data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+config.api_key,'Content-Type':'application/json'})
            with urllib.request.urlopen(request,timeout=config.timeout) as response: raw=json.loads(response.read())
            record.update(state='completed',result=parse_response(raw),raw=raw)
        except Exception as exc: record.update(state='failed',error=f'{type(exc).__name__}: {exc}')
        record['seconds']=time.perf_counter()-start; save(target,record); print(item['id'],record['state'],flush=True)

def report(provider='glm'):
    manifest=load(OUT/'manifest.json'); rows=[]; response_folder=OUT/('responses' if provider=='glm' else f'responses_{provider}')
    for item in manifest['items']:
        response=load(response_folder/(item['id']+'.json')); result=response.get('result',{})
        supported=response['state']=='completed' and result.get('decision')=='supported' and result.get('top_1_class') in KNOWN_VISUAL_CLASSES
        agreement=supported and result['top_1_class']==item['yolo']; replacement=result['top_1_class'] if supported else item['yolo']
        rows.append({**{k:item[k] for k in ('id','image','yolo','gt','confidence','margin','mask_iou','correct')},'state':response['state'],'vlm':result.get('top_1_class'),'decision':result.get('decision'),'agreement':agreement,'replacement':replacement,'replacement_correct':replacement==item['gt'],'seconds':response['seconds']})
    summary={'status':'balanced development stress test; not accuracy estimate','provider':provider,'model':pilot_config(provider).model,'n':len(rows),'yolo_correct':sum(r['correct'] for r in rows),'vlm_top1_correct':sum(r['vlm']==r['gt'] for r in rows),'replacement_correct':sum(r['replacement_correct'] for r in rows),'corrected':sum(not r['correct'] and r['replacement_correct'] for r in rows),'damaged':sum(r['correct'] and not r['replacement_correct'] for r in rows),'conflict_defer_correct_retained':sum(r['correct'] and r['agreement'] for r in rows),'failed':sum(r['state']=='failed' for r in rows),'rows':rows}
    summary['replacement_net_gain']=summary['corrected']-summary['damaged']; save(OUT/('summary.json' if provider=='glm' else f'summary_{provider}.json'),summary)
    route_text='、同锚点Top1−Top2 sigmoid分差<0.15' if manifest.get('route_mode')=='margin' else '；本轮不使用类别分差门槛'
    model_name=summary['model']
    lines=[f'# 可辨认目标验证集：YOLO+{model_name}十例压力测试','',f'本轮是有意平衡的开发诊断，不是准确率估计。候选来自新val；固定C-60、640输入、short-side@640≥64、0.30≤C<0.85{route_text}。','','|ID|YOLO|GT|C|分差|VLM|状态|替换后|','|---|---|---|---:|---:|---|---|---|']
    for r in rows: lines.append(f"|{r['id']}|{r['yolo']}|{r['gt']}|{r['confidence']:.3f}|{r['margin']:.3f}|{r['vlm']}|{r['decision']}|{'正确' if r['replacement_correct'] else '错误'}|")
    lines+=['',f"YOLO原始正确{summary['yolo_correct']}/{len(rows)}；GLM Top-1正确{summary['vlm_top1_correct']}/{len(rows)}；自动替换纠正{summary['corrected']}、改坏{summary['damaged']}、净收益{summary['replacement_net_gain']}。",'', '正式系统仍不默认自动替换：不同类别的supported结果只触发语义冲突/暂缓。该批数据标签尚存在噪声，个案需结合双图人工核验。']
    suffix='' if provider=='glm' else f'_{provider}'
    report_name=('actionable_val_medium_vlm_pilot_20260915'+suffix+'_zh.md') if manifest.get('route_mode')=='medium' else ('actionable_val_vlm_pilot_20260915'+suffix+'_zh.md')
    (ROOT/'paper_experiments/docs'/report_name).write_text('\n'.join(lines)+'\n',encoding='utf-8'); print(json.dumps({k:v for k,v in summary.items() if k!='rows'},ensure_ascii=False,indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('mode',choices=['prepare','run','report']); parser.add_argument('--route-mode',choices=['margin','medium'],default='margin'); parser.add_argument('--provider',choices=['glm','qwen'],default='glm'); parser.add_argument('--allow-api',action='store_true'); args=parser.parse_args()
    OUT=OUT_MEDIUM if args.route_mode=='medium' else OUT_MARGIN
    if args.mode=='prepare': prepare(args.route_mode)
    elif args.mode=='run':
        if not args.allow_api: parser.error('run requires --allow-api')
        run(args.provider)
    else: report(args.provider)
