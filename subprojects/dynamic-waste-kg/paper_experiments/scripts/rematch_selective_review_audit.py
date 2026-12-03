"""Offline accepted-set matching; preserves original candidate-level labels."""
from audit_selective_review_cases import BASE, OUT, read
from PIL import Image, ImageDraw
import numpy as np
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES

def main():
    summary=read(BASE/'summary.json'); manifest=read(BASE/'manifest.json')
    policies={'YOLO_conf030':lambda r:r['confidence']>=.3,
              'YOLO_conf085':lambda r:r['confidence']>=.85,
              'all_review':lambda r:r['agreement'],
              'selective_030_085':lambda r:r['confidence']>=.85 or (.3<=r['confidence']<.85 and r['agreement'])}
    for entry in summary['same_coverage_diagnostic']:
        policies[entry['name']]=lambda r,t=entry['posthoc_cutoff']:r['confidence']>=t
    results={k:[] for k in policies}
    for im in manifest['images']:
        with Image.open(im['path']) as pic: w,h=pic.size
        def mask(poly):
            canvas=Image.new('1',(640,640)); ImageDraw.Draw(canvas).polygon(poly,fill=1)
            return np.asarray(canvas,dtype=bool)
        gt=[]
        for line in __import__('pathlib').Path(im['label_path']).read_text().splitlines():
            v=list(map(float,line.split()))
            gt.append((KNOWN_VISUAL_CLASSES[int(v[0])],mask([(x*640,y*640) for x,y in zip(v[1::2],v[2::2])])))
        preds=read(BASE/(im['id']+'_candidates.json'))
        rows=[r for r in summary['items'] if r['image_id']==im['id']]
        edges=[]
        for r in rows:
            pred=preds[int(r['id'].split('_d')[1])-1]
            pm=mask([(x/w*640,y/h*640) for x,y in pred['mask_polygon']])
            for j,(_,gm) in enumerate(gt):
                union=np.logical_or(pm,gm).sum()
                iou=float(np.logical_and(pm,gm).sum()/union) if union else 0
                if iou>=.5: edges.append((iou,r['id'],j))
        for name,accept in policies.items():
            chosen={r['id']:r for r in rows if accept(r)}; matched={}; used=set()
            for iou,rid,j in sorted(edges,reverse=True):
                if rid in chosen and rid not in matched and j not in used:
                    matched[rid]=(j,iou); used.add(j)
            for rid,r in chosen.items():
                pair=matched.get(rid)
                results[name].append({'id':rid,'matched_gt':pair[0]+1 if pair else None,
                    'iou':pair[1] if pair else None,'correct':bool(pair and gt[pair[0]][0]==r['yolo_class'])})
    import json
    counts={k:{'accepted':len(v),'correct':sum(r['correct'] for r in v),
                   'wrong':sum(not r['correct'] for r in v),'unmatched':sum(r['matched_gt'] is None for r in v)} for k,v in results.items()}
    OUT.mkdir(exist_ok=True)
    (OUT/'accepted_set_rematch.json').write_text(json.dumps({'method':'class-blind descending IoU greedy per accepted set, mask raster 640, IoU>=0.5; not COCO AP','counts':counts,'items':results},indent=2),encoding='utf-8')
    print(json.dumps(counts,indent=2))

if __name__=='__main__': main()
