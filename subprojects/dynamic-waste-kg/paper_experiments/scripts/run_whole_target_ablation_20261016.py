"""Freeze and run the approved 60-image M0/M1/M2 comparison; no training.

Preparation and API execution are separate commands. Raw responses are saved
once, including failures. Exact request caches only; no best-of sampling.
"""
from __future__ import annotations

import argparse
import base64
from collections import Counter
from datetime import datetime,timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from wastekg.llm.attribute_reviewer import pilot_config, normalize_transport_content
from wastekg.llm.pure_qwen_prompt import SYSTEM_PROMPT_V3,USER_PROMPT_V3
from wastekg.paper.whole_target_ablation import parse_json_content,validate_whole_response,match_iou
from wastekg.perception.pure_qwen_verifier import validate_response_v3
from scripts.llm.run_pure_qwen_verifier import payload_for,request_hash

OUT=ROOT/'artifacts/whole_target_v3_same_images_20261016'
PLAN=ROOT/'artifacts/manuscript_revision_20261015'
PUBLIC_CACHE=ROOT/'artifacts/waste10_full_C_selective_qwen_independent_test_20260924/public_test_cache.json'
MODEL='qwen3.8-max'


def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def now():return datetime.now(timezone.utc).isoformat()
def save(p,obj):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(p)


def helper_module(name,filename):
    spec=importlib.util.spec_from_file_location(name,ROOT/'paper_experiments/scripts'/filename)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def make_payload(manifest,item):
    if item['task']=='target':
        return payload_for({'system':manifest['prompts']['instance_system'],
                            'user':manifest['prompts']['instance_user']},item,MODEL)
    content=[{'type':'text','text':manifest['prompts']['whole_image_user']}]
    content.append({'type':'image_url','image_url':{'url':
        'data:image/jpeg;base64,'+base64.b64encode(Path(item['paths'][0]).read_bytes()).decode()}})
    return {'model':MODEL,'temperature':0,'enable_thinking':False,'max_tokens':16384,
            'messages':[{'role':'system','content':manifest['prompts']['whole_image_system']},
                        {'role':'user','content':content}]}


