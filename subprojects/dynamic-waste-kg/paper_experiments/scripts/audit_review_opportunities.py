"""Full validation image audit; no VLM, no training, no test-set selection."""
import json,sys,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]; sys.path.insert(0,str(ROOT))
import cv2
import numpy as np
from PIL import Image
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
from wastekg.yolo.image_pipeline import records_from_yolo_result
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES as CLASSES
BASE=ROOT/'artifacts/selective_review_natural6_20260914'
OUT=ROOT/'artifacts/review_opportunities_fullval_20260914'
def read(p): return json.loads(p.read_text(encoding='utf8'))
def save(p,v): p.write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding='utf8')
def main():
    OUT.mkdir(exist_ok=True); (OUT/'images').mkdir(exist_ok=True)
    source=read(BASE/'manifest.json')
    assert hashlib.sha256(Path(source['weights']).read_bytes()).hexdigest()==source['weights_sha256']
    previous=set()
    def collect(v):
        if isinstance(v,str) and Path(v).suffix.lower() in ('.jpg','.jpeg','.png'): previous.add(Path(v).name)
        elif isinstance(v,dict):
            for x in v.values(): collect(x)
        elif isinstance(v,list):
            for x in v: collect(x)
    for folder in ['selective_review_natural6_20260914','clear_semantic_probe10_v2_20260911','attribute_pilot_plan_20260909','semantic_review_probe_20260911_outline','clear10_description_compare_20260911']:
        for p in (ROOT/'artifacts'/folder).glob('*manifest.json'): collect(read(p))
    prepare_ultralytics_runtime(ROOT)
    from ultralytics import YOLO
    model=YOLO(source['weights']); images=[]; wrong=[]
    for domain,dataset in [('public','waste11_public_nocdw_20260904_v1'),('lab','waste11_lab_20260904')]:
        folder=ROOT/'datasets'/dataset
        paths=sorted(p for p in (folder/'images/val').iterdir() if p.suffix.lower() in ('.jpg','.jpeg','.png'))
        for n,path in enumerate(paths):
            label=folder/'labels/val'/(path.stem+'.txt'); key=domain+'_'+path.stem
            cache=OUT/'images'/(key+'.json')
            if cache.exists(): item=read(cache)
            else:
                with Image.open(path) as pic: w,h=pic.size
                result=model.predict(str(path),imgsz=640,rect=False,conf=.05,iou=.7,max_det=100,device=0,verbose=False)[0]
                preds=records_from_yolo_result(result)
                gt=[]
                def mask(poly):
                    a=np.zeros((640,640),np.uint8); cv2.fillPoly(a,[np.rint(np.asarray(poly)*640).astype(np.int32)],1); return a.astype(bool)
                for line in label.read_text().splitlines():
                    v=list(map(float,line.split())); poly=list(zip(v[1::2],v[2::2])); gt.append((CLASSES[int(v[0])],mask(poly)))
                edges=[]
                for i,p in enumerate(preds):
                    pm=mask([(x/w,y/h) for x,y in p['mask_polygon']]) if len(p['mask_polygon'])>=3 else np.zeros((640,640),bool)
                    for j,(_,gm) in enumerate(gt):
                        inter=np.count_nonzero(pm&gm); union=np.count_nonzero(pm|gm); iou=inter/union if union else 0
                        if iou>=.5: edges.append((iou,i,j))
                counts={}; cases=[]
                for threshold in [.05,.3,.85]:
                    chosen={i for i,p in enumerate(preds) if p['yolo_confidence']>=threshold}; matched={}; used=set()
                    for iou,i,j in sorted(edges,reverse=True):
                        if i in chosen and i not in matched and j not in used: matched[i]=(j,iou); used.add(j)
                    errors=[i for i,(j,_) in matched.items() if preds[i]['yolo_class_name']!=gt[j][0]]
                    counts[str(threshold)]={'pred':len(chosen),'matched':len(matched),'correct':len(matched)-len(errors),'class_wrong':len(errors),'unmatched':len(chosen)-len(matched),'missed_gt':len(gt)-len(matched)}
                    if threshold==.05:
                        for i in errors:
                            j,iou=matched[i]; p=preds[i]; poly=np.asarray(p['mask_polygon'],np.float32); sides=sorted(cv2.minAreaRect(poly)[1])
                            cases.append({'candidate':i,'yolo':p['yolo_class_name'],'gt':gt[j][0],'gt_line':j+1,'confidence':p['yolo_confidence'],'mask_iou':iou,
                                'short_px':sides[0],'long_px':sides[1],'bbox':p['bbox_xyxy'],'mask_polygon':p['mask_polygon']})
                item={'path':str(path),'label':str(label),'domain':domain,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'gt':len(gt),'counts':counts,'wrong_cases':cases,'known_prior_pilot':path.name in previous}
                save(cache,item)
            images.append(item)
            wrong.extend({**c,'path':item['path'],'domain':domain,'known_prior_pilot':item['known_prior_pilot'],'sha256':item['sha256']} for c in item['wrong_cases'])
            if (n+1)%50==0 or n+1==len(paths): print(domain,n+1,'/',len(paths),flush=True)
    totals={}
    for domain in ['public','lab']:
        rs=[r for r in images if r['domain']==domain]; t={}
        for threshold in ['0.05','0.3','0.85']:
            c={k:sum(r['counts'][threshold][k] for r in rs) for k in rs[0]['counts'][threshold]}
            c['precision']=c['correct']/c['pred'] if c['pred'] else None
            c['correct_instance_recall']=c['correct']/sum(r['gt'] for r in rs)
            c['classification_accuracy_matched']=c['correct']/c['matched'] if c['matched'] else None;t[threshold]=c
        totals[domain]={'images':len(rs),'gt':sum(r['gt'] for r in rs),'thresholds':t}
    reliable=[c for c in wrong if c['mask_iou']>=.75]
    stat={'totals':totals,'wrong_all':len(wrong),'wrong_images':len(set(c['path'] for c in wrong)),
        'reliable_wrong':len(reliable),'reliable_wrong_images':len(set(c['path'] for c in reliable)),
        'reliable_middle':sum(.3<=c['confidence']<.85 for c in reliable),
        'reliable_high':sum(c['confidence']>=.85 for c in reliable),
        'reliable_not_known_pilot':sum(not c['known_prior_pilot'] for c in reliable),
        'reliable_unique_image_hashes':len(set(c['sha256'] for c in reliable)),
        'limitations':'validation development; prior-pilot exclusion partial; no near-duplicate/scene independence certification; reliable means IoU>=.75 not visual sufficiency; cv2 rounded raster differs slightly from PIL earlier'}
    save(OUT/'summary.json',stat);save(OUT/'wrong_candidates.json',wrong);save(OUT/'image_index.json',images)
    save(OUT/'protocol.json',{'weights':source['weights'],'weights_sha256':source['weights_sha256'],'split':'val','imgsz':640,'rect':False,'conf':.05,'iou':.7,'max_det':100,'match':'class-blind greedy mask IoU >=.5; reliable subgroup >=.75; all images chosen before predictions'})
    print(json.dumps(stat,ensure_ascii=False,indent=2))
if __name__=='__main__': main()
