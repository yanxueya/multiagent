"""Paired candidate/appearance diagnostics. No training, no checkpoint selection."""
import csv
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import linear_sum_assignment

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
prepare_ultralytics_runtime(ROOT)
from ultralytics import YOLO
from evaluate_background_localization import matching, raster

OUT = ROOT/'artifacts/budget_appearance_diagnosis_20260905'
WEIGHTS = {
    'C0': ROOT/'artifacts/uncertainty_ablation_evaluation_20260904/frozen/control/best.pt',
    'M': ROOT/'artifacts/multiscale_structure_evaluation_20260904/frozen/best.pt',
}
HASHES = {'C0': 'b0ed6d66a55e79a2c5950a74b004fdbf45db714c0fd69a00bd3e1d78617f44a3',
          'M': 'b6c3499ba5fc844868111d09ced0d5e49f3564167bb073229d079a599ebe13c0'}
CONDITIONS = {'clean': (1., [1.,1.,1.], 'global')}
for scope in ['global', 'background']:
    for name, brightness, gains in [('dark',.8,[1.,1.,1.]), ('bright',1.2,[1.,1.,1.]),
                                   ('warm',1.,[.9,1.,1.1]), ('cool',1.,[1.1,1.,.9])]:
        CONDITIONS[f'{scope}_{name}']=(brightness,gains,scope)


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path): return json.loads(path.read_text(encoding='utf-8'))
def save(path, obj): path.write_text(json.dumps(obj, ensure_ascii=False, indent=2,
    default=lambda v: v.item() if isinstance(v,np.generic) else v.tolist()), encoding='utf-8')


def write_csv(path, rows):
    if not rows: return
    with path.open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)


def pair(matrix, threshold=.5):
    """Lexicographic max cardinality then max IoU, with dummy unmatched columns."""
    ng,npred=matrix.shape
    if not ng or not npred: return []
    # Any additional admissible match outweighs ALL possible IoU tie-break gains.
    bonus=min(ng,npred)+1.
    score=np.zeros((ng,npred+ng))
    score[:,:npred]=np.where(matrix>=threshold,bonus+matrix,-bonus)
    gs,ps=linear_sum_assignment(-score)
    return [(int(g),int(p)) for g,p in zip(gs,ps) if p<npred and matrix[g,p]>=threshold]


def arrays(record, ids):
    ng=len(record['gt_classes']);npred=len(record['confidence'])
    return {k:np.asarray(record[k],dtype=float).reshape(ng,npred)[:,ids] for k in ['box_iou','mask_iou']}


def evaluate(record, ids):
    matrices=arrays(record,ids); gt=np.asarray(record['gt_classes']);pc=np.asarray(record['pred_classes'])[ids]
    result=dict(gt=len(gt),candidates=len(ids))
    for kind in ['box','mask']:
        mat=matrices[f'{kind}_iou']
        for threshold in [.5,.75]:
            p=pair(mat,threshold); suffix=f'{kind}{int(threshold*100)}'
            result[suffix]=len(p)
        p=pair(mat,.5)
        correct=sum(gt[g]==pc[j] for g,j in p)
        result[kind+'_correct']=int(correct)
        result[kind+'_wrong']=len(p)-int(correct)
        result[kind+'_extra']=len(ids)-len(p)
    return result


def paired_interval(numerator, denominator, seed=20260905):
    """Image-cluster bootstrap ratio; signed numerator allows paired changes."""
    num=np.asarray(numerator,dtype=float);den=np.asarray(denominator,dtype=float)
    if not den.sum():return dict(estimate=None,ci95=[None,None],images=len(num))
    rng=np.random.default_rng(seed);idx=rng.integers(0,len(num),(2000,len(num)))
    d=den[idx].sum(1);n=num[idx].sum(1);valid=d>0
    return dict(estimate=float(num.sum()/den.sum()),ci95=np.quantile(n[valid]/d[valid],[.025,.975]).tolist(),images=len(num))


