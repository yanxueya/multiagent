"""Explain nested review intervals and inventory illustrative errors in the fixed 60 images."""
from pathlib import Path
import json,csv
from PIL import Image,ImageDraw,ImageFont
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'artifacts/threshold_mechanism_examples_20261020';OUT.mkdir(exist_ok=True)
load=lambda p:json.loads(p.read_text(encoding='utf8'))
cal=load(ROOT/'artifacts/single_val_manuscript_20261019/analysis.json')
data=load(ROOT/'artifacts/ta80_revision_20261019/result.json')
vis=load(ROOT/'artifacts/whole_target_v3_same_images_20261016/visualization_data.json')
key=load(ROOT/'artifacts/whole_target_v3_same_images_20261016/evaluation_key.json')
byimage={x['id']:x for x in key['images']}
band=[]
for lo,hi in [(.3,.4),(.4,.5),(.5,.6),(.6,.7),(.7,.8)]:
    pool=[r for r in cal['rows'] if lo<=r['confidence']<hi and r['localized']]
    acc=[r for r in pool if r['accepted']]
    band.append(dict(lower=lo,upper=hi,localized=len(pool),accepted=len(acc),correct=sum(r['correct'] for r in acc),wrong=sum(not r['correct'] for r in acc)))
candidates=data['candidates'];rank=[];targets=[]
for image in vis:
    iid=image['id'];rs=[r for r in candidates if r['image_id']==iid];gt=byimage[iid]['gt']
    rejected=[r for r in rs if r['localized'] and not r['correct'] and r['vlm_required'] and not r['accepted'] and r['response_state']=='completed']
    proven=[r for r in rejected if r['vlm_top1']==gt[r['gt_index']]['class_name']]
    correct_kept=[r for r in rs if r['correct'] and r['accepted']]
    rank.append(dict(id=iid,source=image['source'],gt=len(gt),pred025=sum(r['confidence']>=.25 for r in rs),
        wrong_class_intercepted=len(rejected),vlm_matches_GT=len(proven),correct_kept=len(correct_kept),
        correct_rejected=sum(r['correct'] and not r['accepted'] and r['confidence']>=.25 for r in rs),
        medium_calls=sum(r['vlm_required'] for r in rs)))
    for r in rejected:
        pred=next(x for x in byimage[iid]['predictions'] if x['id']==r['id'])
        targets.append({**r,'gt_class':gt[r['gt_index']]['class_name'],'bbox':pred['bbox'],'image':image['image'],
                        'mask_iou':byimage[iid]['mask_iou'][r['gt_index']][int(r['id'].split('_p')[1])-1]})
rank.sort(key=lambda r:(-r['vlm_matches_GT'],-r['wrong_class_intercepted'],-r['gt']))
(OUT/'inventory.json').write_text(json.dumps({'bands':band,'images':rank,'targets':targets},ensure_ascii=False,indent=2),encoding='utf8')
print('BANDS',band)
print('TOP IMAGES',json.dumps(rank[:20],ensure_ascii=False))
print('LAB',json.dumps([r for r in rank if r['source']=='lab'],ensure_ascii=False))
f=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',18)
for n in range(0,len(targets),12):
    sheet=Image.new('RGB',(1500,1200),'white');draw=ImageDraw.Draw(sheet)
    for j,r in enumerate(targets[n:n+12]):
        with Image.open(r['image']) as raw:
            W,H=raw.size;b=r['bbox'];x1,y1,x2,y2=[b[0]*W,b[1]*H,b[2]*W,b[3]*H]
            dx,dy=(x2-x1)*.18,(y2-y1)*.18
            crop=raw.crop((max(0,x1-dx),max(0,y1-dy),min(W,x2+dx),min(H,y2+dy))).convert('RGB');crop.thumbnail((480,210))
        x=j%3*500;y=j//3*300;sheet.paste(crop,(x,y+65))
        draw.text((x+5,y+3),f"{r['id']}  C={r['confidence']:.3f} IoU={r['mask_iou']:.2f}",font=f,fill='black')
        draw.text((x+5,y+24),f"Y: {r['yolo_class']} / V: {r['vlm_top1']}",font=f,fill='black')
        draw.text((x+5,y+45),f"GT: {r['gt_class']}",font=f,fill='black')
    sheet.save(OUT/f'target_sheet_{n//12+1}.jpg')
