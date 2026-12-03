"""Frozen-model diagnostic; no training or threshold selection."""
from pathlib import Path
import sys, json, hashlib, csv, argparse
import numpy as np
import cv2

KG = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KG))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
prepare_ultralytics_runtime(KG)
from ultralytics import YOLO

def matching(matrix, threshold):
    """Maximum-cardinality one-to-one matching, deterministic IoU preference."""
    owners = {}
    def visit(g, seen):
        for p in np.argsort(-matrix[g], kind='stable'):
            p = int(p)
            if matrix[g, p] < threshold or p in seen:
                continue
            seen.add(p)
            if p not in owners or visit(owners[p], seen):
                owners[p] = g
                return True
        return False
    for g in range(len(matrix)):
        visit(g, set())
    return [(g, p) for p, g in sorted(owners.items())]

def raster(poly, shape):
    mask = np.zeros(shape, np.uint8)
    cv2.fillPoly(mask, [np.round(poly).astype(np.int32)], 1)
    return mask.astype(bool)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--imgsz', type=int, default=640)
    parser.add_argument('--min-conf', type=float, default=.05)
    parser.add_argument('--weights', default='artifacts/lab_model_b_test_20260904/frozen_model_b/weights/best.pt')
    parser.add_argument('--out', default='artifacts/lab_background_localization_20260904')
    args = parser.parse_args()
    cutoffs = [c for c in [.25,.10,.05] if c >= args.min_conf]
    if not cutoffs:
        raise ValueError('min-conf must be at most .25')
    out = KG/args.out
    out.mkdir(exist_ok=False)
    data = KG/'datasets/waste11_lab_background_test_20260904'
    weights = KG/args.weights
    model = YOLO(str(weights))
    records, rows = [], []
    for path in sorted((data/'images/test').glob('*.jpg')):
        r = model.predict(str(path), imgsz=args.imgsz, conf=args.min_conf, iou=.7, device=0,
                          batch=1, max_det=300, agnostic_nms=False, verbose=False)[0]
        h, w = r.orig_shape
        label = data/'labels/test'/f'{path.stem}.txt'
        gt, gc, gb = [], [], []
        for line in label.read_text().splitlines():
            a = list(map(float, line.split()))
            poly = np.array(a[1:]).reshape(-1, 2)*[w, h]
            gt.append(raster(poly, (h,w)))
            gc.append(int(a[0]))
            gb.append([*poly.min(axis=0), *poly.max(axis=0)])
        pb = r.boxes.xyxy.cpu().numpy()
        pc = r.boxes.cls.cpu().numpy().astype(int)
        conf = r.boxes.conf.cpu().numpy()
        polys = r.masks.xy if r.masks is not None else []
        pm = [raster(p, (h,w)) for p in polys]
        mi = np.zeros((len(gt),len(pb)))
        bi = np.zeros_like(mi)
        for g, a in enumerate(gb):
            for p, b in enumerate(pb):
                lo = np.maximum(a[:2], b[:2]); hi = np.minimum(a[2:], b[2:])
                inter = np.prod(np.maximum(hi-lo,0))
                bi[g,p] = inter/(np.prod(np.array(a[2:])-a[:2])+np.prod(b[2:]-b[:2])-inter+1e-9)
                inter = np.count_nonzero(gt[g] & pm[p])
                mi[g,p] = inter/(np.count_nonzero(gt[g])+np.count_nonzero(pm[p])-inter+1e-9)
        record = {'file':path.name,'image_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                  'label_sha256':hashlib.sha256(label.read_bytes()).hexdigest(),'shape':[h,w],
                  'gt_classes':gc,'pred_classes':pc.tolist(),'confidence':conf.tolist(),
                  'box_iou':bi.tolist(),'mask_iou':mi.tolist()}
        records.append(record)
        for cutoff in cutoffs:
            ids = np.flatnonzero(conf >= cutoff)
            for kind, matrix in [('box',bi),('mask',mi)]:
                for iou in [.5,.75]:
                    sub = matrix[:,ids]
                    pairs = matching(sub,iou)
                    aware = matching(np.where(np.array(gc)[:,None]==pc[ids][None,:],sub,-1),iou)
                    correct = sum(gc[g]==pc[ids[p]] for g,p in pairs)
                    rows.append({'file':path.name,'confidence':cutoff,'kind':kind,'iou':iou,
                                 'ground_truth':len(gt),'candidates':len(ids),'localized':len(pairs),
                                 'class_aware_matches':len(aware),'correct_class_in_localization_matching':int(correct),
                                 'unmatched_candidates':len(ids)-len(pairs)})
        print(path.name, len(gt), len(pb), flush=True)
    totals=[]
    for cutoff in cutoffs:
        for kind in ['box','mask']:
            for iou in [.5,.75]:
                selected=[r for r in rows if (r['confidence'],r['kind'],r['iou'])==(cutoff,kind,iou)]
                t={'confidence':cutoff,'kind':kind,'iou':iou}
                for k in ['ground_truth','candidates','localized','class_aware_matches','correct_class_in_localization_matching','unmatched_candidates']:
                    t[k]=sum(r[k] for r in selected)
                t['recall']=t['localized']/t['ground_truth']
                t['candidate_precision']=t['localized']/max(t['candidates'],1)
                totals.append(t)
    summary={'weights':str(weights),'weights_sha256':hashlib.sha256(weights.read_bytes()).hexdigest(),
             'image_count':len(records),'imgsz':args.imgsz,'min_conf':args.min_conf,
             'method':'Micro counts; maximum-cardinality one-to-one matching; original-size rounded polygon rasterization; standard class-aware NMS at 0.7; infer once at min_conf then filter; diagnostic thresholds, not selected deployment settings. Mask scores are custom polygon metrics, not Ultralytics mAP.',
             'totals':totals,'records':records}
    (out/'results.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    with (out/'per_image.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    print(json.dumps(totals,indent=2))

if __name__=='__main__':
    # A greedy matcher would miss the second match in this example.
    assert len(matching(np.array([[.9,.6],[.8,.1]]),.5))==2
    assert matching(np.empty((2,0)),.5)==[]
    main()