def common_objects(a,b,ia,ib,matcher=pair):
    ma,mb=arrays(a,ia),arrays(b,ib)
    pa=dict(matcher(ma['box_iou'],.5));pb=dict(matcher(mb['box_iou'],.5))
    rows=[]
    for g in sorted(pa.keys() & pb.keys()):
        ca=a['pred_classes'][int(ia[pa[g]])]==a['gt_classes'][g]
        cb=b['pred_classes'][int(ib[pb[g]])]==b['gt_classes'][g]
        va=float(ma['mask_iou'][g,pa[g]]);vb=float(mb['mask_iou'][g,pb[g]])
        rows.append(dict(gt_id=g,class_id=a['gt_classes'][g],C0_mask_iou=va,M_mask_iou=vb,delta=vb-va,
                         C0_correct=bool(ca),M_correct=bool(cb),category=f'{int(ca)}{int(cb)}'))
    return rows


def budget_analysis():
    old=read(ROOT/'artifacts/uncertainty_ablation_evaluation_20260904/control_localization/results.json')
    new=read(ROOT/'artifacts/multiscale_structure_evaluation_20260904/structure_localization/results.json')
    assert old['weights_sha256']==HASHES['C0'] and new['weights_sha256']==HASHES['M']
    assert len(old['records'])==len(new['records'])==19
    budget_rows=[];objects=[];sensitivity=[]
    for a,b in zip(old['records'],new['records']):
        for key in ['file','image_sha256','label_sha256','gt_classes','shape']:assert a[key]==b[key],key
        # Original rows are confidence-ordered in Ultralytics, but sort explicitly and stably.
        sa=np.argsort(-np.asarray(a['confidence']),kind='stable');sb=np.argsort(-np.asarray(b['confidence']),kind='stable')
        for mode in ['cap','equal']:
            for k in [5,10,15,20]:
                count=min(k,len(sa),len(sb)) if mode=='equal' else k
                ia,ib=sa[:count],sb[:count]
                if mode=='equal':assert len(ia)==len(ib)
                for model,rec,ids in [('C0',a,ia),('M',b,ib)]:
                    budget_rows.append(dict(file=a['file'],mode=mode,K=k,model=model,**evaluate(rec,ids)))
                for row in common_objects(a,b,ia,ib):objects.append(dict(file=a['file'],mode=mode,K=k,**row))
                for matcher,label in [(pair,'cardinality_then_iou'),(matching,'legacy_cardinality')]:
                    r=common_objects(a,b,ia,ib,matcher)
                    sensitivity.append(dict(file=a['file'],mode=mode,K=k,matcher=label,common=len(r),sum_delta=sum(x['delta'] for x in r)))
    write_csv(OUT/'budget_per_image.csv',budget_rows);write_csv(OUT/'common_objects.csv',objects)
    write_csv(OUT/'matching_sensitivity.csv',sensitivity)
    summary=[]
    for mode in ['cap','equal']:
        for k in [5,10,15,20]:
            aa=[r for r in budget_rows if (r['mode'],r['K'],r['model'])==(mode,k,'C0')]
            bb=[r for r in budget_rows if (r['mode'],r['K'],r['model'])==(mode,k,'M')]
            item=dict(mode=mode,K=k,C0={key:sum(r[key] for r in aa) for key in aa[0] if key not in ['file','mode','K','model']},
                      M={key:sum(r[key] for r in bb) for key in bb[0] if key not in ['file','mode','K','model']})
            item['paired_delta']={key:paired_interval([b[key]-a[key] for a,b in zip(aa,bb)],[a['gt'] for a in aa]) for key in ['box50','mask50','mask75','box_correct']}
            obj=[r for r in objects if (r['mode'],r['K'])==(mode,k)]
            item['common']={}
            for category in ['all','11','10','01','00']:
                chosen=[r for r in obj if category=='all' or r['category']==category]
                num=[sum(r['delta'] for r in chosen if r['file']==a['file']) for a in aa]
                den=[sum(r['file']==a['file'] for r in chosen) for a in aa]
                item['common'][category]=dict(count=len(chosen),C0_mean=float(np.mean([r['C0_mask_iou'] for r in chosen])) if chosen else None,
                    M_mean=float(np.mean([r['M_mask_iou'] for r in chosen])) if chosen else None,delta=paired_interval(num,den))
            summary.append(item)
    save(OUT/'budget_summary.json',summary)
    print('BUDGET COMPLETE',flush=True)


