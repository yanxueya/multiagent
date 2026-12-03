"""Development-only margin and geometry audit. Six frozen images; no training/API."""
import json
import hashlib
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import cv2
import numpy as np
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES
BASE=ROOT/'artifacts/selective_review_natural6_20260914'
OUT=BASE/'visual_sufficiency_probe'
def read(p): return json.loads(p.read_text(encoding='utf-8'))

def main():
    prepare_ultralytics_runtime(ROOT)
    from ultralytics import YOLO
    from ultralytics.utils import nms
    m=read(BASE/'manifest.json'); s=read(BASE/'summary.json')
    assert hashlib.sha256(Path(m['weights']).read_bytes()).hexdigest()==m['weights_sha256'], 'Weight drift'
    for im in m['images']:
        for pathkey,hashkey in [('path','sha256'),('label_path','label_sha256')]:
            assert hashlib.sha256(Path(im[pathkey]).read_bytes()).hexdigest()==im[hashkey], 'Input drift'
    model=YOLO(m['weights']); original=nms.non_max_suppression; captured={}
    def intercept(prediction,*args,**kwargs):
        raw=prediction[0] if isinstance(prediction,(list,tuple)) else prediction
        scores=raw[:,4:15,:].detach().clone()
        requested=kwargs.get('return_idxs',False)
        kwargs['return_idxs']=True
        output,indices=original(prediction,*args,**kwargs)
        captured['scores']=scores[0,:,indices[0]].T.cpu().numpy()
        captured['detections']=output[0]  # boxes are subsequently scaled in-place by segment predictor
        return (output,indices) if requested else output
    nms.non_max_suppression=intercept
    rows=[]
    try:
        for im in m['images']:
            result=model.predict(im['path'],imgsz=640,rect=False,conf=.05,iou=.7,max_det=100,device=0,verbose=False)[0]
            cached=read(BASE/(im['id']+'_candidates.json'))
            assert len(result.boxes)==len(cached), 'Candidate count drift'
            det=captured['detections'][:,:6].cpu().numpy()
            used=set()
            for i,d in enumerate(cached):
                box=result.boxes.data[i].cpu().numpy()
                hits=np.flatnonzero(np.all(np.isclose(det,box,atol=1e-5),axis=1))
                assert len(hits)==1 and int(hits[0]) not in used, 'Ambiguous score association'
                used.add(int(hits[0])); scores=captured['scores'][hits[0]]
                assert np.allclose(result.boxes.xyxy[i].cpu().numpy(),d['bbox_xyxy'],atol=.05), 'Box drift'
                assert abs(float(max(scores))-d['yolo_confidence'])<1e-5,'Confidence drift'
                rid=im['id']+f'_d{i+1:03d}'
                row=next(r for r in s['items'] if r['id']==rid)
                order=np.argsort(scores)[::-1]
                assert KNOWN_VISUAL_CLASSES[order[0]]==row['yolo_class']
                poly=np.asarray(d['mask_polygon'],dtype=np.float32)
                sides=sorted(cv2.minAreaRect(poly)[1]) if len(poly)>=3 else [0,0]
                area=abs(cv2.contourArea(poly)) if len(poly)>=3 else 0
                x1,y1,x2,y2=d['bbox_xyxy']; w=x2-x1; h=y2-y1
                rec=read(BASE/'responses'/(rid+'.json')).get('result',{})
                rows.append({**row,'scores':scores.tolist(),'top2_class':KNOWN_VISUAL_CLASSES[order[1]],
                    'margin':float(scores[order[0]]-scores[order[1]]),'top2_score':float(scores[order[1]]),
                    'mask_area_px':area,'oriented_short_px':sides[0],'oriented_long_px':sides[1],
                    'elongation':sides[1]/max(sides[0],1e-6),'mask_box_fill':area/max(w*h,1e-6),
                    'vlm_decision':rec.get('decision','failed'),
                    'vlm_correct_on_matched':rec.get('top_1_class')==row['gt_class'] if row['gt_class'] else None})
            print(im['id'],'verified',len(cached),flush=True)
    finally: nms.non_max_suppression=original
    def count(rs):
        matched=[r for r in rs if r['gt_class'] is not None and not r['label_disputed']]
        return {'n':len(rs),'matched':len(matched),'yolo_correct':sum(r['correct'] is True for r in rs),
            'vlm_class_correct_matched':sum(r['vlm_correct_on_matched'] for r in matched),
            'supported':sum(r['vlm_decision']=='supported' for r in rs),
            'ambiguous_unknown_failed':sum(r['vlm_decision']!='supported' for r in rs),
            'true_correct_deferred':sum(r['correct'] is True and not r['agreement'] for r in rs),
            'matched_yolo_errors':sum(r['correct'] is False for r in matched)}
    groups={}
    for key,bounds in [('oriented_short_px',[0,8,16,32,64,float('inf')]),('elongation',[1,3,6,12,float('inf')]),('margin',[0,.05,.1,.2,.4,1.01])]:
        groups[key]={f'{a}-{b}':count([r for r in rows if a<=r[key]<b]) for a,b in zip(bounds,bounds[1:])}
    # Equal call-count diagnostic within the original middle confidence interval.
    middle=[r for r in rows if .3<=r['confidence']<.85]
    ranking={}
    for budget in [10,20,30,46]:
        ranking[str(budget)]={name:count(sorted(middle,key=lambda r:r[key])[:budget]) for name,key in [('low_conf','confidence'),('low_margin','margin')]}
    stats={'status':'development descriptive only; bins not validated thresholds; fixed original candidate association',
           'groups':groups,'equal_budget_middle':ranking,'corr_conf_margin':float(np.corrcoef([r['confidence'] for r in rows],[r['margin'] for r in rows])[0,1]),
           'matched_errors':[{k:r[k] for k in ['id','confidence','margin','top2_class','gt_class']} for r in rows if r['gt_class'] and r['correct'] is False]}
    OUT.mkdir(exist_ok=True)
    (OUT/'results.json').write_text(json.dumps({'stats':stats,'items':rows},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(stats,ensure_ascii=False,indent=2))
if __name__=='__main__': main()
