"""Freeze a non-overlapping, blinded final audit and its Qwen inputs."""
from __future__ import annotations

import csv, hashlib, json, math, sys
from pathlib import Path
from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime

DATA=ROOT/'datasets/waste11_public_actionable_seqsplit_20260914_v1'
WEIGHTS=ROOT/'artifacts/replay_bc60_evaluation_20260908/c/frozen/last.pt'
DEV=ROOT/'artifacts/medium_confidence_human_audit100_20260915'
OUT=ROOT/'artifacts/medium_confidence_final_blind76_20260915'
PROMPT=ROOT/'artifacts/actionable_val_medium_vlm_pilot_20260915/tightened_prompt_v2_manifest.json'
SEED='medium-confidence-final-blind100-20260915-v1'

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def rank(row): return hashlib.sha256(f"{SEED}|{row['image']}|{row['candidate']}".encode()).hexdigest()

def main():
    if OUT.exists(): raise FileExistsError(OUT)
    OUT.mkdir(); (OUT/'pairs').mkdir(); (OUT/'sheets').mkdir()
    used_images={r['image'] for r in json.loads((DEV/'answer_key.json').read_text(encoding='utf-8'))}
    prompt=json.loads(PROMPT.read_text(encoding='utf-8'))
    prepare_ultralytics_runtime(ROOT)
    from ultralytics import YOLO
    from wastekg.yolo.image_pipeline import partition_actionable_records, records_from_yolo_result
    model=YOLO(str(WEIGHTS)); pool=[]
    for image_index,image_path in enumerate(sorted((DATA/'images/val').glob('*')),1):
        if image_path.name in used_images: continue
        result=model.predict(str(image_path),imgsz=640,rect=False,batch=1,conf=.05,iou=.7,max_det=100,device=0,verbose=False)[0]
        with Image.open(image_path) as im: width,height=im.size
        actionable,_=partition_actionable_records(records_from_yolo_result(result),image_shape=(height,width),min_short_side_at_640=64)
        medium=[(candidate,record) for candidate,record in enumerate(actionable,1) if .30<=record['yolo_confidence']<.85]
        if medium:
            # One target per image reduces within-frame dependence; deterministic choice.
            candidate,record=min(medium,key=lambda x:hashlib.sha256(f"{SEED}|{image_path.name}|{x[0]}".encode()).hexdigest())
            pool.append({'image':image_path.name,'path':str(image_path),'candidate':candidate,'record':record})
        if image_index%100==0: print(f'processed {image_index}',flush=True)
    if len(pool)<50: raise RuntimeError(f'Only {len(pool)} non-overlapping images with eligible candidates')
    selected=sorted(pool,key=rank)[:100]
    public=[]; answer=[]; items=[]
    for index,row in enumerate(selected,1):
        rid=f'F{index:03d}'; rec=row['record']
        with Image.open(row['path']) as im: rgb=im.convert('RGB')
        pts=[tuple(p) for p in rec['mask_polygon']]; full=rgb.copy(); draw=ImageDraw.Draw(full)
        if len(pts)>=3: draw.line(pts+[pts[0]],fill=(255,0,255),width=max(2,round(max(rgb.size)/350)))
        else: draw.rectangle(rec['bbox_xyxy'],outline=(255,0,255),width=max(2,round(max(rgb.size)/350)))
        x1,y1,x2,y2=rec['bbox_xyxy']; bw=x2-x1; bh=y2-y1
        box=(max(0,math.floor(x1-.3*bw)),max(0,math.floor(y1-.3*bh)),min(rgb.width,math.ceil(x2+.3*bw)),min(rgb.height,math.ceil(y2+.3*bh)))
        crop=rgb.crop(box); full.thumbnail((900,700)); crop.thumbnail((900,700))
        fp=OUT/'pairs'/f'{rid}_full.jpg'; cp=OUT/'pairs'/f'{rid}_crop.jpg'; full.save(fp,quality=93); crop.save(cp,quality=93)
        paths=[str(fp),str(cp)]
        public.append({'review_id':rid,'full_image':str(fp.relative_to(OUT)),'crop_image':str(cp.relative_to(OUT))})
        answer.append({'review_id':rid,'image':row['image'],'source_path':row['path'],'source_sha256':sha(row['path']),'candidate':row['candidate'],'yolo_class':rec['yolo_class_name'],'confidence':rec['yolo_confidence'],'short_side_at_640':rec['metadata']['short_side_at_640'],'bbox_xyxy':rec['bbox_xyxy'],'mask_polygon':rec['mask_polygon']})
        items.append({'id':rid,'source':'hidden_until_unblinding','sequence':'hidden_until_unblinding','human_class':None,'yolo_class':rec['yolo_class_name'],'confidence':rec['yolo_confidence'],'short_side_at_640':rec['metadata']['short_side_at_640'],'member_ids':[rid],'paths':paths,'hashes':[sha(p) for p in paths]})
    for start in range(0,len(selected),4):
        sheet=Image.new('RGB',(1500,1760),'white'); draw=ImageDraw.Draw(sheet)
        for ri,item in enumerate(public[start:start+4]):
            y=ri*440; draw.text((10,y+5),item['review_id'],fill='black')
            for col,key in enumerate(('full_image','crop_image')):
                with Image.open(OUT/item[key]) as im:
                    pic=im.copy(); pic.thumbnail((720,390)); sheet.paste(pic,(20+col*740+(720-pic.width)//2,y+35+(390-pic.height)//2))
        sheet.save(OUT/'sheets'/f'sheet_{start//4+1:02d}.jpg',quality=91)
    fields=['review_id','localization_valid','single_target','visually_sufficient','human_class','physical_object_group','review_status','notes']
    with (OUT/'review_form.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); [w.writerow({'review_id':x['review_id']}) for x in public]
    (OUT/'answer_key.json').write_text(json.dumps(answer,ensure_ascii=False,indent=2),encoding='utf-8')
    manifest={'status':'frozen final blind audit awaiting human labels','seed':SEED,'development_images_excluded':len(used_images),'selection':'new image only; one actionable medium-confidence candidate per image; deterministic SHA-256 sample of 100; no dataset label, VLM result or correctness used','eligibility':'short-side@640 >=64 and 0.30<=confidence<0.85','weights':str(WEIGHTS),'weights_sha256':sha(WEIGHTS),'prompt_sha256':sha(PROMPT),'system':prompt['system'],'user':prompt['user'],'items':items}
    (OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'eligible_images':len(pool),'selected':len(selected),'development_images_excluded':len(used_images)},ensure_ascii=False))

if __name__=='__main__': main()