def ground_truth(image,label):
    h,w=image.shape[:2]; masks=[];boxes=[];classes=[]
    for line in label.read_text().splitlines():
        a=np.array(list(map(float,line.split())))
        p=a[1:].reshape(-1,2)*[w,h]
        masks.append(raster(p,(h,w)).astype(np.uint8));boxes.append([*p.min(0),*p.max(0)]);classes.append(int(a[0]))
    return masks,np.asarray(boxes).reshape(-1,4),classes


def perturb(image,fg,condition):
    brightness,gains,scope=CONDITIONS[condition]
    changed=image.astype(np.float32)*brightness*np.asarray(gains,dtype=np.float32)
    protected=cv2.dilate(fg,np.ones((7,7),np.uint8))
    if scope=='background':
        blend=np.clip(cv2.distanceTransform(1-protected,cv2.DIST_L2,5)/12,0,1)[...,None]
        changed=image*(1-blend)+changed*blend
    result=np.clip(changed,0,255).astype(np.uint8)
    if scope=='background':
        result[protected.astype(bool)]=image[protected.astype(bool)]
        assert np.array_equal(result[fg.astype(bool)],image[fg.astype(bool)])
    stats=dict(changed_fraction=float(np.mean(np.any(result!=image,axis=2))),
        mean_abs_change=float(np.abs(result.astype(float)-image).mean()),
        clipped_channel_fraction=float(np.mean((changed<0)|(changed>255))),
        foreground_change=float(np.abs(result.astype(float)-image)[fg.astype(bool)].mean()) if fg.any() else 0.)
    return result,stats


def prediction_record(result,gt_masks,gb,gc):
    pb=result.boxes.xyxy.cpu().numpy();pc=result.boxes.cls.cpu().numpy().astype(int)
    pm=[raster(p,result.orig_shape).astype(np.uint8) for p in result.masks.xy] if result.masks is not None else []
    assert len(pm)==len(pb)
    bi=np.zeros((len(gc),len(pb)));mi=np.zeros_like(bi)
    ga=[cv2.countNonZero(m) for m in gt_masks];pa=[cv2.countNonZero(m) for m in pm]
    for g,a in enumerate(gb):
        for p,b in enumerate(pb):
            low=np.maximum(a[:2],b[:2]);high=np.minimum(a[2:],b[2:]);inter=np.prod(np.maximum(high-low,0))
            bi[g,p]=inter/(np.prod(a[2:]-a[:2])+np.prod(b[2:]-b[:2])-inter+1e-9)
            overlap=cv2.countNonZero(cv2.bitwise_and(gt_masks[g],pm[p]))
            mi[g,p]=overlap/(ga[g]+pa[p]-overlap+1e-9)
    return dict(gt_classes=gc,pred_classes=pc.tolist(),confidence=result.boxes.conf.cpu().tolist(),box_iou=bi.tolist(),mask_iou=mi.tolist())


