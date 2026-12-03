"""Unblind the frozen final audit only after all human labels are complete."""
from __future__ import annotations
import csv, json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'artifacts/medium_confidence_final_blind76_20260915'
CLASSES={'concrete','brick','tile','wood','gypsum_board','foam','metal','soft_plastic','hard_plastic','paperboard','glass','unknown'}
LABEL_MAP={'混凝土':'concrete','砖块':'brick','砖':'brick','瓷砖':'tile','木头':'wood','木板':'wood','石膏板':'gypsum_board','泡沫':'foam','金属':'metal','软塑料':'soft_plastic','硬塑料':'hard_plastic','纸板':'paperboard','玻璃':'glass'}

def load(path): return json.loads(path.read_text(encoding='utf-8'))

def main():
    with (BASE/'review_form.csv').open(encoding='utf-8-sig') as f: reviews={r['review_id']:r for r in csv.DictReader(f)}
    missing=[]
    for rid,r in reviews.items():
        raw=r['human_class'].strip(); r['normalized_human_class']=LABEL_MAP.get(raw,raw)
        flags=all(r[k].strip().upper() in {'Y','N'} for k in ['localization_valid','single_target','visually_sufficient'])
        eligible_flags=flags and all(r[k].strip().upper()=='Y' for k in ['localization_valid','single_target','visually_sufficient'])
        if not flags or (eligible_flags and r['normalized_human_class'] not in CLASSES): missing.append(rid)
    if missing: raise ValueError('Complete Y/N and human_class fields before unblinding: '+','.join(missing))
    answers={r['review_id']:r for r in load(BASE/'answer_key.json')}; rows=[]
    for rid,r in reviews.items():
        a=answers[rid]; response=load(BASE/'responses_qwen'/(rid+'.json'))
        if response['state']!='completed': raise ValueError('Incomplete Qwen response: '+rid)
        human=r['normalized_human_class']; v=response['result']; eligible=all(r[k].strip().upper()=='Y' for k in ['localization_valid','single_target','visually_sufficient']) and human!='unknown'
        final=v['top_1_class'] if v['decision']=='supported' and v['top_1_class']!='unknown' else a['yolo_class']
        rows.append({'review_id':rid,'eligible':eligible,'human_class_raw':r['human_class'],'human_class':human,'physical_object_group':r['physical_object_group'].strip(),'yolo_class':a['yolo_class'],'yolo_confidence':a['confidence'],'qwen_class':v['top_1_class'],'qwen_decision':v['decision'],'final_class':final,'yolo_correct':a['yolo_class']==human,'qwen_top1_correct':v['top_1_class']==human,'final_correct':final==human})
    used=[r for r in rows if r['eligible']]; n=len(used)
    if not n: raise ValueError('No eligible rows')
    corrected=sum((not r['yolo_correct']) and r['final_correct'] for r in used); damaged=sum(r['yolo_correct'] and not r['final_correct'] for r in used)
    conflicts=[r for r in used if r['qwen_decision']=='supported' and r['qwen_class']!=r['yolo_class']]; wrong=sum(not r['yolo_correct'] for r in used)
    summary={'status':'final frozen blind audit unblinded','eligible_n':n,'excluded_n':len(rows)-n,'yolo_correct':sum(r['yolo_correct'] for r in used),'yolo_accuracy':sum(r['yolo_correct'] for r in used)/n,'qwen_top1_correct':sum(r['qwen_top1_correct'] for r in used),'qwen_top1_accuracy':sum(r['qwen_top1_correct'] for r in used)/n,'policy_correct':sum(r['final_correct'] for r in used),'policy_accuracy':sum(r['final_correct'] for r in used)/n,'corrected':corrected,'damaged':damaged,'net_gain':corrected-damaged,'semantic_conflicts':len(conflicts),'conflict_precision_for_yolo_error':sum(not r['yolo_correct'] for r in conflicts)/len(conflicts) if conflicts else None,'conflict_recall_of_yolo_errors':sum((not r['yolo_correct']) and r in conflicts for r in used)/wrong if wrong else None}
    (BASE/'final_unblinded_results.json').write_text(json.dumps({'summary':summary,'items':rows},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
