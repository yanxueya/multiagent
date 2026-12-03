"""Summarize user's completed phase-2 codes without modifying either form."""
import csv,json,hashlib
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];PACK=ROOT/'artifacts/public_error_review_pack_20260914'
def main():
    path=PACK/'review_form_phase2.csv'; rows=list(csv.DictReader(path.open(encoding='utf-8-sig')))
    if len(rows)!=60 or any(r['label_judgement'].strip().upper() not in {'D','Y','UNCERTAIN'} for r in rows):raise ValueError('Unexpected or incomplete phase-2 code')
    def eligible(r):return r['localization_valid']=='yes' and r['single_target']=='yes' and r['visually_sufficient']=='yes'
    valid=[r for r in rows if eligible(r)]; result={'interpretation':{'D':'dataset label correct / genuine YOLO class error','Y':'YOLO class correct / dataset label error','UNCERTAIN':'human cannot resolve'},
        'form_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'all60':dict(Counter(r['label_judgement'].upper() for r in rows)),
        'visually_sufficient39':dict(Counter(r['label_judgement'].upper() for r in rows if r['visually_sufficient']=='yes')),
        'eligible38':dict(Counter(r['label_judgement'].upper() for r in valid)),
        'genuine_review_opportunity_ids':[r['review_id'] for r in valid if r['label_judgement'].upper()=='D'],
        'dataset_label_error_ids':[r['review_id'] for r in valid if r['label_judgement'].upper()=='Y'],
        'uncertain_ids':[r['review_id'] for r in valid if r['label_judgement'].upper()=='UNCERTAIN'],
        'warning':'error-enriched sample; proportions are not estimates of whole-dataset label-error prevalence'}
    (PACK/'phase2_summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