def prepare():
    import numpy as np
    from PIL import Image
    from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
    from wastekg.yolo.image_pipeline import records_from_yolo_result
    if (OUT/'manifest.json').exists():
        print('Already frozen:',OUT/'manifest.json');return
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'pairs').mkdir(exist_ok=True);(OUT/'whole_images').mkdir(exist_ok=True)
    selected=load(PLAN/'images60_manifest.json')['records'];assert len(selected)==60
    prompts=load(PLAN/'frozen_prompts.json')
    assert prompts['instance_system']==SYSTEM_PROMPT_V3 and prompts['instance_user']==USER_PROMPT_V3
    public=load(PUBLIC_CACHE)
    weights=Path(public['weights']);assert sha(weights)==public['weights_sha256']
    assert len(public['classes'])==10
    expected={r['image']:r for r in public['records']}
    helper=helper_module('ablation_crop_helper','calibrate_model_c_vlm_thresholds.py')
    raster=helper_module('ablation_raster_helper','cache_model_c_public_test.py').rasterize
    gtcaches={};images=[];items=[];offline=[];lab_model=None
    lab_predfile=OUT/'lab_predictions.json'
    labpred=load(lab_predfile) if lab_predfile.exists() else {}
    import torch
    if torch.cuda.is_available():
        free,total=torch.cuda.mem_get_info();print('GPU free/total GiB',round(free/2**30,2),round(total/2**30,2),flush=True)
        if free<2.5*2**30:raise RuntimeError('Insufficient GPU free memory for bounded inference')
    for index,row in enumerate(selected,1):
        image=Path(row['image']);assert sha(image)==row['image_sha256']
        dataset=image.parents[2];label=dataset/'labels/test'/f'{image.stem}.txt'
        gtfile=dataset/'labels/test.cache'
        if dataset not in gtcaches:
            cached=np.load(gtfile,allow_pickle=True).item()
            gtcaches[dataset]={Path(x['im_file']).name:x for x in cached['labels']}
        gt=gtcaches[dataset][image.name]
        with Image.open(image) as im:
            w,h=im.size
        polygons=[(np.asarray(s)*[w,h]).tolist() for s in gt['segments']]
        gtclasses=[int(x) for x in gt['cls'].reshape(-1)]
        gtrows=[]
        for cls,bb,polygon in zip(gtclasses,gt['bboxes'],polygons):
            x,y,bw,bh=map(float,bb)
            gtrows.append({'class_name':public['classes'][str(cls)],
                           'bbox':[x-bw/2,y-bh/2,x+bw/2,y+bh/2],'polygon':polygon})
        if row['source']!='lab':
            record=expected[image.name]
            assert record['image_sha256']==sha(image) and record['label_sha256']==sha(label)
            assert record['gt_classes']==gtclasses
            predictions=record['predictions'];matrix=np.asarray(record['mask_iou'],dtype=float)
        else:
            if image.name not in labpred:
                if lab_model is None:
                    prepare_ultralytics_runtime(ROOT)
                    from ultralytics import YOLO
                    lab_model=YOLO(str(weights))
                    assert {str(k):v for k,v in lab_model.names.items()}==public['classes']
                tic=time.perf_counter()
                result=lab_model.predict(str(image),imgsz=640,rect=False,batch=1,conf=.01,iou=.7,max_det=300,
                    device='0' if torch.cuda.is_available() else 'cpu',half=False,agnostic_nms=False,
                    augment=False,retina_masks=False,save=False,verbose=False)[0]
                labpred[image.name]={'image_sha256':sha(image),'seconds':time.perf_counter()-tic,
                    'speed_ms':result.speed,'predictions':[
                        {'candidate':j+1,'class':p['yolo_class_name'],'confidence':p['yolo_confidence'],
                         'bbox_xyxy':p['bbox_xyxy'],'mask_polygon':p['mask_polygon']}
                        for j,p in enumerate(records_from_yolo_result(result))]}
                save(lab_predfile,labpred)
            assert labpred[image.name]['image_sha256']==sha(image)
            predictions=labpred[image.name]['predictions']
            gm=[raster(p,w,h) for p in polygons];pm=[raster(p['mask_polygon'],w,h) for p in predictions]
            matrix=np.zeros((len(gm),len(pm)),dtype=float)
            for gi,g in enumerate(gm):
                for pi,p in enumerate(pm):
                    union=np.logical_or(g,p).sum()
                    if union:matrix[gi,pi]=np.logical_and(g,p).sum()/union
        keep=[j for j,p in enumerate(predictions) if p['confidence']>=.02]
        fixedmatrix=matrix[:,keep].reshape(len(gtrows),len(keep))
        pairs=match_iou(fixedmatrix);owner={p:g for g,p in pairs}
        imagekey=f'I{index:03d}'
        whole=OUT/'whole_images'/f'{imagekey}.jpg'
        with Image.open(image) as raw:
            full=raw.convert('RGB');full.thumbnail((1600,1200),Image.Resampling.LANCZOS);full.save(whole,quality=93)
        items.append({'id':imagekey+'_whole','task':'whole','image_id':imagekey,
                      'paths':[str(whole.resolve())],'hashes':[sha(whole)]})
        candidate_rows=[]
        for local,original in enumerate(keep):
            p=predictions[original];cid=f'{imagekey}_p{p["candidate"]:03d}'
            candidate_rows.append({'id':cid,**p,'bbox':[p['bbox_xyxy'][0]/w,p['bbox_xyxy'][1]/h,
                p['bbox_xyxy'][2]/w,p['bbox_xyxy'][3]/h]})
            g=owner.get(local)
            offline.append({'id':cid,'image_id':imagekey,'confidence':p['confidence'],
                'localized':g is not None,'gt_index':g,
                'correct':g is not None and p['class']==gtrows[g]['class_name']})
            if .4<=p['confidence']<.8:
                paths=helper.make_pair(image,p,OUT/'pairs',cid)
                items.append({'id':cid,'task':'target','image_id':imagekey,'paths':paths,
                    'hashes':[sha(pth) for pth in paths]})
        images.append({**row,'id':imagekey,'width':w,'height':h,'label':str(label),'label_sha256':sha(label),
                       'gt_cache_sha256':sha(gtfile),'predictions':candidate_rows,'gt':gtrows,
                       'matching':pairs,'mask_iou':fixedmatrix.tolist()})
        print('prepare',index,60,row['source'],'candidates',len(keep),'calls',
              sum(.4<=p['confidence']<.8 for p in predictions),flush=True)
    # Scoring labels live separately and are never serialized into API payloads.
    save(OUT/'evaluation_key.json',{'images':images,'candidates':offline})
    manifest={'protocol':'whole_target_v3_same_image_20261016','created_utc':now(),'model':MODEL,
        'thresholds':{'tp':.02,'tr':.4,'ta':.8},'weights':str(weights),'weights_sha256':sha(weights),
        'imgsz':640,'nms_iou':.7,'max_det':300,'rect':False,'half':False,
        'extra_mask_nms':False,'size_edge_filters':False,'selection_uses_gt':False,
        'selection_source_sha256':sha(PLAN/'images60_manifest.json'),
        'prompt_source_sha256':sha(PLAN/'frozen_prompts.json'),'prompts':prompts,
        'token_limits':{'whole':16384,'target':1536},'temperature':0,'enable_thinking':False,
        'execution':'serial; one request per input; no automatic retries',
        'items':items}
    for item in items:item['request_sha256']=request_hash(make_payload(manifest,item))
    save(OUT/'manifest.json',manifest)
    save(OUT/'preflight.json',{'images':60,'sources':dict(Counter(x['source'] for x in selected)),
        'requests':dict(Counter(x['task'] for x in items)),
        'candidates':len(offline),'gt':sum(len(x['gt']) for x in images),
        'public_prediction_cache_sha256':sha(PUBLIC_CACHE),
        'evaluation_key_sha256':sha(OUT/'evaluation_key.json'),
        'logic_review':'M2 only confirms original YOLO classes. GT evaluation only. M1 localization+classification; not a single-factor prompt ablation.',
        'protocol_amendment':'Use frozen production target max_tokens=1536 for exact-cache compatibility; whole-image max_tokens=16384 for longer multi-object output. Input JPEG longest bounds 1600x1200; both quality=93. Text V3 unchanged.'})


