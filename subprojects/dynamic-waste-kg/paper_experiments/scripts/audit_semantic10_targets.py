"""Audit target GT masks and obtain same-image YOLO box baseline."""
import json
from pathlib import Path
import sys
import time
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from PIL import Image,ImageDraw
import numpy as np
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
from wastekg.yolo.image_pipeline import records_from_yolo_result
from wastekg.paper.attribute_pilot import match_boxes
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES

def main():
    source=ROOT/'artifacts/clear_semantic_probe10_v2_20260911/selection_manifest.json'
    manifest=json.loads(source.read_text(encoding='utf-8'))
    out=ROOT/'artifacts/semantic10_target_audit'; out.mkdir(exist_ok=True)
    prepare_ultralytics_runtime(ROOT)
    from ultralytics import YOLO
    model=YOLO(manifest['weights']); rows=[]
    for item in manifest['items']:
        start=time.perf_counter()
        image_path=Path(item['image_path'])
        original_order=sorted(p for p in image_path.parent.iterdir() if p.suffix.lower() in {'.jpg','.jpeg','.png'})
        position=original_order.index(image_path); batch_start=(position//8)*8
        batch=original_order[batch_start:batch_start+8]
        result=model.predict([str(p) for p in batch],imgsz=640,conf=.05,iou=.7,max_det=100,device=0,verbose=False)[position-batch_start]
        seconds=time.perf_counter()-start
        records=records_from_yolo_result(result)
        with Image.open(item['image_path']) as im: rgb=im.convert('RGB')
        w,h=rgb.size; labels=[]
        for line in Path(item['label_path']).read_text().splitlines():
            v=list(map(float,line.split()))
            pts=list(zip([x*w for x in v[1::2]],[y*h for y in v[2::2]]))
            labels.append({'class':KNOWN_VISUAL_CLASSES[int(v[0])],'points':pts,'bbox':[min(x for x,y in pts),min(y for x,y in pts),max(x for x,y in pts),max(y for x,y in pts)]})
        pairs=match_boxes([x['bbox'] for x in labels],[r['bbox_xyxy'] for r in records])
        # Recover the exact candidate index and check class/score before using it.
        pred=records[item['candidate_index']]
        if pred['yolo_class_name']!=item['yolo_class'] or abs(pred['yolo_confidence']-item['confidence'])>1e-4: raise ValueError('Candidate drift')
        def mask(pts):
            canvas=Image.new('1',(w,h)); ImageDraw.Draw(canvas).polygon(pts,fill=1)
            return np.asarray(canvas,dtype=bool)
        pm=mask([tuple(p) for p in pred['mask_polygon']]); overlaps=[]
        for n,g in enumerate(labels):
            gm=mask(g['points']); u=np.logical_or(pm,gm).sum()
            overlaps.append(float(np.logical_and(pm,gm).sum()/u) if u else 0)
        assigned=item['gt']['line']-1; best=max(range(len(labels)),key=lambda i:overlaps[i])
        assigned_gt_mask=mask(labels[assigned]['points']); best_gt_mask=mask(labels[best]['points'])
        gt_union=np.logical_or(assigned_gt_mask,best_gt_mask).sum()
        gt_pair_iou=float(np.logical_and(assigned_gt_mask,best_gt_mask).sum()/gt_union) if gt_union else 0
        gtview=rgb.copy(); d=ImageDraw.Draw(gtview); pts=labels[assigned]['points']; d.line(pts+[pts[0]],fill='lime',width=4)
        gtview.save(out/(item['id']+'_assigned_gt.png'))
        row={'id':item['id'],'gt_count':len(labels),'prediction_count':len(records),'box_matches_iou50':len(pairs),'box_matches_correct_class':sum(labels[g]['class']==records[p]['yolo_class_name'] for g,p in pairs.items()),'batch_wall_seconds':seconds,'ultralytics_speed_ms':result.speed,'assigned_class':labels[assigned]['class'],'assigned_mask_iou':overlaps[assigned],'best_mask_gt_line':best+1,'best_mask_class':labels[best]['class'],'best_mask_iou':overlaps[best]}
        rows.append(row)
        row['assigned_vs_best_gt_mask_iou']=gt_pair_iou
    (out/'summary.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
    print(json.dumps(rows,indent=2))
if __name__=='__main__': main()
