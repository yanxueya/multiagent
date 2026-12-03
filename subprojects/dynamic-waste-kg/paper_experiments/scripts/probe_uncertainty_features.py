"""Read-only checkpoint probe; feature statistics and temporary branch-off evaluation."""
import csv
import hashlib
import json
import sys
from pathlib import Path
import cv2
import numpy as np
import torch
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
prepare_ultralytics_runtime(ROOT)
from ultralytics import YOLO
from ultralytics.data.augment import LetterBox
from wastekg.yolo.evaluation import build_segmentation_evaluation_summary, write_evaluation_artifacts
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES


def main():
    out = ROOT/'artifacts/uncertainty_feature_probe_20260904'
    out.mkdir(exist_ok=False)
    weights = ROOT/'artifacts/uncertainty_ablation_evaluation_20260904/frozen/evidence/best.pt'
    before_hash = hashlib.sha256(weights.read_bytes()).hexdigest()
    wrapper = YOLO(str(weights))
    model = wrapper.model.float().eval().cuda()
    ua = model.model[-1].ua
    rows, inventory = [], []
    current = {}

    def probe(module, inputs, outputs):
        features = inputs[0]
        projected = [p(x) for p,x in zip(module.project,features)]
        for l,x in enumerate(features):
            context = module.context[l](torch.cat([F.interpolate(z,size=x.shape[-2:],mode='nearest') for z in projected],1))
            e = F.softplus(module.evidence[l](context).float())
            alpha = e+1
            strength = alpha.sum(1,keepdim=True)
            p = alpha/strength
            u = 3/strength
            entropy = -(p*p.log()).sum(1,keepdim=True)/np.log(3)
            delta = outputs[l]-x
            fg = F.interpolate(current['fg'],size=x.shape[-2:],mode='nearest').bool()
            valid = F.interpolate(current['valid'],size=x.shape[-2:],mode='nearest').bool()
            for region,mask in [('foreground',fg & valid),('background',~fg & valid),('valid',valid)]:
                n = int(mask.sum())
                if not n:
                    continue
                values = u[mask]
                expanded = mask.expand_as(x)
                ratio = delta[expanded].norm()/x[expanded].norm().clamp_min(1e-12)
                row = dict(domain=current['domain'],file=current['file'],level=l+3,region=region,positions=n,
                    residual_relative_l2=float(ratio),u_mean=float(values.mean()),u_std=float(values.std(unbiased=False)),
                    u_min=float(values.min()),u_max=float(values.max()),
                    u_below_005=float((values<.05).float().mean()),u_above_095=float((values>.95).float().mean()),
                    evidence_mean=float(e[mask.expand_as(e)].mean()),entropy_mean=float(entropy[mask].mean()))
                for k in range(3):
                    v = p[:,k:k+1][mask]
                    row[f'p{k+1}_mean']=float(v.mean());row[f'p{k+1}_std']=float(v.std(unbiased=False))
                rows.append(row)

    handle=ua.register_forward_hook(probe)
    domains = dict(background='waste11_lab_background_test_20260904',lab='waste11_lab_20260904',public='waste11_public_nocdw_20260904_v1')
    with torch.inference_mode():
        for domain,folder in domains.items():
            root=ROOT/'datasets'/folder
            paths=sorted((root/'images/test').glob('*.jpg'))
            if domain=='public':
                paths=sorted(paths,key=lambda p:hashlib.sha256(p.name.encode()).hexdigest())[:36]
            for path in paths:
                im=cv2.imread(str(path));h,w=im.shape[:2]
                label=root/'labels/test'/f'{path.stem}.txt'
                mask=np.zeros((h,w),np.uint8)
                for line in label.read_text().splitlines():
                    a=np.array(list(map(float,line.split())));poly=a[1:].reshape(-1,2)*[w,h]
                    cv2.fillPoly(mask,[np.round(poly).astype(np.int32)],1)
                ratio=min(640/w,640/h);nw,nh=round(w*ratio),round(h*ratio)
                left,top=round((640-nw)/2-.1),round((640-nh)/2-.1)
                padded=np.zeros((640,640),np.uint8);valid=np.zeros_like(padded)
                padded[top:top+nh,left:left+nw]=cv2.resize(mask,(nw,nh),interpolation=cv2.INTER_NEAREST)
                valid[top:top+nh,left:left+nw]=1
                current.update(domain=domain,file=path.name,
                    fg=torch.tensor(padded,device='cuda')[None,None].float(),
                    valid=torch.tensor(valid,device='cuda')[None,None].float())
                image=LetterBox(new_shape=(640,640),auto=False)(image=im)
                tensor=torch.from_numpy(np.ascontiguousarray(image[:,:,::-1].transpose(2,0,1))).cuda().float()[None]/255
                model(tensor)
                inventory.append(dict(domain=domain,file=path.name,image_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),label_sha256=hashlib.sha256(label.read_bytes()).hexdigest()))
            print(f'PROBED {domain}: {len(paths)}',flush=True)
    handle.remove()
    with (out/'per_image_features.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    aggregate=[]
    for domain in domains:
        for level in [3,4,5]:
            for region in ['foreground','background','valid']:
                selected=[r for r in rows if (r['domain'],r['level'],r['region'])==(domain,level,region)]
                item=dict(domain=domain,level=level,region=region,images=len(selected))
                for key in ['residual_relative_l2','u_mean','u_std','evidence_mean','entropy_mean','u_below_005','u_above_095','p1_mean','p2_mean','p3_mean','p1_std','p2_std','p3_std']:
                    values=[r[key] for r in selected];item[key]=dict(mean=float(np.mean(values)),min=float(np.min(values)),max=float(np.max(values)))
                aggregate.append(item)
    (out/'feature_summary.json').write_text(json.dumps(dict(weights_sha256=before_hash,gate=ua.amplitude.detach().tanh().tolist(),
        sampling='All 19 background, all 36 lab test; first 36 public filenames by SHA256 order. Diagnostic subset only, equal image weighting; padding excluded; mask union defines foreground, no true background subclass.',
        input='640 square LetterBox, float32, eval, unfused; no training or weight update',inventory=inventory,aggregate=aggregate),indent=2),encoding='utf-8')
    # Same trained evidence model; ablate only its residual amplitude in memory.
    with torch.no_grad():
        ua.amplitude.zero_()
    metrics=wrapper.val(data=str(ROOT/'datasets/waste11_lab_background_test_20260904/data.yaml'),split='test',imgsz=640,batch=4,
        device=0,workers=2,plots=True,project=str(out),name='branch_off',exist_ok=False)
    summary=build_segmentation_evaluation_summary(class_names=KNOWN_VISUAL_CLASSES,box_metric=metrics.box,mask_metric=metrics.seg,
        class_instance_counts=metrics.nt_per_class,speed_ms=metrics.speed,split='test',image_count=19)
    write_evaluation_artifacts(summary,out/'branch_off_metrics',metadata=dict(weights_sha256=before_hash,intervention='Set all three residual amplitudes to zero in memory; no retraining or checkpoint overwrite',imgsz=640,batch=4))
    assert hashlib.sha256(weights.read_bytes()).hexdigest()==before_hash
    print('PROBE COMPLETE '+json.dumps(summary['overall']),flush=True)


if __name__=='__main__':main()
