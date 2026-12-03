"""Local single-hypothesis scoring. No API calls, no implicit fusion defaults."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from wastekg.core.signed_visual_prototypes import PROTOTYPES, VERSION
from wastekg.perception.signed_consistency import FIELDS, score_hypothesis, fuse_hypothesis


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--evidence',type=Path,required=True)
    p.add_argument('--category',choices=sorted(PROTOTYPES),required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--confidence',type=float)
    p.add_argument('--alpha',type=float)
    p.add_argument('--threshold',type=float)
    args=p.parse_args()
    data=json.loads(args.evidence.read_text(encoding='utf-8-sig'))
    if data.get('schema_version') != 'signed_attributes_v2':
        p.error('Expected signed_attributes_v2; old responses require explicit migration')
    evidence=data['visual_attributes']
    if set(evidence) != set(FIELDS):
        p.error('Expected exactly the five defined visual attributes')
    if data['target_status'] not in ('clear','ambiguous','unobservable'):
        p.error('Invalid target status')
    if data['target_status'] != 'clear' and any(v[1] != 0 for v in evidence.values()):
        p.error('Unclear target must have unknown attributes')
    result=score_hypothesis(args.category,evidence,PROTOTYPES[args.category])
    output={'knowledge_version':VERSION,'consistency':asdict(result)}
    values=(args.confidence,args.alpha,args.threshold)
    if any(v is not None for v in values):
        if any(v is None for v in values):
            p.error('Fusion requires confidence, alpha and threshold together')
        output['fusion']=fuse_hypothesis(args.confidence,result,alpha=args.alpha,threshold=args.threshold)
    else:
        output['fusion']={'decision':'review_required','reason':'fusion_parameters_not_set'}
    if args.output.exists():
        p.error('Output exists; select a new path')
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(output,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
