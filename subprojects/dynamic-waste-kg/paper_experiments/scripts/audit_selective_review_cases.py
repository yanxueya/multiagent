"""Offline audit of accepted unmatched and additionally deferred correct candidates."""
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import numpy as np
from PIL import Image,ImageDraw
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES
BASE=ROOT/'artifacts/selective_review_natural6_20260914'
OUT=BASE/'case_audit'
def read(p): return json.loads(p.read_text(encoding='utf-8'))
def main():
    m=read(BASE/'manifest.json'); s=read(BASE/'summary.json'); OUT.mkdir(exist_ok=True)
    selected=[r for r in s['items'] if (r['correct'] is False and (r['confidence']>=.85 or (r['confidence']>=.3 and r['agreement']))) or (r['correct'] is True and .3<=r['confidence']<.85 and not r['agreement'])]
    rows=[]
    for r in selected:
        im=next(i for i in m['images'] if i['id']==r['image_id'])
        with Image.open(im['path']) as pic: w,h=pic.size
        def mask(poly):
            canvas=Image.new('1',(640,640)); ImageDraw.Draw(canvas).polygon([(x*640,y*640) for x,y in poly],fill=1)
            return np.asarray(canvas,dtype=bool)
        def iou(a,b):
            u=np.logical_or(a,b).sum(); return float(np.logical_and(a,b).sum()/u) if u else 0
        preds=read(BASE/(r['image_id']+'_candidates.json'))
        pred=preds[int(r['id'].split('_d')[1])-1]; pm=mask([(x/w,y/h) for x,y in pred['mask_polygon']])
        labels=[]
        for n,line in enumerate(Path(im['label_path']).read_text().splitlines(),1):
            v=list(map(float,line.split())); poly=list(zip(v[1::2],v[2::2]))
            labels.append({'line':n,'class':KNOWN_VISUAL_CLASSES[int(v[0])],'iou':iou(pm,mask(poly))})
        best=sorted(labels,key=lambda x:-x['iou'])[:3]
        duplicates=[]
        for other in s['items']:
            if other['image_id']==r['image_id'] and other['gt_line']==best[0]['line']: duplicates.append(other['id'])
        response=read(BASE/'responses'/(r['id']+'.json'))
        row={**r,'audit_group':'accepted_error' if r['correct'] is False else 'correct_deferred_by_vlm',
             'best_gt_masks':best,'other_candidate_assigned_to_best_gt':duplicates,
             'vlm_result':response.get('result'),'bbox_size':[pred['bbox_xyxy'][2]-pred['bbox_xyxy'][0],pred['bbox_xyxy'][3]-pred['bbox_xyxy'][1]]}
        rows.append(row)
    (OUT/'cases.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    for group in ('accepted_error','correct_deferred_by_vlm'):
        subset=[r for r in rows if r['audit_group']==group]
        sheet=Image.new('RGB',(900,((len(subset)+2)//3)*280),'white'); draw=ImageDraw.Draw(sheet)
        for n,r in enumerate(subset):
            x=(n%3)*300; y=(n//3)*280
            with Image.open(r['paths'][1]) as pic:
                thumb=pic.copy(); thumb.thumbnail((290,210)); sheet.paste(thumb,(x+(290-thumb.width)//2,y+(210-thumb.height)//2))
            draw.text((x+4,y+213),r['id']+' '+str(r['crop_size']),fill='black')
            draw.text((x+4,y+231),'Y '+r['yolo_class']+' '+str(round(r['confidence'],3)),fill='black')
            draw.text((x+4,y+249),'V '+str(r['vlm_class'])+' '+r['vlm_result']['decision'],fill='black')
        sheet.save(OUT/(group+'.jpg'))
    for r in rows: print(json.dumps({k:r[k] for k in ('id','audit_group','crop_size','bbox_size','best_gt_masks','other_candidate_assigned_to_best_gt','vlm_result')},ensure_ascii=False))
if __name__=='__main__': main()
