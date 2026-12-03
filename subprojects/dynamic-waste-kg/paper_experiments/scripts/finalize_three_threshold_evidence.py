"""Summarize current-C Tp and Qwen gap evidence without inventing missing truth."""
from __future__ import annotations
import csv, json
from pathlib import Path
import cv2
import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[2]
CACHE=ROOT/'artifacts/current_c_lowconf_fullval_max300_20260916/cache.json'
GAPS=ROOT/'artifacts/qwen_threshold_gaps_20260916'
HIGH=ROOT/'artifacts/high_confidence_ta_audit100_20260915'
GRID=[.01,.03,.05,.075,.10,.15,.20,.25,.30]
DATA=ROOT/'datasets/waste11_public_actionable_seqsplit_20260914_v1'
CN={x:x for x in ['concrete','brick','tile','wood','gypsum_board','foam','metal','soft_plastic','hard_plastic','paperboard','glass']}
CN.update({'混凝土':'concrete','砖':'brick','砖块':'brick','瓷砖':'tile','木头':'wood','木板':'wood','石膏板':'gypsum_board',
    '泡沫':'foam','金属':'metal','软塑料':'soft_plastic','硬塑料':'hard_plastic','纸板':'paperboard','玻璃':'glass','unknown':'unknown'}
)
ORIGINAL_HARD={'T021','T026','T028','T031','T039','T047','T056','T063','T100'}

def actionable_gt_flags(lines, width, height, threshold=64):
    scale=min(640/width,640/height); flags=[]
    for line in lines:
        values=list(map(float,line.split()))
        points=np.asarray(values[1:],dtype=float).reshape(-1,2)*[width,height]
        flags.append(min(cv2.minAreaRect(points.astype(np.float32))[1])*scale>=threshold)
    return flags

