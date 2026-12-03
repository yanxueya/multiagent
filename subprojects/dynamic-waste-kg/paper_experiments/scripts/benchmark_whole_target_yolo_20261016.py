"""Measure local model-C inference only; never train or replace frozen predictions."""
from pathlib import Path
import argparse,hashlib,json,sys,time,statistics
import numpy as np

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
OUT=ROOT/'artifacts/whole_target_v3_same_images_20261016/presentation_v2'
OUT.mkdir(exist_ok=True)
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
from wastekg.yolo.image_pipeline import records_from_yolo_result

def main(conf=.01):
    target=OUT/({.25:'yolo_standard025_timing.json', .02:'yolo_candidate002_timing.json', .01:'yolo_local_timing.json'}[conf])
    if target.exists():print('Existing timing retained:',target);return
    manifest=json.loads((OUT.parent/'manifest.json').read_text(encoding='utf-8'))
    key=json.loads((OUT.parent/'evaluation_key.json').read_text(encoding='utf-8'))
    weights=Path(manifest['weights'])
    assert hashlib.sha256(weights.read_bytes()).hexdigest()==manifest['weights_sha256']
    prepare_ultralytics_runtime(ROOT)
    import torch,ultralytics
    from ultralytics import YOLO
    if not torch.cuda.is_available():raise RuntimeError('GPU unavailable; CPU timing would not match intended deployment')
    free,total=torch.cuda.mem_get_info()
    print('GPU available GiB',round(free/2**30,2),'total',round(total/2**30,2),flush=True)
    if free<2.5*2**30:raise RuntimeError('Insufficient free VRAM')
    model=YOLO(str(weights))
    options=dict(imgsz=640,rect=False,batch=1,conf=conf,iou=.7,max_det=300,device='0',half=False,
                 agnostic_nms=False,augment=False,retina_masks=False,save=False,verbose=False)
    for _ in range(2):model.predict(key['images'][0]['image'],**options)
    rows=[]
    for i,image in enumerate(key['images'],1):
        samples=[];speeds=[];pred=None
        for _ in range(3):
            torch.cuda.synchronize();tic=time.perf_counter()
            r=model.predict(image['image'],**options)[0]
            pred=[x for x in records_from_yolo_result(r) if x['yolo_confidence']>=max(.02,conf)]
            torch.cuda.synchronize();samples.append(time.perf_counter()-tic);speeds.append(r.speed)
        frozen=[p for p in image['predictions'] if p['confidence']>=max(.02,conf)]
        same_count=len(pred)==len(frozen)
        same_classes=same_count and all(a['yolo_class_name']==b['class'] for a,b in zip(pred,frozen))
        max_conf=max((abs(a['yolo_confidence']-b['confidence']) for a,b in zip(pred,frozen)),default=0) if same_count else None
        rows.append({'id':image['id'],'seconds':samples,'median_seconds':statistics.median(samples),
            'ultralytics_speed_ms':speeds,'frozen_count':len(frozen),'timing_count':len(pred),
            'same_count_and_ordered_classes':same_classes,'max_confidence_difference':max_conf})
        if i%10==0:print('timing',i,60,flush=True)
    med=[r['median_seconds'] for r in rows]
    result={'mode':'GPU local timing measurement; no training or new API calls; frozen predictions unchanged',
        'images':60,'warmup_calls':2,'repeats_per_image':3,'options':options,
        'timing_scope':'file loading + model.predict + record/mask-polygon conversion; CUDA synchronized; excludes model loading and warmup',
        'seconds_sum_image_medians':sum(med),'seconds_mean_image_medians':statistics.mean(med),
        'seconds_median_image_medians':statistics.median(med),'seconds_p95_image_medians':float(np.percentile(med,95)),
        'frozen_output_unchanged':True,'same_count_and_classes_images':sum(r['same_count_and_ordered_classes'] for r in rows),
        'runtime':{'torch':torch.__version__,'ultralytics':ultralytics.__version__,'gpu':torch.cuda.get_device_name(0)},'rows':rows}
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='rows'},ensure_ascii=False,indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--conf',type=float,choices=[.01,.02,.25],default=.01)
    main(parser.parse_args().conf)
