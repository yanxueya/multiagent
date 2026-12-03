"""Build a blinded, image-level-stratified human audit pack from public-val errors."""
import csv, hashlib, json, math
from collections import Counter
from pathlib import Path
from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'artifacts/review_opportunities_fullval_20260914/wrong_candidates.json'
OUT=ROOT/'artifacts/public_error_review_pack_20260914'
SEED='public-error-human-audit-v1-20260914'

def band(c): return 'low' if c<.30 else 'middle' if c<.85 else 'high'
def size(w): return 'small' if w<32 else 'medium' if w<64 else 'large'
def rank(c):
    key=f"{SEED}|{c['sha256']}|{c['candidate']}|{c['yolo']}|{c['gt']}"
    return hashlib.sha256(key.encode()).hexdigest()

def select(rows):
    pool=sorted(rows,key=rank); chosen=[]; used_images=set(); pair_counts=Counter(); size_counts=Counter()
    # Equal confidence strata. Within each, prefer unused confusion pairs and underrepresented sizes.
    for b in ('low','middle','high'):
        candidates=[r for r in pool if band(r['confidence'])==b]
        while sum(band(r['confidence'])==b for r in chosen)<20:
            valid=[r for r in candidates if r['path'] not in used_images and r not in chosen]
            if not valid: raise RuntimeError(f'insufficient unique images in {b}')
            r=min(valid,key=lambda x:(pair_counts[(x['yolo'],x['gt'])],size_counts[size(x['short_px'])],rank(x)))
            chosen.append(r); used_images.add(r['path']); pair_counts[(r['yolo'],r['gt'])]+=1; size_counts[size(r['short_px'])]+=1
    return sorted(chosen,key=lambda r:(band(r['confidence']),rank(r)))

def marked_pair(row):
    with Image.open(row['path']) as src: image=src.convert('RGB')
    w,h=image.size; pts=[tuple(p) for p in row['mask_polygon']]
    width=max(2,round(max(w,h)/350)); full=image.copy(); d=ImageDraw.Draw(full)
    d.line(pts+[pts[0]],fill=(255,0,255),width=width)
    x1,y1,x2,y2=row['bbox']; bw=x2-x1; bh=y2-y1
    box=(max(0,math.floor(x1-.3*bw)),max(0,math.floor(y1-.3*bh)),min(w,math.ceil(x2+.3*bw)),min(h,math.ceil(y2+.3*bh)))
    crop=image.crop(box); cp=[(x-box[0],y-box[1]) for x,y in pts]; dc=ImageDraw.Draw(crop)
    dc.line(cp+[cp[0]],fill=(255,0,255),width=max(1,width))
    return full,crop

def main():
    if OUT.exists(): raise FileExistsError(OUT)
    OUT.mkdir(); (OUT/'pairs').mkdir(); (OUT/'sheets').mkdir()
    rows=json.loads(SOURCE.read_text(encoding='utf8'))
    eligible=[r for r in rows if r['domain']=='public' and r['mask_iou']>=.75 and not r['known_prior_pilot']]
    chosen=select(eligible); public=[]
    for n,row in enumerate(chosen,1):
        rid=f'R{n:03d}'; full,crop=marked_pair(row)
        full.thumbnail((800,800)); crop.thumbnail((800,800))
        full.save(OUT/'pairs'/(rid+'_full.jpg'),quality=92); crop.save(OUT/'pairs'/(rid+'_crop.jpg'),quality=92)
        public.append({'review_id':rid,'confidence_band':band(row['confidence']),'size_band':size(row['short_px']),
            'full_image':f'pairs/{rid}_full.jpg','crop_image':f'pairs/{rid}_crop.jpg'})
    for start in range(0,len(public),4):
        subset=public[start:start+4]; sheet=Image.new('RGB',(1400,len(subset)*430),'white'); draw=ImageDraw.Draw(sheet)
        for k,item in enumerate(subset):
            y=k*430; draw.text((10,y+5),item['review_id'],fill='black')
            for col,suffix in enumerate(('full','crop')):
                with Image.open(OUT/'pairs'/(item['review_id']+'_'+suffix+'.jpg')) as pic:
                    p=pic.copy(); p.thumbnail((675,390)); sheet.paste(p,(10+col*690+(675-p.width)//2,y+30+(390-p.height)//2))
        sheet.save(OUT/'sheets'/(f'sheet_{start//4+1:02d}.jpg'),quality=90)
    fields=['review_id','localization_valid','annotation_valid','single_target','visually_sufficient','ambiguity_reason','notes']
    with (OUT/'review_form.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,fieldnames=fields); writer.writeheader()
        for r in public: writer.writerow({'review_id':r['review_id']})
    key=[]
    for rid,row in zip((r['review_id'] for r in public),chosen):
        key.append({'review_id':rid,'source_path':row['path'],'source_sha256':row['sha256'],'candidate':row['candidate'],
            'yolo_class':row['yolo'],'dataset_label':row['gt'],'confidence':row['confidence'],'mask_iou':row['mask_iou'],
            'short_px':row['short_px'],'long_px':row['long_px'],'confidence_band':band(row['confidence']),'size_band':size(row['short_px'])})
    (OUT/'answer_key.json').write_text(json.dumps(key,ensure_ascii=False,indent=2),encoding='utf8')
    manifest={'status':'blinded development human audit; not final test','seed':SEED,'source':str(SOURCE),
        'eligible':len(eligible),'selected':len(chosen),'unique_source_images':len(set(r['path'] for r in chosen)),
        'selection':'20 each low/middle/high confidence; one candidate per image; greedy diversity over confusion pair and size band; deterministic hash tie-break',
        'eligibility':'public val, mask IoU>=0.75, filename absent from scanned prior pilot manifests',
        'confidence_bands':{'low':'[0.05,0.30)','middle':'[0.30,0.85)','high':'[0.85,1]'},
        'size_bands':'oriented mask short side in original pixels: small<32, medium[32,64), large>=64',
        'blinding':'review form and images omit YOLO and dataset classes; answer_key.json must remain closed until review completion',
        'selected_public_fields':public}
    (OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({k:v for k,v in manifest.items() if k!='selected_public_fields'},ensure_ascii=False,indent=2))

if __name__=='__main__': main()
