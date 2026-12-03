"""Unweighted complete-val sweep, human overrides plus original polygon labels.

Prepare and run are separate to make API volume reviewable. Test split is never read.
"""
import argparse
import csv
import hashlib
import importlib.util
import json
import math
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import sys
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.perception.pure_qwen_verifier import Thresholds, decide, validate_response
from wastekg.llm.attribute_reviewer import pilot_config

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj

old = module('threshold_helpers', ROOT/'paper_experiments/scripts/finalize_three_threshold_evidence.py')
transport = module('gap_transport', ROOT/'paper_experiments/scripts/build_and_run_qwen_threshold_gaps.py')
entry = module('pure_entry', ROOT/'scripts/llm/run_pure_qwen_verifier.py')
CACHE = ROOT/'artifacts/current_c_lowconf_fullval_max300_20260916/cache.json'
DATA = ROOT/'datasets/waste11_public_actionable_seqsplit_20260914_v1'
OUT = ROOT/'artifacts/val_pure_qwen_unweighted_20260916_v2'
MED = ROOT/'artifacts/medium_confidence_full268_pipeline_20260915'
GAP = ROOT/'artifacts/qwen_threshold_gaps_20260916'
HIGH = ROOT/'artifacts/high_confidence_ta_audit100_20260915'
TPS = [.01,.03,.05,.075,.10,.15,.20,.25,.30]
TRS = [.20,.25,.30,.35,.40,.45,.50]
TAS = [.30,.35,.40,.45,.50,.55,.60,.65,.70,.75,.80,.85,.90]

