"""Paired, alternating GPU inference latency; never calls remote services."""
from pathlib import Path
import sys, json, time, hashlib
import numpy as np
import torch

KG=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(KG))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
prepare_ultralytics_runtime(KG)
from ultralytics import YOLO

def main():
    out=KG/'artifacts/lab_background_size_comparison_20260904'
    out.mkdir(exist_ok=False)
    weights=KG/'artifacts/lab_model_b_test_20260904/frozen_model_b/weights/best.pt'
    paths=sorted((KG/'datasets/waste11_lab_background_test_20260904/images/test').glob('*.jpg'))
    model=YOLO(str(weights))
    def predict(path,size):
        return model.predict(str(path),imgsz=size,conf=.1,iou=.7,device=0,batch=1,
                             half=False,agnostic_nms=False,max_det=300,verbose=False)[0]
    for size in [640,960]:
        for path in paths[:10]: predict(path,size)
    torch.cuda.synchronize()
    torch.cuda.reset_peak_memory_stats()
    rows=[]
    for repeat in range(3):
        for i,path in enumerate(paths):
            for size in ([640,960] if (repeat+i)%2==0 else [960,640]):
                torch.cuda.synchronize(); start=time.perf_counter()
                r=predict(path,size)
                torch.cuda.synchronize(); elapsed=(time.perf_counter()-start)*1000
                rows.append({'file':path.name,'repeat':repeat,'imgsz':size,'wall_ms':elapsed,**r.speed})
    summary=[]
    for size in [640,960]:
        sub=[r for r in rows if r['imgsz']==size]
        summary.append({'imgsz':size,'samples':len(sub),'mean_wall_ms':float(np.mean([r['wall_ms'] for r in sub])),
                        'median_wall_ms':float(np.median([r['wall_ms'] for r in sub])),
                        'p95_wall_ms':float(np.percentile([r['wall_ms'] for r in sub],95)),
                        'mean_inference_ms':float(np.mean([r['inference'] for r in sub]))})
    result={'weights_sha256':hashlib.sha256(weights.read_bytes()).hexdigest(),
            'method':'FP32 batch1; 10 warmups per size; 3 repetitions of 19 images; alternating paired order; CUDA synchronized wall time includes image decoding and predict API preprocess/inference/postprocess, excludes loading weights, saving, rendering, mask polygon extraction and VLM. Local warm-cache latency, not camera-to-action time.',
            'torch':torch.__version__,'gpu':torch.cuda.get_device_name(),
            'peak_allocated_mib':torch.cuda.max_memory_allocated()/1024**2,'summary':summary,'samples':rows}
    (out/'timing.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='samples'},indent=2))

if __name__=='__main__': main()
