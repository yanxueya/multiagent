"""Replay all 76 final-audit observations independently through the frozen policy."""
from __future__ import annotations
import csv, json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'artifacts/medium_confidence_final_blind76_20260915'

def main():
    result=json.loads((BASE/'final_unblinded_results.json').read_text(encoding='utf-8'))['items']
    valid=[r for r in result if r['eligible']]
    accepted=[r for r in valid if r['qwen_decision']=='supported']
    semantic_review=[r for r in valid if r['qwen_decision']!='supported']
    quality_review=[r for r in result if not r['eligible']]
    summary={
        'protocol':'independent single-observation replay; no sequence or physical-object deduplication',
        'input_observations':len(result), 'all_are_medium_confidence':True,
        'quality_or_unknown_review':len(quality_review), 'classifiable_observations':len(valid),
        'qwen_supported_auto_accept':len(accepted),
        'auto_accept_coverage_among_classifiable':len(accepted)/len(valid),
        'auto_accept_coverage_among_all_inputs':len(accepted)/len(result),
        'auto_accept_correct':sum(r['final_correct'] for r in accepted),
        'auto_accept_accuracy':sum(r['final_correct'] for r in accepted)/len(accepted),
        'semantic_review_required':len(semantic_review),
        'total_review_or_defer':len(semantic_review)+len(quality_review),
        'total_review_or_defer_rate':(len(semantic_review)+len(quality_review))/len(result),
        'yolo_accuracy_classifiable':sum(r['yolo_correct'] for r in valid)/len(valid),
        'conservative_output_accuracy_classifiable':sum(r['final_correct'] for r in valid)/len(valid),
        'corrected':sum((not r['yolo_correct']) and r['final_correct'] for r in valid),
        'damaged':sum(r['yolo_correct'] and not r['final_correct'] for r in valid),
        'warning':'quality gate uses completed human audit labels in this replay; current runtime has not demonstrated automatic rejection of these unsuitable candidates',
    }
    (BASE/'independent_pipeline_replay.json').write_text(json.dumps({'summary':summary,'auto_accept_ids':[r['review_id'] for r in accepted],'semantic_review_ids':[r['review_id'] for r in semantic_review],'quality_review_ids':[r['review_id'] for r in quality_review]},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