def transitions(clean,changed):
    ia=np.flatnonzero(np.asarray(clean['confidence'])>=.1);ib=np.flatnonzero(np.asarray(changed['confidence'])>=.1)
    a,b=arrays(clean,ia),arrays(changed,ib)
    pa=dict(pair(a['box_iou'],.5));pb=dict(pair(b['box_iou'],.5));common=pa.keys() & pb.keys()
    ca=np.asarray(clean['pred_classes']);cb=np.asarray(changed['pred_classes']);gt=clean['gt_classes']
    # Per-GT mask quality assigned by box matching; unmatched counts as zero, including both-missed.
    qa=np.zeros(len(gt));qb=np.zeros(len(gt))
    for g,p in pa.items():qa[g]=a['mask_iou'][g,p]
    for g,p in pb.items():qb[g]=b['mask_iou'][g,p]
    return dict(clean_box=len(pa),perturbed_box=len(pb),common=len(common),lost=len(pa.keys()-pb.keys()),gained=len(pb.keys()-pa.keys()),
        class_flips=sum(ca[ia[pa[g]]]!=cb[ib[pb[g]]] for g in common),
        correct_to_wrong=sum(ca[ia[pa[g]]]==gt[g] and cb[ib[pb[g]]]!=gt[g] for g in common),
        wrong_to_correct=sum(ca[ia[pa[g]]]!=gt[g] and cb[ib[pb[g]]]==gt[g] for g in common),
        quality_delta_sum=float((qb-qa).sum()),common_iou_delta_sum=float(sum(qb[g]-qa[g] for g in common)))


def appearance_analysis(inventory):
    rows=[];traces=[]
    for model,weights in WEIGHTS.items():
        yolo=YOLO(str(weights))
        for index,item in enumerate(inventory):
            path=Path(item['image']);label=Path(item['label']);im=cv2.imread(str(path));assert im is not None
            gm,gb,gc=ground_truth(im,label);fg=np.maximum.reduce(gm) if gm else np.zeros(im.shape[:2],np.uint8)
            clean=None
            for condition in CONDITIONS:
                changed,stats=perturb(im,fg,condition)
                if condition=='clean':assert np.array_equal(changed,im)
                pred=yolo.predict(changed,imgsz=640,conf=.05,iou=.7,max_det=300,device=0,batch=1,half=False,verbose=False)[0]
                record=prediction_record(pred,gm,gb,gc)
                if condition=='clean':clean=record
                ids=np.flatnonzero(np.asarray(record['confidence'])>=.1)
                row=dict(model=model,domain=item['domain'],file=path.name,condition=condition,**evaluate(record,ids),**transitions(clean,record),**stats)
                rows.append(row)
                traces.append(dict(model=model,domain=item['domain'],file=path.name,condition=condition,
                    decoded_input_sha256=hashlib.sha256(changed.tobytes()).hexdigest(),**record))
                if model=='C0' and index in [0,36]:
                    preview=cv2.resize(changed,(480,round(changed.shape[0]*480/changed.shape[1])))
                    cv2.imwrite(str(OUT/f'preview_{item["domain"]}_{condition}.png'),preview)
            assert sha(path)==item['image_sha256'] and sha(label)==item['label_sha256']
            if index%6==0:print(f'APPEARANCE {model} {index+1}/{len(inventory)}',flush=True)
        write_csv(OUT/'appearance_per_image.csv',rows)
        save(OUT/'appearance_predictions.json',traces)
        del yolo
    summarize_appearance(rows)


def summarize_appearance(rows):
    summaries=[]
    for model in WEIGHTS:
        for domain in ['public','lab']:
            clean=[r for r in rows if (r['model'],r['domain'],r['condition'])==(model,domain,'clean')]
            for condition in CONDITIONS:
                selected=[r for r in rows if (r['model'],r['domain'],r['condition'])==(model,domain,condition)]
                assert [r['file'] for r in clean]==[r['file'] for r in selected]
                totals={key:sum(r[key] for r in selected) for key in ['gt','candidates','box50','mask50','mask75','box_correct','box_wrong','box_extra','lost','gained','common','class_flips','correct_to_wrong','wrong_to_correct','quality_delta_sum','common_iou_delta_sum']}
                intervals={key:paired_interval([r[key]-c[key] for r,c in zip(selected,clean)],[r['gt'] for r in selected]) for key in ['box50','mask50','mask75','box_correct']}
                intervals['all_gt_quality']=paired_interval([r['quality_delta_sum'] for r in selected],[r['gt'] for r in selected])
                summaries.append(dict(model=model,domain=domain,condition=condition,totals=totals,paired_changes=intervals,
                    mean_changed_fraction=float(np.mean([r['changed_fraction'] for r in selected])),mean_abs_change=float(np.mean([r['mean_abs_change'] for r in selected]))))
    save(OUT/'appearance_summary.json',summaries)
    print('APPEARANCE COMPLETE',flush=True)