def load(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def matching(matrix,cut=.5):
    owners={}
    def visit(g,seen):
        for p in np.argsort(-matrix[g],kind='stable'):
            p=int(p)
            if matrix[g,p]<cut or p in seen: continue
            seen.add(p)
            if p not in owners or visit(owners[p],seen): owners[p]=g; return True
        return False
    for g in range(len(matrix)): visit(g,set())
    return [(g,p) for p,g in sorted(owners.items())]

def main():
    cache=load(CACHE); tp=[]; original_gt=0; actionable_gt=0
    gt_flags={}
    for r in cache['records']:
        image=DATA/'images/val'/r['image']; width,height=Image.open(image).size
        label=DATA/'labels/val'/(image.stem+'.txt'); lines=label.read_text().splitlines()
        flags=actionable_gt_flags(lines,width,height); gt_flags[r['image']]=flags
        original_gt+=len(flags); actionable_gt+=sum(flags)
    for t in GRID:
        gt=cands=matched=correct=0
        for r in cache['records']:
            ids=[i for i,p in enumerate(r['predictions']) if p['confidence']>=t]
            flags=np.asarray(gt_flags[r['image']],dtype=bool)
            m=np.asarray(r['mask_iou'],dtype=float)[flags,:]
            classes=np.asarray(r['gt_classes'])[flags].tolist()
            pairs=matching(m[:,ids]) if ids else []
            gt+=len(classes); cands+=len(ids); matched+=len(pairs)
            correct+=sum(r['predictions'][ids[p]]['class']==cache_class(cache,classes[g]) for g,p in pairs)
        tp.append({'threshold':t,'gt':gt,'candidates':cands,'matched':matched,'mask_recall':matched/gt,
                   'class_correct_matches':correct,'unmatched':cands-matched})
    floor=tp[0]['mask_recall']; feasible=[r for r in tp if r['mask_recall']>=floor-.01]
    # Tr=.30 remains the lowest admissible review boundary in the frozen grid;
    # preserve strict Tp<Tr rather than returning the mathematically invalid equality.
    tp_selected=max((r for r in feasible if r['threshold'] < .30),key=lambda r:r['threshold'])['threshold']
    manifest=load(GAPS/'manifest.json'); responses={p.stem:load(p) for p in (GAPS/'responses_qwen').glob('*.json')}
    low=[]
    for x in manifest['items']:
        if not x['id'].startswith('L'): continue
        v=responses[x['id']]['result']; ref=None if x['reference_class'] is None else cache_class(cache,x['reference_class'])
        low.append({'id':x['id'],'confidence':x['confidence'],'yolo':x['yolo_class'],'reference':ref,
            'matched':x['best_mask_iou'] is not None and x['best_mask_iou']>=.5,
            'qwen':v['top_1_class'],'decision':v['decision'],'verifier_accept':v['decision']=='supported' and v['top_1_class']==x['yolo_class']})
    with (HIGH/'review_form.csv').open(encoding='utf-8-sig') as f: reviews={r['review_id']:r for r in csv.DictReader(f)}
    high=[]
    for x in manifest['items']:
        if not x['id'].startswith('H'): continue
        tid='T'+x['id'][1:]; rv=reviews[tid]; human='hard_plastic' if tid in ORIGINAL_HARD else CN.get(rv['human_class'].strip())
        eligible=rv['localization_valid'].strip().upper()=='Y' and rv['single_target'].strip().upper()=='Y' and rv['visually_sufficient'].strip().upper()=='Y' and human in set(CN.values())-{'unknown'}
        v=responses[x['id']]['result']; high.append({'id':x['id'],'band':x['band'],'confidence':x['confidence'],'human':human,'eligible':eligible,
            'yolo':x['yolo_class'],'qwen':v['top_1_class'],'decision':v['decision'],'verifier_accept':v['decision']=='supported' and v['top_1_class']==x['yolo_class']})
    def high_summary(ta):
        rows=[r for r in high if r['confidence']>=ta]; elig=[r for r in rows if r['eligible']]
        return {'ta':ta,'sample_total':len(rows),'eligible':len(elig),'yolo_correct':sum(r['yolo']==r['human'] for r in elig),
                'yolo_accuracy':sum(r['yolo']==r['human'] for r in elig)/len(elig) if elig else None,
                'ineligible':len(rows)-len(elig)}
    def routed_high_summary(ta):
        accepted=[r for r in high if r['confidence']>=ta or r['verifier_accept']]
        elig=[r for r in accepted if r['eligible']]
        return {'ta':ta,'accepted':len(accepted),'accepted_eligible':len(elig),
            'accepted_ineligible':len(accepted)-len(elig),
            'correct':sum(r['yolo']==r['human'] for r in elig),
            'eligible_accept_accuracy':sum(r['yolo']==r['human'] for r in elig)/len(elig) if elig else None,
            'qwen_calls':sum(r['confidence']<ta for r in high)}
    output={'status':'evidence complete for predefined samples; final thresholds are engineering freeze, not global optimum',
        'gt_scope':{'all_labels':original_gt,'actionable_labels':actionable_gt,
            'excluded_short_side_at_640_lt_64':original_gt-actionable_gt},
        'tp_rule':'largest grid threshold below frozen Tr=.30 and within 0.01 absolute mask recall of conf=0.01 floor',
        'tp_selected':tp_selected,'tp_scan':tp,'low_gap_qwen':{'n':len(low),'matched':sum(r['matched'] for r in low),
            'verifier_accept':sum(r['verifier_accept'] for r in low),
            'accepted_matched':sum(r['verifier_accept'] and r['matched'] for r in low),
            'accepted_matched_class_correct':sum(r['verifier_accept'] and r['matched'] and r['yolo']==r['reference'] for r in low)},
        'high_qwen':high,'ta_original_label_summary':[high_summary(t) for t in [.80,.85,.90,.95]],
        'high_routed_sample_summary':[routed_high_summary(t) for t in [.80,.85,.90,.95]],
        'recommended_freeze':{'tp':tp_selected,'tr':.30,'ta':.85},
        'basis':{'tr':'lowest boundary supported by complete 0.20-0.30 gap cache plus prior 0.30-0.85 audited cache; verifier-only rule',
                 'ta':'original dataset label convention: 0.85 and 0.90 tied in prior cumulative audit; choose 0.85 for coverage',
                 'warning':'Tr/Ta evidence uses audited/sampled candidates and does not identify a globally optimal full-image pair.'}}
    out=ROOT/'artifacts/three_threshold_final_evidence_20260916'; out.mkdir(exist_ok=True)
    (out/'summary.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:output[k] for k in ['tp_selected','low_gap_qwen','ta_original_label_summary','high_routed_sample_summary','recommended_freeze']},ensure_ascii=False,indent=2))

def cache_class(cache,class_id):
    names=['concrete','brick','tile','wood','gypsum_board','foam','metal','soft_plastic','hard_plastic','paperboard','glass']
    return names[class_id]

if __name__=='__main__': main()