def verify_manifest():
    m=load(OUT/'manifest.json')
    assert m['model']==MODEL and m['prompts']['instance_system']==SYSTEM_PROMPT_V3 and m['prompts']['instance_user']==USER_PROMPT_V3
    for i in m['items']:
        assert [sha(p) for p in i['paths']]==i['hashes']
        assert request_hash(make_payload(m,i))==i['request_sha256']
    return m


def index_caches(manifest):
    existing=OUT/'cache_reuse_audit.json'
    if existing.exists():return load(existing)
    wanted={i['request_sha256']:i for i in manifest['items']}
    # Only conventional response folders; never read local config/key files.
    candidates=sorted((ROOT/'artifacts').glob('**/responses_qwen/*.json'))
    found={};checked=0
    for path in candidates:
        if OUT in path.parents:continue
        try:rec=load(path)
        except (ValueError,OSError):continue
        checked+=1
        key=rec.get('request_sha256')
        if key in wanted and rec.get('model')==MODEL:
            # First chronological identical request, never choose by correctness.
            started=rec.get('started_utc','')
            if key not in found or (started,str(path))<(found[key]['started'],found[key]['path']):
                found[key]={'path':str(path),'sha256':sha(path),'started':started,'state':rec.get('state')}
    audit={'checked_records':checked,'exact_matches':len(found),'requests':{
        wanted[k]['id']:v for k,v in found.items()}}
    save(existing,audit);return audit