def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def save(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def crop_pair(image, pred, folder, rid):
    with Image.open(image) as im:
        rgb = im.convert('RGB')
    full = rgb.copy()
    pts = [tuple(p) for p in pred['mask_polygon']]
    draw = ImageDraw.Draw(full)
    width = max(2,round(max(rgb.size)/350))
    if len(pts)>=3:
        draw.line(pts+[pts[0]],fill=(255,0,255),width=width)
    else:
        draw.rectangle(pred['bbox_xyxy'],outline=(255,0,255),width=width)
    x1,y1,x2,y2 = pred['bbox_xyxy']; bw=x2-x1; bh=y2-y1
    box=(max(0,math.floor(x1-.3*bw)),max(0,math.floor(y1-.3*bh)),
         min(rgb.width,math.ceil(x2+.3*bw)),min(rgb.height,math.ceil(y2+.3*bh)))
    crop=rgb.crop(box); full.thumbnail((900,700)); crop.thumbnail((900,700))
    paths=[folder/f'{rid}_full.jpg',folder/f'{rid}_crop.jpg']
    full.save(paths[0],quality=93); crop.save(paths[1],quality=93)
    return [str(p) for p in paths]

def prepare():
    if OUT.exists():
        raise FileExistsError(OUT)
    cache=load(CACHE); med=load(MED/'manifest.json'); gaps=load(GAP/'manifest.json')
    assert (med['system'],med['user']) == (gaps['system'],gaps['user'])
    OUT.mkdir(); (OUT/'pairs').mkdir(); (OUT/'responses_qwen').mkdir()
    prior={}
    for base,manifest in [(MED,med),(GAP,gaps)]:
        for item in manifest['items']:
            file=base/'responses_qwen'/(item['id']+'.json')
            if file.exists():
                prior.setdefault(tuple(item['hashes']),[]).append(file)
    med_audits=load(MED/'combined_audit_state.json')
    med_items={x['id']:x for x in med['items']}
    audits=[]
    for audit in med_audits:
        if audit.get('audit_origin')=='remaining92': continue
        audits.append((audit['image'],med_items[audit['id']]['confidence'],
                       med_items[audit['id']]['yolo_class'],audit,'human_medium'))
    with (HIGH/'review_form.csv').open(encoding='utf-8-sig') as f:
        high_reviews={r['review_id']:r for r in csv.DictReader(f)}
    for answer in load(HIGH/'answer_key.json'):
        audit=high_reviews[answer['review_id']].copy()
        if answer['review_id'] in old.ORIGINAL_HARD:
            audit['human_class']='hard_plastic'
            audit['label_convention']='user_confirmed_original_hard_plastic'
        audits.append((answer['image'],answer['confidence'],answer['yolo_class'],audit,'human_high'))
    items=[]; images=[]; audit_matches=0; reused=0; gt_conflicts=[]
    manifest={'system':med['system'],'user':med['user'],'items':items,'source_cache_sha256':sha(CACHE),
              'split':'val','grid':{'tp':TPS,'tr':TRS,'ta':TAS},'weighting':'none'}
    names=list(old.CN[x] for x in ['concrete','brick','tile','wood','gypsum_board','foam','metal','soft_plastic','hard_plastic','paperboard','glass'])
    for image_index,record in enumerate(cache['records']):
        path=DATA/'images/val'/record['image']
        label=DATA/'labels/val'/(path.stem+'.txt')
        assert sha(label)==record['label_sha256'], 'Label drift'
        h,w=record['shape']
        flags=old.actionable_gt_flags(label.read_text().splitlines(),w,h)
        gt_ids=[g for g,flag in enumerate(flags) if flag]
        matrix=np.asarray(record['mask_iou'],float)[np.asarray(flags,bool),:]
        pairs=old.matching(matrix) if record['predictions'] else []
        owner={p:g for g,p in pairs}
        gt_classes=[names[record['gt_classes'][g]] for g in gt_ids]
        revisions={}
        local=[]
        for p,pred in enumerate(record['predictions']):
            rid=f'V{image_index+1:04d}_{p+1:03d}'
            candidates=[a for a in audits if a[0]==record['image'] and a[2]==pred['class'] and abs(a[1]-pred['confidence'])<1e-6]
            audit=candidates[0][3] if candidates else None
            if len(candidates)>1:
                signatures={(old.CN.get(a[3]['human_class'].strip(),'unknown'),
                    *(a[3].get(k,'').strip().upper() for k in ['localization_valid','single_target','visually_sufficient'])) for a in candidates}
                if len(signatures)>1:
                    audit={'human_class':'unknown','localization_valid':'Y','single_target':'Y',
                           'visually_sufficient':'Y','notes':'conflicting human audits; unresolved',
                           'source_audits':[a[3] for a in candidates]}
            human=old.CN.get(audit['human_class'].strip()) if audit else None
            invalid=bool(audit and any(audit.get(k,'').strip().upper()=='N' for k in ['localization_valid','single_target','visually_sufficient']))
            unknown=bool(audit and not invalid and human not in names)
            if audit:
                audit_matches+=len(candidates)
                if not invalid and not unknown and p in owner:
                    revisions.setdefault(owner[p],set()).add(human)
            item={'id':rid,'image':record['image'],'candidate_index':p,'image_index':image_index,
                  'yolo_class':pred['class'],'confidence':pred['confidence'],'bbox_xyxy':pred['bbox_xyxy'],
                  'short_side_at_640':pred['short_side_at_640'],'gt_index':owner.get(p),
                  'human':human,'human_invalid':invalid,'human_unresolved':unknown,
                  'truth_source':candidates[0][4] if audit else 'original_label',
                  'human_audit':audit,'paths':[],'hashes':[]}
            if .20<=pred['confidence']<.90:
                item['paths']=crop_pair(path,pred,OUT/'pairs',rid)
                item['hashes']=[sha(x) for x in item['paths']]
                payload=entry.payload_for(manifest,item,'qwen3.8-max')
                hashes={entry.request_hash(payload),entry.request_hash(entry.payload_for(manifest,item,'qwen3.8-max','image/png'))}
                for source in prior.get(tuple(item['hashes']),[]):
                    response=load(source)
                    if response.get('state')=='completed' and response.get('model')=='qwen3.8-max' and response.get('request_sha256') in hashes:
                        try: validate_response(response['result'])
                        except (ValueError,TypeError): continue
                        response.update(id=rid,provenance={'source':str(source),'sha256':sha(source)})
                        save(OUT/'responses_qwen'/(rid+'.json'),response); reused+=1; break
            items.append(item); local.append(rid)
        for g,values in revisions.items():
            if len(values)==1: gt_classes[g]=next(iter(values))
            else: gt_conflicts.append({'image':record['image'],'gt_index':g,'human_classes':sorted(values)})
        images.append({'image':record['image'],'gt_classes':gt_classes,'gt_ids':gt_ids,'items':local,
                       'image_sha256':sha(path),'label_sha256':sha(label)})
    if audit_matches != len(audits):
        raise ValueError(f'Human audit join mismatch: {audit_matches}/{len(audits)}')
    manifest['images']=images
    manifest['human_gt_conflicts']=gt_conflicts
    save(OUT/'manifest.json',manifest)
    needed=sum(bool(x['paths']) for x in items)
    summary={'images':len(images),'candidates':len(items),'human_audits':audit_matches,
             'qwen_required_union':needed,'reused':reused,'missing':needed-reused,'gt_conflicts':gt_conflicts}
    save(OUT/'preparation.json',summary); print(json.dumps(summary,ensure_ascii=False))

def run():
    manifest=load(OUT/'manifest.json'); config=pilot_config('qwen')
    transport.BASE=OUT
    pending=[x for x in manifest['items'] if x['paths'] and not (OUT/'responses_qwen'/(x['id']+'.json')).exists()]
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures=[pool.submit(transport.run_one,x,manifest,config) for x in pending]
        for n,f in enumerate(as_completed(futures),1):
            print(n,len(futures),*f.result(),flush=True)

def report():
    manifest=load(OUT/'manifest.json'); cache=load(CACHE)
    assert sha(CACHE)==manifest['source_cache_sha256']
    if manifest['human_gt_conflicts']: raise ValueError('Resolve conflicting human GT revisions first')
    items={x['id']:x for x in manifest['items']}; responses={}
    for x in items.values():
        if not x['paths']: continue
        path=OUT/'responses_qwen'/(x['id']+'.json')
        if not path.exists(): raise ValueError('Unexecuted request: '+x['id'])
        rec=load(path)
        try: responses[x['id']]=validate_response(rec['result']) if rec['state']=='completed' else None
        except (ValueError,KeyError,TypeError): responses[x['id']]=None
    total_gt=sum(len(im['gt_classes']) for im in manifest['images'])
    tp_scan=[]
    for tp in TPS:
        matched=retained=0
        for record,im in zip(cache['records'],manifest['images']):
            ids=[i for i,p in enumerate(record['predictions']) if p['confidence']>=tp]
            m=np.asarray(record['mask_iou'],float)[im['gt_ids'],:][:,ids]
            matched+=len(old.matching(m)) if ids else 0; retained+=len(ids)
        tp_scan.append({'tp':tp,'retained':retained,'matched':matched,'recall':matched/total_gt})
    results=[]
    def correctness(x):
        if x['human_invalid'] or x['human_unresolved'] or x['gt_index'] is None:
            return False
        return x['yolo_class']==manifest['images'][x['image_index']]['gt_classes'][x['gt_index']]

    for tr in TRS:
        feasible_tp=[r for r in tp_scan if r['tp']<tr and r['recall']>=tp_scan[0]['recall']-.01]
        if not feasible_tp: continue
        tp=max(feasible_tp,key=lambda r:r['tp'])['tp']
        for ta in TAS:
            if ta<=tr: continue
            thresholds=Thresholds(tp,tr,ta)
            accepted=correct=unresolved=calls=review=0
            source_counts={}
            for x in items.values():
                verdict=decide(x['yolo_class'],x['confidence'],thresholds,responses.get(x['id']))
                calls+=verdict['vlm_required']; review+=verdict['status']=='review_required'
                if verdict['status']!='accepted': continue
                accepted+=1
                source_counts[x['truth_source']]=source_counts.get(x['truth_source'],0)+1
                if x['human_invalid']: continue
                if x['human_unresolved']:
                    unresolved+=1; continue
                g=x['gt_index']
                if g is not None:
                    im=manifest['images'][x['image_index']]
                    correct+=x['yolo_class']==im['gt_classes'][g]
            results.append({'tp':tp,'tr':tr,'ta':ta,'accepted':accepted,'correct':correct,
                'precision_lower':correct/accepted if accepted else None,
                'precision_upper':(correct+unresolved)/accepted if accepted else None,
                'unresolved_accepted':unresolved,'correct_recall':correct/total_gt,
                'vlm_calls':calls,'review_required':review,'accepted_by_truth_source':source_counts})
    feasible=[r for r in results if r['accepted'] and r['precision_lower']>=.95]
    selected=sorted(feasible,key=lambda r:(-r['correct'],r['vlm_calls'],r['review_required']))[:1]
    ordered=sorted(items.values(),key=lambda x:(-x['confidence'],x['id']))
    for row in results:
        baseline=ordered[:row['accepted']]
        row['yolo_same_count_correct']=sum(correctness(x) for x in baseline)
        row['gain_correct_vs_same_count_yolo']=row['correct']-row['yolo_same_count_correct']
    direct=[]
    semantic_cutoffs=[]
    for cutoff in [*TAS,.95]:
        accepted=[x for x in ordered if x['confidence']>=cutoff]
        n=len(accepted); k=sum(correctness(x) for x in accepted)
        direct.append({'threshold':cutoff,'accepted':n,'correct':k,'precision_lower':k/n if n else None,
                       'correct_recall':k/total_gt})
        localized=[x for x in accepted if x['gt_index'] is not None and not x['human_invalid']
                   and not x['human_unresolved']]
        class_correct=sum(correctness(x) for x in localized)
        semantic_cutoffs.append({'threshold':cutoff,'localized':len(localized),
            'class_correct':class_correct,
            'semantic_accuracy_given_localized':class_correct/len(localized) if localized else None,
            'localization_yield':len(localized)/n if n else None})
    upper_bounds=[]
    for cutoff in [*TAS,.95]:
        forced=[x for x in ordered if x['confidence']>=cutoff]
        k=sum(correctness(x) for x in forced)
        unknown=sum(x['human_unresolved'] for x in forced)
        errors=len(forced)-k-unknown
        # Even granting every unresolved item correctness and a perfect VLM,
        # fixed direct-accept failures remain in the denominator. Each GT can
        # contribute at most one correct accepted detection.
        ceiling=total_gt/(total_gt+errors)
        upper_bounds.append({'ta':cutoff,'direct_accepted':len(forced),'direct_correct':k,
            'direct_unresolved':unknown,'unavoidable_known_failures':errors,
            'optimistic_precision_upper':ceiling,'can_reach_95pct':ceiling>=.95})
    original_train=ROOT/'datasets/waste11_public_nocdw_20260904_v1/images/train'
    lineage=[]
    for im in manifest['images']:
        historical=original_train/im['image']
        if historical.exists() and sha(historical)==im['image_sha256']:
            lineage.append(im['image'])
    for row in results:
        assert 0<=row['correct']<=min(row['accepted'],total_gt)
        assert row['accepted']+row['review_required']<=len(items)
    recommended=next(r.copy() for r in results if r['tr']==.20 and r['ta']==.80)
    recommended['tp']=.10
    recommended['review_required']+=sum(.10<=x['confidence']<.15 for x in items.values())
    recommended['candidate_recall']=next(r['recall'] for r in tp_scan if r['tp']==.10)
    recommended['selection_basis']={
        'tp':'highest scanned threshold within 0.2 percentage points of recall at 0.01',
        'tr':'below 0.20 localization yield is too low for semantic auto-confirmation',
        'ta':'0.80 is the diminishing-return point of semantic accuracy conditional on valid localization'}
    result={'split':'val','images':len(manifest['images']),'actionable_gt':total_gt,'candidate_count':len(items),
        'truth':'human first; original GT otherwise; fixed class-agnostic one-to-one mask matching at cache floor',
        'weighting':'none','grid':manifest['grid'],'tp_scan':tp_scan,'combinations':results,'yolo_only':direct,
        'semantic_cutoffs':semantic_cutoffs,'development_operating_point':recommended,
        'manifest_sha256':sha(OUT/'manifest.json'),
        'truth_counts':{source:sum(x['truth_source']==source for x in items.values())
                        for source in ['original_label','human_medium','human_high']},
        'response_hashes':{x['id']:sha(OUT/'responses_qwen'/(x['id']+'.json')) for x in items.values() if x['paths']},
        'optimistic_precision_bounds':upper_bounds,
        'val_images_identical_to_original_training':lineage,
        'selected':selected[0] if selected else None,'target_precision':.95,
        'status':'selected_within_grid' if selected else 'no_feasible_combination_at_95pct_end_to_end_precision',
        'failed_or_invalid_qwen':sum(v is None for v in responses.values()),
        'limitations':['Not independent testing. Existing label errors remain.',
            'Unmatched manually classifiable candidates are not counted as localization-correct.',
            'Fixed matching prevents duplicate GT counting; no reassignment after rejection.',
            'No inference about Ta outside 0.30-0.90; no guarantee for other VLM versions.',
            'Data repartition does not establish independence from model-C historical training.']}
    save(OUT/'result.json',result)
    print(json.dumps({k:v for k,v in result.items() if k not in ['combinations','tp_scan','response_hashes','yolo_only','val_images_identical_to_original_training','optimistic_precision_bounds']},ensure_ascii=False,indent=2))
    print('Best observed:',json.dumps(sorted(results,key=lambda r:-(r['precision_lower'] or 0))[:3],ensure_ascii=False))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['prepare','run','report'])
    parser.add_argument('--allow-api',action='store_true')
    args=parser.parse_args()
    if args.mode=='run' and not args.allow_api: parser.error('run requires --allow-api')
    {'prepare':prepare,'run':run,'report':report}[args.mode]()
