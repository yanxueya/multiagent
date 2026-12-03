"""Build a blinded, stratified audit for selecting the YOLO direct-accept threshold Ta."""
from __future__ import annotations
import csv, hashlib, json, math, sys
from pathlib import Path
from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[2]; sys.path.insert(0,str(ROOT))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
DATA=ROOT/'datasets/waste11_public_actionable_seqsplit_20260914_v1'
WEIGHTS=ROOT/'artifacts/replay_bc60_evaluation_20260908/c/frozen/last.pt'
OUT=ROOT/'artifacts/high_confidence_ta_audit100_20260915'
SEED='high-confidence-ta-audit100-v1'
BANDS=[('080_085',.80,.85),('085_090',.85,.90),('090_095',.90,.95),('095_100',.95,1.000001)]

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def rank(image,candidate,band):return hashlib.sha256(f'{SEED}|{band}|{image}|{candidate}'.encode()).hexdigest()

def main():
    if OUT.exists():raise FileExistsError(OUT)
    OUT.mkdir();(OUT/'pairs').mkdir();(OUT/'sheets').mkdir()
    prepare_ultralytics_runtime(ROOT)
    from ultralytics import YOLO
    from wastekg.yolo.image_pipeline import partition_actionable_records,records_from_yolo_result
    model=YOLO(str(WEIGHTS)); pools={b:[] for b,_,_ in BANDS}; images=sorted((DATA/'images/val').glob('*'))
    for ix,p in enumerate(images,1):
        result=model.predict(str(p),imgsz=640,rect=False,batch=1,conf=.80,iou=.7,max_det=100,device=0,verbose=False)[0]
        with Image.open(p) as im:w,h=im.size
        actionable,_=partition_actionable_records(records_from_yolo_result(result),image_shape=(h,w),min_short_side_at_640=64)
        for candidate,rec in enumerate(actionable,1):
            for band,lo,hi in BANDS:
                if lo<=rec['yolo_confidence']<hi:pools[band].append({'image':p.name,'path':str(p),'candidate':candidate,'record':rec,'band':band});break
        if ix%100==0:print(f'processed {ix}/{len(images)}',flush=True)
    selected=[]; used_images=set()
    for band,_,_ in BANDS:
        for row in sorted(pools[band],key=lambda r:rank(r['image'],r['candidate'],band)):
            if row['image'] in used_images:continue
            selected.append(row);used_images.add(row['image'])
            if sum(x['band']==band for x in selected)==25:break
        if sum(x['band']==band for x in selected)<25:raise RuntimeError(f'Insufficient unique images in {band}')
    answer=[]
    for ix,row in enumerate(selected,1):
        rid=f'T{ix:03d}';rec=row['record']
        with Image.open(row['path']) as im:rgb=im.convert('RGB')
        pts=[tuple(x) for x in rec['mask_polygon']];full=rgb.copy();d=ImageDraw.Draw(full)
        if len(pts)>=3:d.line(pts+[pts[0]],fill=(255,0,255),width=max(2,round(max(rgb.size)/350)))
        else:d.rectangle(rec['bbox_xyxy'],outline=(255,0,255),width=max(2,round(max(rgb.size)/350)))
        x1,y1,x2,y2=rec['bbox_xyxy'];bw=x2-x1;bh=y2-y1;box=(max(0,math.floor(x1-.3*bw)),max(0,math.floor(y1-.3*bh)),min(rgb.width,math.ceil(x2+.3*bw)),min(rgb.height,math.ceil(y2+.3*bh)))
        crop=rgb.crop(box);full.thumbnail((900,700));crop.thumbnail((900,700));fp=OUT/'pairs'/f'{rid}_full.jpg';cp=OUT/'pairs'/f'{rid}_crop.jpg';full.save(fp,quality=93);crop.save(cp,quality=93)
        answer.append({'review_id':rid,'band':row['band'],'image':row['image'],'candidate':row['candidate'],'yolo_class':rec['yolo_class_name'],'confidence':rec['yolo_confidence'],'short_side_at_640':rec['metadata']['short_side_at_640'],'paths':[str(fp),str(cp)],'hashes':[sha(fp),sha(cp)]})
    for start in range(0,100,4):
        sheet=Image.new('RGB',(1500,1760),'white');d=ImageDraw.Draw(sheet)
        for ri,row in enumerate(answer[start:start+4]):
            y=ri*440;d.text((10,y+5),row['review_id'],fill='black')
            for col,p in enumerate(row['paths']):
                with Image.open(p) as im:pic=im.copy();pic.thumbnail((720,390));sheet.paste(pic,(20+col*740+(720-pic.width)//2,y+35+(390-pic.height)//2))
        sheet.save(OUT/'sheets'/f'sheet_{start//4+1:02d}.jpg',quality=91)
    fields=['review_id','localization_valid','single_target','visually_sufficient','human_class','review_status','notes']
    with (OUT/'review_form.csv').open('w',newline='',encoding='utf-8-sig') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();[w.writerow({'review_id':x['review_id']}) for x in answer]
    (OUT/'answer_key.json').write_text(json.dumps(answer,ensure_ascii=False,indent=2),encoding='utf-8')
    manifest={'status':'blinded Ta threshold audit','purpose':'estimate direct-accept error by confidence band and compare optional Qwen review','weights':str(WEIGHTS),'weights_sha256':sha(WEIGHTS),'eligibility':'actionable short-side@640>=64; one sampled candidate per image','sampling':'25 deterministic candidates per confidence band; 100 unique images; labels/classes hidden during review','bands':{b:{'range':[lo,hi if hi<=1 else 1.0],'population':len(pools[b]),'sample':25} for b,lo,hi in BANDS}}
    (OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(manifest,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