def main():
    # Mathematical edge cases: competing edges, unmatched dummies, exact threshold, empties.
    assert len(pair(np.array([[.9,.6],[.8,.1]])))==2
    assert pair(np.empty((2,0)))==[] and pair(np.empty((0,2)))==[]
    assert pair(np.array([[.5,.49]]))==[(0,0)]
    assert pair(np.array([[.9,.8],[.8,.6]]))==[(0,1),(1,0)]
    for model,path in WEIGHTS.items():assert sha(path)==HASHES[model]
    paths=[Path(s) for s in (ROOT/'datasets/waste11_mixed_ft_20260904_v1/val.txt').read_text().splitlines() if s.strip()]
    paths=sorted(paths,key=lambda p:('public' if 'public_nocdw' in str(p) else 'lab',p.name))
    inventory=[]
    for path in paths:
        assert path.parent.name=='val'
        label=path.parent.parent.parent/'labels/val'/f'{path.stem}.txt'
        inventory.append(dict(image=str(path),label=str(label),domain='public' if 'public_nocdw' in str(path) else 'lab',
            image_sha256=sha(path),label_sha256=sha(label)))
    assert len(paths)==72 and sum(r['domain']=='public' for r in inventory)==36
    assert len({r['image_sha256'] for r in inventory})==72
    OUT.mkdir(exist_ok=False)
    protocol=dict(created_utc=datetime.now(timezone.utc).isoformat(),weights={m:dict(path=str(p),sha256=HASHES[m]) for m,p in WEIGHTS.items()},
        inventory=inventory,conditions=CONDITIONS,prediction=dict(imgsz=640,batch=1,device=0,half=False,conf_pool=.05,conf_analysis=.1,nms_iou=.7,max_det=300),
        matching='Primary: max cardinality then max total IoU; common-object identities determined by BOX IoU>=.5, not mask quality or class. Legacy matching sensitivity for part1.',
        budget='K=5,10,15,20; cap uses min(K,n_model); equal uses min(K,n_C0,n_M) per image. Conditional on saved conf>=.05 post-NMS pool.',
        appearance='Deterministic uint8 sRGB multiplication, not physical relighting. Same image/GT; background union dilation7, distance ramp12px; no contrast change, no copy paste; foreground exact for background-only.',
        inference_count=72*len(CONDITIONS)*2,bootstrap='2000 paired image-cluster draws seed20260905, percentile95; exploratory marginal intervals, no multiplicity correction or session/seed inference.',
        endpoints='Part1 primary equalK10 mask75 recall; common-object mask IoU secondary conditional survivor analysis. Part2 paired box50/mask50/mask75/box-correct changes at conf.1; not native mAP.',
        limits='Existing validation images already selected checkpoints; not external test. All conditions reported, no tuning from results. Global vs background dose differs; do not subtract as additive causal decomposition.')
    save(OUT/'protocol.json',protocol)
    budget_analysis()
    appearance_analysis(inventory)
    for model,path in WEIGHTS.items():assert sha(path)==HASHES[model]
    save(OUT/'completion.json',dict(status='complete',weights_unchanged=True,source_images_labels_unchanged=True))


if __name__=='__main__':main()
