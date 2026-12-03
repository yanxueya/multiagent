"""Reproduce review-policy edge cases without API calls or model inference."""
import sys,json
from pathlib import Path
from collections import Counter
KG=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(KG))
from wastekg.paper.e2_batch import summarize_review_rows
from wastekg.perception.pipeline import get_visual_prototype
from wastekg.perception.routing import PerceptionPolicy
from wastekg.perception.adjudication import judge_evidence_support
from wastekg.perception.decision import apply_two_tier_decision

def main():
    policy=PerceptionPolicy()
    cases={}
    for name,attrs,rel in [
        ('single_gray_attribute',{'dominant_color':'gray'},{'dominant_color':'high'}),
        ('single_gray_missing_reliability',{'dominant_color':'gray'},{}),
        ('single_gray_invalid_reliability',{'dominant_color':'gray'},{'dominant_color':'typo'}),
        ('single_brown_attribute',{'dominant_color':'brown'},{'dominant_color':'high'}),
    ]:
        judgment=judge_evidence_support(attrs,get_visual_prototype('concrete'),.5,evidence_reliability=rel)
        status,human=apply_two_tier_decision(judgment.judgment,judgment.consistency,policy)
        cases[name]={'judgment':judgment.judgment,'status':status,'need_human_review':human,
                     'vic':judgment.consistency.visual_consistency_score,'reason':judgment.reason}
    vocabulary=summarize_review_rows([{'review_decision':d} for d in ['support','conflict','review_required','not_checked']])
    result=json.loads((KG/'artifacts/lab_background_size640_20260904/results.json').read_text())
    from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES
    counts=Counter()
    for record in result['records']:
        for cls,conf in zip(record['pred_classes'],record['confidence']):
            if conf < .1: continue
            name=KNOWN_VISUAL_CLASSES[cls]
            route=('human_without_vlm' if policy.requires_low_confidence_review(name,conf) else
                   'vlm_review' if policy.needs_review(name,conf) else 'direct_accept')
            counts[route]+=1
    output={'synthetic_cases':cases,'current_decision_vocabulary_in_old_aggregator':vocabulary,
            'model_b_640_conf010_default_routing':dict(counts),
            'scope':'Offline synthetic checks and routing only; no VLM calls. Cases expose behavior, not measured real-world VLM errors.'}
    (KG/'artifacts/lab_background_size_comparison_20260904/vlm_offline_audit.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(output,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
