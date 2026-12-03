"""Re-score cached target-level VLM results after human target adjudication."""
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'artifacts/clear10_description_compare_20260911/summary.json'
ADJ=ROOT/'artifacts/semantic10_target_audit/human_adjudication_20260914.json'
OUT=ROOT/'artifacts/semantic10_target_audit/adjudicated_vlm_summary_20260914.json'

def main():
    source=json.loads(SOURCE.read_text(encoding='utf-8'))
    decisions=json.loads(ADJ.read_text(encoding='utf-8'))['decisions']
    rows=[]
    for row in source['rows']:
        decision=decisions.get(row['id'],{})
        eligible=decision.get('classification_eligible',True)
        gt=decision.get('adjudicated_class',row['gt']) if eligible else None
        yolo_correct=None if not eligible else row['yolo']==gt
        vlm_correct=None if not eligible else row['decision']=='supported' and row['vlm']==gt
        accepted=None if not eligible else row['review']=='agree'
        rows.append({**row,'original_gt':row['gt'],'adjudicated_gt':gt,
                     'classification_eligible':eligible,'adjudication_issue':decision.get('issue'),
                     'yolo_correct_adjudicated':yolo_correct,'vlm_correct_adjudicated':vlm_correct,
                     'system_accepts_yolo':accepted})
    groups=[]
    for provider in ('glm','qwen'):
        for variant in ('names','reviewed'):
            subset=[r for r in rows if r['provider']==provider and r['variant']==variant and r['classification_eligible']]
            correct_yolo=sum(r['yolo_correct_adjudicated'] for r in subset)
            wrong_yolo=len(subset)-correct_yolo
            groups.append({'provider':provider,'variant':variant,'eligible':len(subset),
                           'yolo_correct':correct_yolo,'yolo_wrong':wrong_yolo,
                           'vlm_top1_correct':sum(r['vlm_correct_adjudicated'] for r in subset),
                           'retained_correct':sum(r['system_accepts_yolo'] and r['yolo_correct_adjudicated'] for r in subset),
                           'correct_sent_review':sum(not r['system_accepts_yolo'] and r['yolo_correct_adjudicated'] for r in subset),
                           'wrong_intercepted':sum(not r['system_accepts_yolo'] and not r['yolo_correct_adjudicated'] for r in subset),
                           'wrong_accepted':sum(r['system_accepts_yolo'] and not r['yolo_correct_adjudicated'] for r in subset)})
    result={'scope':'cached responses only; no new API calls; source labels unchanged','adjudication':str(ADJ.resolve()),'groups':groups,'rows':rows}
    OUT.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(groups,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
