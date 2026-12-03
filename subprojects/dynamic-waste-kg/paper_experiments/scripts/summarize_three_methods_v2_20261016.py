"""Presentation regrouping of the same 60 images; no new VLM calls or retuning."""
from pathlib import Path
import csv,json,sys,statistics
import numpy as np

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from wastekg.paper.whole_target_ablation import selective_counts, score_boxes
ART=ROOT/'artifacts/whole_target_v3_same_images_20261016'
OUT=ART/'presentation_v3';OUT.mkdir(exist_ok=True)

def ratio(n,d):return {'numerator':n,'denominator':d,'value':n/d if d else None}

def aggregate(rows):
    z={k:sum(r[k] for r in rows) for k in ('D','G','M','T')}
    return {'images':len(rows),**z,'precision':ratio(z['T'],z['D']),
        'localization_recall':ratio(z['M'],z['G']),'correct_recognition_recall':ratio(z['T'],z['G'])}

def selection(rows):
    result=selective_counts(rows,[r['accepted'] for r in rows]);ordered=sorted(rows,key=lambda r:(-r['confidence'],r['id']))
    k=correct=0
    while correct<result['a'] and k<len(ordered):correct+=int(ordered[k]['correct']);k+=1
    ref=selective_counts(ordered,[i<k for i in range(len(ordered))])
    return {**result,'correct_false_rejection':result['c']/(result['a']+result['c']) if result['a']+result['c'] else None,
            'equal_correct_yolo':ref,'wrong_output_reduction':ref['b']-result['b']}

def main():
    d=json.loads((ART/'result.json').read_text(encoding='utf-8'));assert d['status']=='complete'
    m=json.loads((ART/'manifest.json').read_text(encoding='utf-8'))
    details=json.loads((ART/'visualization_data.json').read_text(encoding='utf-8'))
    standard=[score_boxes(row['gt'],[p for p in row['methods']['M0_Tp'] if p['confidence']>=.25]) for row in details]
    common={'M0_standard025':aggregate(standard)}
    common.update({name:aggregate([r for r in d['per_image'] if r['method']==name]) for name in ('M1_whole_VLM','M2_selective')})
    assert tuple(common['M0_standard025'][k] for k in ('D','G','M','T'))==(1106,1052,962,912)
    auxiliary={name:aggregate([r for r in d['per_image'] if r['method']==name])
               for name in ('M0_Tp','M0_0.40','M0_0.80','M1_coordinate_sensitivity')}
    pools={'full':d['candidates'],'medium':[r for r in d['candidates'] if r['vlm_required']],
           'medium_localized':[r for r in d['candidates'] if r['vlm_required'] and r['localized']]}
    selective={k:selection(v) for k,v in pools.items()}
    standard_fixed=selective_counts(d['candidates'],[r['confidence']>=.25 for r in d['candidates']])
    standard_fixed['correct_false_rejection']=standard_fixed['c']/(standard_fixed['a']+standard_fixed['c'])
    image_ids=sorted({i['image_id'] for i in m['items']});costs={};per_image=[]
    for task in ('whole','target'):
        items=[i for i in m['items'] if i['task']==task]
        records=[json.loads((ART/'responses_qwen'/f'{i["id"]}.json').read_text(encoding='utf-8')) for i in items]
        by_image={iid:[r for i,r in zip(items,records) if i['image_id']==iid] for iid in image_ids}
        known=[r for r in records if isinstance(r.get('raw',{}).get('usage',{}).get('total_tokens'),(int,float))]
        times=[r['seconds'] for r in records];image_times=[sum(r['seconds'] for r in by_image[iid]) for iid in image_ids]
        inp=sum(r['raw']['usage']['prompt_tokens'] for r in known)
        out=sum(r['raw']['usage']['completion_tokens'] for r in known)
        costs[task]={'images':60,'requests':len(items),'requests_per_image':len(items)/60,
            'completed':sum(r['state']=='completed' for r in records),'failed':sum(r['state']!='completed' for r in records),
            'usage_known':len(known),'usage_missing':len(records)-len(known),
            'input_tokens_known':inp,'output_tokens_known':out,'total_tokens_known':inp+out,
            'tokens_per_image_known':(inp+out)/60,'tokens_per_request_known':(inp+out)/len(known),
            'request_seconds_mean':statistics.mean(times),'request_seconds_median':statistics.median(times),
            'request_seconds_p95':float(np.percentile(times,95)),
            'request_seconds_sum':sum(times),'image_api_seconds_mean':statistics.mean(image_times),
            'image_api_seconds_median':statistics.median(image_times),'image_api_seconds_p95':float(np.percentile(image_times,95)),
            'images_without_api':sum(not by_image[iid] for iid in image_ids),
            'max_requests_one_image':max(len(by_image[iid]) for iid in image_ids)}
        for iid in image_ids:
            rs=by_image[iid];usage=[r['raw']['usage'] for r in rs if 'usage' in r.get('raw',{})]
            per_image.append({'image_id':iid,'task':task,'requests':len(rs),'api_seconds_sum':sum(r['seconds'] for r in rs),
                'usage_known':len(usage),'tokens_known':sum(u['total_tokens'] for u in usage)})
    timingfile=ART/'presentation_v2/yolo_local_timing.json'
    standard_timing=ART/'presentation_v2/yolo_standard025_timing.json'
    summary={'presentation':'three methods on all fixed 60 images; descriptive mixed-panel result, not a population estimate',
        'methods':common,'appendix_workpoints':auxiliary,'selection':selective,'standard_yolo_fixed_pool':standard_fixed,'costs':costs,
        'frozen_parameters':{'baseline_yolo_output_conf':.25,'shared_candidate_floor':.02,'tp':.02,'tr':.4,'ta':.8},
        'local_yolo_timing':json.loads(timingfile.read_text(encoding='utf-8')) if timingfile.exists() else None,
        'standard_yolo_timing':json.loads(standard_timing.read_text(encoding='utf-8')),
        'scope_note':'All original images and responses retained. Sources described only in sampling, not outcome strata.',
        'new_api_calls':0,'new_training_runs':0,'per_image_cost':per_image}
    (OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    with (OUT/'per_image_cost.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(per_image[0]));w.writeheader();w.writerows(per_image)
    with (OUT/'three_method_metrics.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['method','images','D','G','M','T','precision','localization_recall','correct_recognition_recall'])
        for k,z in common.items():w.writerow([k,z['images'],z['D'],z['G'],z['M'],z['T'],*[z[x]['value'] for x in ('precision','localization_recall','correct_recognition_recall')]])
    print(json.dumps({k:summary[k] for k in ('methods','selection','standard_yolo_fixed_pool','new_api_calls')},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