def run(group,limit):
    manifest=verify_manifest();audit=index_caches(manifest);config=pilot_config('qwen')
    if config.model!=MODEL:raise ValueError('Unexpected model configuration')
    chosen=[i for i in manifest['items'] if group=='all' or i['task']==group]
    if limit:chosen=chosen[:limit]
    for idx,item in enumerate(chosen,1):
        target=OUT/'responses_qwen'/f'{item["id"]}.json'
        if target.exists():
            old=load(target);assert old['request_sha256']==item['request_sha256']
            print(idx,len(chosen),item['id'],old['state'],'cache',flush=True);continue
        source=audit['requests'].get(item['id'])
        if source:
            assert sha(source['path'])==source['sha256']
            rec=load(source['path']);rec.update(cache_reused_from=source['path'],cache_source_sha256=source['sha256'],http_attempts_this_run=0)
            save(target,rec);print(idx,len(chosen),item['id'],rec['state'],'exact_reuse',flush=True);continue
        payload=make_payload(manifest,item);assert request_hash(payload)==item['request_sha256']
        lock=target.with_suffix('.inflight');lock.parent.mkdir(parents=True,exist_ok=True)
        with lock.open('x',encoding='utf-8') as handle:handle.write(now())
        rec={'id':item['id'],'task':item['task'],'model':MODEL,'request_sha256':item['request_sha256'],
             'started_utc':now(),'http_attempts_this_run':1,'response_schema_version':
             'pure_qwen_top1_v3' if item['task']=='target' else 'whole_image_v3_task_adapter_20261015_v1'}
        tic=time.perf_counter()
        try:
            req=urllib.request.Request(config.base_url.rstrip('/')+'/chat/completions',
                data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+config.api_key,'Content-Type':'application/json'})
            with urllib.request.urlopen(req,timeout=300) as response:raw=json.loads(response.read())
            rec['raw']=raw;choice=raw['choices'][0]
            if choice.get('finish_reason')!='stop' or choice['message'].get('refusal'):
                raise ValueError('Incomplete or refused response')
            text,_=normalize_transport_content(choice['message']['content']);data=parse_json_content(text)
            rec['result']=validate_response_v3(data) if item['task']=='target' else validate_whole_response(data)
            rec['state']='completed'
        except Exception as exc:
            rec.update(state='failed',error_type=type(exc).__name__)
            if isinstance(exc,urllib.error.HTTPError):
                rec['http_status']=exc.code
                try:
                    error=json.loads(exc.read());rec['provider_error_code']=error.get('error',{}).get('code')
                except (ValueError,OSError):pass
        rec['seconds']=time.perf_counter()-tic;rec['finished_utc']=now();save(target,rec);lock.unlink()
        print(idx,len(chosen),item['id'],rec['state'],round(rec['seconds'],2),
            'tokens',rec.get('raw',{}).get('usage',{}).get('total_tokens'),flush=True)
        # Stop systemic transport/model/authorization errors before spending all requests.
        per_input_rejection=rec.get('provider_error_code') in {
            'data_inspection_failed','content_filter','content_policy_violation'}
        if rec.get('http_status') in (400,401,403,404,429) and not per_input_rejection:
            raise RuntimeError('Provider preflight failed; saved audit, remaining requests untouched')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mode',choices=['prepare','audit','run'])
    p.add_argument('--group',choices=['whole','target','all'],default='all');p.add_argument('--limit',type=int)
    a=p.parse_args()
    if a.mode=='prepare':prepare()
    elif a.mode=='audit':
        m=verify_manifest();print(json.dumps(index_caches(m),ensure_ascii=False,indent=2))
    else:run(a.group,a.limit)


if __name__=='__main__':main()
