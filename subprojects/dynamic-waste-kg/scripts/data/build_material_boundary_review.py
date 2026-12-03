"""Create source-aware training galleries for plastic and gypsum-board audit."""
from __future__ import annotations

import csv, json, math, re
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[2]
DATA=ROOT/'datasets/waste11_public_actionable_seqsplit_20260914_v1'
OUT=ROOT/'artifacts/material_boundary_review_20260915'
CLASSES={4:'gypsum_board',7:'soft_plastic',8:'hard_plastic'}

def source(name): return name.split('_',1)[0]
def sequence(name):
    match=re.match(r'instseg_(mix\d+)_',name)
    return match.group(1) if match else source(name)

def image_for(stem):
    for ext in ('.jpg','.jpeg','.png'):
        path=DATA/'images/train'/(stem+ext)
        if path.exists(): return path
    raise FileNotFoundError(stem)

def collect():
    rows=[]
    for label in sorted((DATA/'labels/train').glob('*.txt')):
        image=image_for(label.stem)
        with Image.open(image) as im: width,height=im.size
        for line_no,line in enumerate(label.read_text().splitlines(),1):
            values=list(map(float,line.split())); class_id=int(values[0])
            if class_id not in CLASSES: continue
            points=np.asarray([(x*width,y*height) for x,y in zip(values[1::2],values[2::2])],np.float32)
            rect=cv2.minAreaRect(points); short,long=sorted(rect[1]); area=abs(cv2.contourArea(points))
            rows.append({'class_id':class_id,'class':CLASSES[class_id],'image':image.name,'path':str(image),'label':label.name,'line':line_no,'source':source(image.name),'sequence':sequence(image.name),'area':float(area),'short':float(short),'long':float(long),'points':points.tolist()})
    return rows

def choose(rows,class_name,count=12):
    candidates=sorted((r for r in rows if r['class']==class_name),key=lambda r:(-r['area'],-r['short'],r['image'],r['line']))
    selected=[]; used_images=set(); group_counts=Counter(); source_counts=Counter()
    for row in candidates:
        if row['image'] in used_images: continue
        if class_name=='hard_plastic' and source_counts[row['source']]>=6: continue
        if row['source']=='instseg' and group_counts[row['sequence']]>=2: continue
        selected.append(row); used_images.add(row['image']); group_counts[row['sequence']]+=1; source_counts[row['source']]+=1
        if len(selected)>=count: break
    return selected

def render(class_name,rows):
    sheet=Image.new('RGB',(1600,1260),'white'); draw=ImageDraw.Draw(sheet)
    public=[]
    for index,row in enumerate(rows):
        with Image.open(row['path']) as im: image=im.convert('RGB')
        points=[tuple(p) for p in row['points']]; xs=[p[0] for p in points]; ys=[p[1] for p in points]
        x1,y1,x2,y2=min(xs),min(ys),max(xs),max(ys); bw=x2-x1; bh=y2-y1
        box=(max(0,math.floor(x1-.3*bw)),max(0,math.floor(y1-.3*bh)),min(image.width,math.ceil(x2+.3*bw)),min(image.height,math.ceil(y2+.3*bh)))
        crop=image.crop(box); shifted=[(x-box[0],y-box[1]) for x,y in points]; dc=ImageDraw.Draw(crop)
        dc.line(shifted+[shifted[0]],fill=(255,0,255),width=max(2,round(max(crop.size)/180)))
        crop.thumbnail((380,330))
        col=index%4; row_index=index//4; x=col*400+(400-crop.width)//2; y=row_index*420+38+(330-crop.height)//2
        sheet.paste(crop,(x,y)); ident=f'{class_name}_{index+1:02d}'
        draw.text((col*400+8,row_index*420+8),f'{ident} | {row["source"]} | {row["sequence"]}',fill='black')
        draw.text((col*400+8,row_index*420+375),f'{row["image"][:46]} line {row["line"]}',fill='black')
        public.append({k:row[k] for k in ('class','image','label','line','source','sequence','area','short','long') } | {'review_id':ident})
    sheet.save(OUT/(class_name+'_train_gallery.jpg'),quality=94)
    return public

def main():
    if OUT.exists(): raise FileExistsError(OUT)
    OUT.mkdir(); all_rows=collect(); manifest={'dataset':str(DATA),'selection':'largest masks, one per image; instseg max two per sequence; hard_plastic targets six per source','classes':{}}
    flat=[]
    for name in ('soft_plastic','hard_plastic','gypsum_board'):
        chosen=choose(all_rows,name); public=render(name,chosen); manifest['classes'][name]={'available':sum(r['class']==name for r in all_rows),'selected':len(public),'sources':dict(Counter(r['source'] for r in public))}; flat+=public
    with (OUT/'review_items.csv').open('w',newline='',encoding='utf-8-sig') as handle:
        fields=['review_id','class','source','sequence','image','label','line','area','short','long','human_label_valid','human_material','notes']; writer=csv.DictWriter(handle,fieldnames=fields); writer.writeheader()
        for row in flat: writer.writerow(row)
    (OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps(manifest,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
