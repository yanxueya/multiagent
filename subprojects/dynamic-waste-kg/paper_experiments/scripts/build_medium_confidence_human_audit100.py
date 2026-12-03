"""Build a blinded 100-candidate audit for medium-confidence threshold calibration."""
from __future__ import annotations

import csv, hashlib, json, math, sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime

DATA=ROOT/'datasets/waste11_public_actionable_seqsplit_20260914_v1'
WEIGHTS=ROOT/'artifacts/replay_bc60_evaluation_20260908/c/frozen/last.pt'
OUT=ROOT/'artifacts/medium_confidence_human_audit100_20260915'
SEED='medium-confidence-human-audit100-20260915-v1'

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def rank(row): return hashlib.sha256(f"{SEED}|{row['image']}|{row['candidate']}".encode()).hexdigest()

def main():
    if OUT.exists(): raise FileExistsError(OUT)
    OUT.mkdir(); (OUT/'pairs').mkdir(); (OUT/'sheets').mkdir()
    prepare_ultralytics_runtime(ROOT)
    from ultralytics import YOLO
    from wastekg.yolo.image_pipeline import partition_actionable_records, records_from_yolo_result
    images=sorted((DATA/'images/val').glob('*')); model=YOLO(str(WEIGHTS)); pool=[]; ignored=0; all_count=0
    for image_index,image_path in enumerate(images,1):
        result=model.predict(str(image_path),imgsz=640,rect=False,batch=1,conf=.05,iou=.7,max_det=100,device=0,verbose=False)[0]
        with Image.open(image_path) as im: width,height=im.size
        all_records=records_from_yolo_result(result); actionable,small=partition_actionable_records(all_records,image_shape=(height,width),min_short_side_at_640=64)
        all_count+=len(all_records); ignored+=len(small)
        for candidate,record in enumerate(actionable,1):
            if .30<=record['yolo_confidence']<.85:
                pool.append({'image':image_path.name,'path':str(image_path),'candidate':candidate,'record':record})
        if image_index%100==0: print(f'processed {image_index}/{len(images)}',flush=True)
    selected=sorted(pool,key=rank)[:100]
    if len(selected)<100: raise RuntimeError(f'Only {len(selected)} eligible candidates')
    public=[]; answer=[]
    for index,row in enumerate(selected,1):
        review_id=f'M{index:03d}'; record=row['record']
        with Image.open(row['path']) as im: rgb=im.convert('RGB')
        points=[tuple(p) for p in record['mask_polygon']]; full=rgb.copy(); draw=ImageDraw.Draw(full)
        if len(points)>=3: draw.line(points+[points[0]],fill=(255,0,255),width=max(2,round(max(rgb.size)/350)))
        else: draw.rectangle(record['bbox_xyxy'],outline=(255,0,255),width=max(2,round(max(rgb.size)/350)))
        x1,y1,x2,y2=record['bbox_xyxy']; bw=x2-x1; bh=y2-y1
        box=(max(0,math.floor(x1-.3*bw)),max(0,math.floor(y1-.3*bh)),min(rgb.width,math.ceil(x2+.3*bw)),min(rgb.height,math.ceil(y2+.3*bh)))
        crop=rgb.crop(box); full.thumbnail((900,700)); crop.thumbnail((900,700))
        full_path=OUT/'pairs'/(review_id+'_full.jpg'); crop_path=OUT/'pairs'/(review_id+'_crop.jpg'); full.save(full_path,quality=93); crop.save(crop_path,quality=93)
        public.append({'review_id':review_id,'full_image':str(full_path.relative_to(OUT)),'crop_image':str(crop_path.relative_to(OUT))})
        answer.append({'review_id':review_id,'image':row['image'],'source_path':row['path'],'source_sha256':sha(row['path']),'candidate':row['candidate'],'yolo_class':record['yolo_class_name'],'confidence':record['yolo_confidence'],'short_side_at_640':record['metadata']['short_side_at_640'],'bbox_xyxy':record['bbox_xyxy'],'mask_polygon':record['mask_polygon']})
    for start in range(0,100,4):
        subset=public[start:start+4]; sheet=Image.new('RGB',(1500,1760),'white'); draw=ImageDraw.Draw(sheet)
        for row_index,item in enumerate(subset):
            y=row_index*440; draw.text((10,y+5),item['review_id'],fill='black')
            for col,key in enumerate(('full_image','crop_image')):
                with Image.open(OUT/item[key]) as im:
                    picture=im.copy(); picture.thumbnail((720,390)); x=20+col*740+(720-picture.width)//2
                    sheet.paste(picture,(x,y+35+(390-picture.height)//2))
        sheet.save(OUT/'sheets'/f'sheet_{start//4+1:02d}.jpg',quality=91)
    fields=['review_id','localization_valid','single_target','visually_sufficient','human_class','review_status','notes']
    with (OUT/'review_form.csv').open('w',newline='',encoding='utf-8-sig') as handle:
        writer=csv.DictWriter(handle,fieldnames=fields); writer.writeheader()
        for item in public: writer.writerow({'review_id':item['review_id']})
    (OUT/'answer_key.json').write_text(json.dumps(answer,ensure_ascii=False,indent=2),encoding='utf-8')
    manifest={'status':'blinded validation-development audit; not final test','seed':SEED,'dataset':str(DATA),'weights':str(WEIGHTS),'weights_sha256':sha(WEIGHTS),'population':{'val_images':len(images),'all_candidates_conf_ge_005':all_count,'small_ignored':ignored,'actionable_medium_confidence':len(pool)},'eligibility':'short-side@640 >= 64 and 0.30 <= YOLO confidence < 0.85','selection':'first 100 by deterministic SHA-256 rank over image and candidate; no class, correctness, dataset label, margin, or VLM used','blinding':'sheets and review form hide YOLO class/confidence and dataset labels; answer_key must remain closed until review completes','inputs':'magenta target in full scene plus unmarked 30%-expanded crop','allowed_human_class':['concrete','brick','tile','wood','gypsum_board','foam','metal','soft_plastic','hard_plastic','paperboard','glass','unknown']}
    (OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps(manifest,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
