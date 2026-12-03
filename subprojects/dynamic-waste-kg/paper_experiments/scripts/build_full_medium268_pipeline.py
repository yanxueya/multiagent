"""Materialize every actionable medium-confidence validation candidate."""
from __future__ import annotations
import csv, hashlib, json, math, shutil, sys
from pathlib import Path
from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[2]; sys.path.insert(0,str(ROOT))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
DATA=ROOT/'datasets/waste11_public_actionable_seqsplit_20260914_v1'
WEIGHTS=ROOT/'artifacts/replay_bc60_evaluation_20260908/c/frozen/last.pt'
DEV=ROOT/'artifacts/medium_confidence_human_audit100_20260915'
DEVQ=ROOT/'artifacts/medium_confidence_human_audit100_all_qwen_20260915/responses_qwen'
FINAL=ROOT/'artifacts/medium_confidence_final_blind76_20260915'
OUT=ROOT/'artifacts/medium_confidence_full268_pipeline_20260915'
PROMPT=ROOT/'artifacts/actionable_val_medium_vlm_pilot_20260915/tightened_prompt_v2_manifest.json'

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def csvmap(p):
    with p.open(encoding='utf-8-sig') as f:return {r['review_id']:r for r in csv.DictReader(f)}

def main():
    if OUT.exists(): raise FileExistsError(OUT)
    OUT.mkdir(); (OUT/'pairs').mkdir(); (OUT/'responses_qwen').mkdir(); (OUT/'remaining_sheets').mkdir()
    dev_answers=json.loads((DEV/'answer_key.json').read_text(encoding='utf-8')); dev_review=csvmap(DEV/'review_form.csv')
    fin_answers=json.loads((FINAL/'answer_key.json').read_text(encoding='utf-8')); fin_review=csvmap(FINAL/'review_form.csv')
    prior={}
    for origin,answers,reviews,response_dir in [('development100',dev_answers,dev_review,DEVQ),('final76',fin_answers,fin_review,FINAL/'responses_qwen')]:
        for a in answers: prior[(a['image'],a['candidate'])]={'origin':origin,'old_id':a['review_id'],'review':reviews[a['review_id']],'response':response_dir/(a['review_id']+'.json')}
    prepare_ultralytics_runtime(ROOT)
    from ultralytics import YOLO
    from wastekg.yolo.image_pipeline import partition_actionable_records, records_from_yolo_result
    model=YOLO(str(WEIGHTS)); pool=[]
    for ix,p in enumerate(sorted((DATA/'images/val').glob('*')),1):
        result=model.predict(str(p),imgsz=640,rect=False,batch=1,conf=.05,iou=.7,max_det=100,device=0,verbose=False)[0]
        with Image.open(p) as im:w,h=im.size
        actionable,_=partition_actionable_records(records_from_yolo_result(result),image_shape=(h,w),min_short_side_at_640=64)
        for candidate,record in enumerate(actionable,1):
            if .30<=record['yolo_confidence']<.85:pool.append({'image':p.name,'path':str(p),'candidate':candidate,'record':record})
        if ix%100==0:print(f'processed {ix}/{len(list((DATA/"images/val").glob("*")))}',flush=True)
    prompt=json.loads(PROMPT.read_text(encoding='utf-8')); items=[]; remaining=[]; combined=[]; reused=0
    for ix,row in enumerate(pool,1):
        aid=f'A{ix:03d}'; rec=row['record']
        with Image.open(row['path']) as im:rgb=im.convert('RGB')
        pts=[tuple(x) for x in rec['mask_polygon']]; full=rgb.copy(); draw=ImageDraw.Draw(full)
        if len(pts)>=3:draw.line(pts+[pts[0]],fill=(255,0,255),width=max(2,round(max(rgb.size)/350)))
        else:draw.rectangle(rec['bbox_xyxy'],outline=(255,0,255),width=max(2,round(max(rgb.size)/350)))
        x1,y1,x2,y2=rec['bbox_xyxy']; bw=x2-x1; bh=y2-y1; box=(max(0,math.floor(x1-.3*bw)),max(0,math.floor(y1-.3*bh)),min(rgb.width,math.ceil(x2+.3*bw)),min(rgb.height,math.ceil(y2+.3*bh)))
        crop=rgb.crop(box); full.thumbnail((900,700)); crop.thumbnail((900,700)); fp=OUT/'pairs'/f'{aid}_full.jpg';cp=OUT/'pairs'/f'{aid}_crop.jpg';full.save(fp,quality=93);crop.save(cp,quality=93)
        paths=[str(fp),str(cp)]; items.append({'id':aid,'source':'full_validation','sequence':'not_used','human_class':None,'yolo_class':rec['yolo_class_name'],'confidence':rec['yolo_confidence'],'short_side_at_640':rec['metadata']['short_side_at_640'],'member_ids':[aid],'paths':paths,'hashes':[sha(x) for x in paths]})
        key=(row['image'],row['candidate']); old=prior.get(key)
        if old:
            record=json.loads(old['response'].read_text(encoding='utf-8')); record['id']=aid; record['cache_provenance']={'origin':old['origin'],'review_id':old['old_id']}; (OUT/'responses_qwen'/(aid+'.json')).write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8'); reused+=1
            combined.append({'id':aid,'image':row['image'],'candidate':row['candidate'],'audit_origin':old['origin'],'old_review_id':old['old_id'],**old['review']})
        else:
            remaining.append({'review_id':aid}); combined.append({'id':aid,'image':row['image'],'candidate':row['candidate'],'audit_origin':'remaining92','old_review_id':'','localization_valid':'','single_target':'','visually_sufficient':'','human_class':'','physical_object_group':'','review_status':'','notes':''})
    fields=['review_id','localization_valid','single_target','visually_sufficient','human_class','physical_object_group','review_status','notes']
    with (OUT/'review_remaining.csv').open('w',newline='',encoding='utf-8-sig') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();[w.writerow(x) for x in remaining]
    with (OUT/'combined_audit_state.json').open('w',encoding='utf-8') as f:json.dump(combined,f,ensure_ascii=False,indent=2)
    for start in range(0,len(remaining),4):
        sheet=Image.new('RGB',(1500,1760),'white');d=ImageDraw.Draw(sheet)
        for ri,item in enumerate(remaining[start:start+4]):
            y=ri*440;d.text((10,y+5),item['review_id'],fill='black')
            for col,suf in enumerate(('full','crop')):
                with Image.open(OUT/'pairs'/f"{item['review_id']}_{suf}.jpg") as im:pic=im.copy();pic.thumbnail((720,390));sheet.paste(pic,(20+col*740+(720-pic.width)//2,y+35+(390-pic.height)//2))
        sheet.save(OUT/'remaining_sheets'/f'sheet_{start//4+1:02d}.jpg',quality=91)
    (OUT/'manifest.json').write_text(json.dumps({'status':'full population frozen','protocol':'all actionable medium-confidence candidate observations; no deduplication or sequence filtering','system':prompt['system'],'user':prompt['user'],'items':items},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'population':len(pool),'prior_labels':reused,'cached_qwen':reused,'remaining_labels_and_qwen':len(remaining)},ensure_ascii=False))

if __name__=='__main__':main()
