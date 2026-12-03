"""Audit retained historical image references and run frozen B; no training."""
from pathlib import Path
import sys,json,hashlib,time
from collections import Counter
import numpy as np

KG=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(KG))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
prepare_ultralytics_runtime(KG)
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES
from ultralytics import YOLO
import torch
from PIL import Image,ImageDraw

def sha(p):
    with open('\\\\?\\'+str(p.resolve()),'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()

def main():
    out=KG/'artifacts/current_yolo_vlm_images_20260904'
    if out.exists() and any(out.iterdir()):raise ValueError('Refusing to overwrite results')
    out.mkdir(exist_ok=True)
    names=json.loads((KG/'artifacts/vlm_baselines_retained_20260904/retained_images.json').read_text())
    dataset=KG/'datasets/waste11_public_nocdw_20260904_v1'
    historical=Path(r'E:\博论相关\constructionwaste\multiagent-master\subprojects\dynamic-waste-kg\artifacts\baselines\0817')
    records=[];counts=Counter();paths=[]
    for name in names:
        assert not name.lower().startswith('cdw')
        found=list((dataset/'images').glob('*/'+name+'.*'));assert len(found)==1
        p=found[0];label=dataset/'labels'/p.parent.name/(name+'.txt')
        lines=label.read_text().splitlines()
        classes=Counter(int(line.split()[0]) for line in lines if line.strip());counts.update(classes)
        originals=list(historical.glob('*/evidence/'+name+'/*__original.*'))
        old=json.loads((KG/'artifacts/vlm_baselines_retained_20260904/glm45v_zero_shot/per_image'/f'{name}.json').read_text())
        matches=[str(q) for q in originals if sha(q)==sha(p)]
        records.append({'image':str(p),'label':str(label),'image_sha256':sha(p),'label_sha256':sha(label),
                        'public_split':p.parent.name,'gt_count':sum(classes.values()),'class_counts':dict(classes),
                        'historical_gt_count':old['num_gt'],'historical_label_missing':old['label_missing'],
                        'historical_original_hash_match':matches[:1],
                        'historical_original_candidates':len(originals)})
        paths.append(p)
    (out/'images.txt').write_text('\n'.join(str(p) for p in paths)+'\n',encoding='utf-8')
    cfg={'path':str(out),'train':[],'val':str(out/'images.txt'),'test':str(out/'images.txt'),
         'names':dict(enumerate(KNOWN_VISUAL_CLASSES))}
    import yaml
    (out/'data.yaml').write_text(yaml.safe_dump(cfg,sort_keys=False),encoding='utf-8')
    weights=KG/'artifacts/lab_model_b_test_20260904/frozen_model_b/weights/best.pt'
    manifest={'weights':str(weights),'weights_sha256':sha(weights),'images':len(paths),'instances':sum(counts.values()),
              'class_counts':{KNOWN_VISUAL_CLASSES[k]:v for k,v in sorted(counts.items())},'records':records,
              'scope':'Reference existing public test images; canonical 11-class labels; historical cached metrics use different labels and must not be compared directly.'}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    model=YOLO(str(weights));predictions=[]
    for p in paths:
        r=model.predict(str(p),imgsz=640,conf=.10,iou=.7,device=0,batch=1,max_det=300,verbose=False)[0]
        r.save(filename=str(out/(p.stem+'_pred.jpg')))
        predictions.append({'image':str(p),'instances':[{'class_id':int(b.cls.item()),'confidence':float(b.conf.item()),
            'bbox_xyxy':b.xyxy[0].cpu().tolist(),'mask_polygon':r.masks.xy[i].tolist()} for i,b in enumerate(r.boxes)]})
    (out/'predictions_conf010.json').write_text(json.dumps(predictions,indent=2),encoding='utf-8')
    for p in paths[:10]:model.predict(str(p),imgsz=640,conf=.1,iou=.7,device=0,batch=1,half=False,verbose=False)
    samples=[]
    for repeat in range(3):
        for p in paths:
            torch.cuda.synchronize();start=time.perf_counter()
            r=model.predict(str(p),imgsz=640,conf=.1,iou=.7,device=0,batch=1,half=False,verbose=False)[0]
            torch.cuda.synchronize()
            samples.append({'image':p.name,'repeat':repeat,'wall_ms':(time.perf_counter()-start)*1000,**r.speed})
    timing={'mean_wall_ms':float(np.mean([s['wall_ms'] for s in samples])),
            'p95_wall_ms':float(np.percentile([s['wall_ms'] for s in samples],95)),
            'mean_inference_ms':float(np.mean([s['inference'] for s in samples])),
            'scope':'54 measurements after 10 warmups, FP32 GPU batch1, conf .10, size640; synchronized predict API wall time including image load; excludes weights load, saving, mask polygon extraction, VLM.','samples':samples}
    (out/'timing.json').write_text(json.dumps(timing,indent=2),encoding='utf-8')
    canvas=Image.new('RGB',(1440,6*300),'white');draw=ImageDraw.Draw(canvas)
    for i,p in enumerate(paths):
        im=Image.open(out/(p.stem+'_pred.jpg')).convert('RGB');im.thumbnail((475,268))
        x=(i%3)*480;y=(i//3)*300;canvas.paste(im,(x,y));draw.text((x+5,y+272),f'{i+1}: {p.stem[:40]}',fill='black')
    canvas.save(out/'overview.jpg')
    print(json.dumps({'images':len(paths),'gt':manifest['instances'],'classes':manifest['class_counts'],
        'original_hash_matches':sum(bool(r['historical_original_hash_match']) for r in records),
        'count_differences':[{ 'file':Path(r['image']).name,'current':r['gt_count'],'old':r['historical_gt_count']} for r in records if r['gt_count']!=r['historical_gt_count']],
        'timing':{k:v for k,v in timing.items() if k!='samples'}},indent=2))

if __name__=='__main__':main()
