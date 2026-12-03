"""Offline diagnosis only: never alter runtime, predictions or acceptance caches."""
from pathlib import Path
import json,sys,hashlib
from collections import Counter
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from wastekg.paper.whole_target_ablation import parse_json_content
from wastekg.llm.pure_qwen_prompt import CATEGORY_REFERENCE
BASE=ROOT/'artifacts/whole_target_v3_same_images_20261016'
OUT=ROOT/'artifacts/aei_full_review_20261017';OUT.mkdir(exist_ok=True)
load=lambda p:json.loads(p.read_text(encoding='utf-8'))
result=load(BASE/'result.json');manifest=load(BASE/'manifest.json')
rows=[]
for c in result['candidates']:
    if not (.4<=c['confidence']<.8):continue
    rec=load(BASE/'responses_qwen'/f'{c["id"]}.json')
    top=None
    try:
        choice=rec['raw']['choices'][0]
        if choice['finish_reason']=='stop':
            parsed=parse_json_content(choice['message']['content'])
            v=parsed.get('top_1_class')
            if isinstance(v,str) and v in set(CATEGORY_REFERENCE)|{'unknown'}:top=v
    except (ValueError,TypeError,KeyError,IndexError):pass
    rows.append({'id':c['id'],'strict_accepted':c['accepted'],'correct':c['correct'],'localized':c['localized'],'state':rec['state'],
                 'top1':top,'yolo':c['yolo_class'],'diagnostic_accepted':top==c['yolo_class'] if top else False})
def counts(key):
    return {'a':sum(r[key] and r['correct'] for r in rows),'b':sum(r[key] and not r['correct'] for r in rows),
            'c':sum(not r[key] and r['correct'] for r in rows),'d':sum(not r[key] and not r['correct'] for r in rows)}
changed=[r for r in rows if r['strict_accepted']!=r['diagnostic_accepted']]
obj={'type':'posthoc_schema_sensitivity_not_primary_result','N':len(rows),'strict':counts('strict_accepted'),
 'top1_only_diagnostic':counts('diagnostic_accepted'),'changed':changed,'changes':len(changed),
 'raw_top1_available_in_failed':sum(r['state']!='completed' and r['top1'] is not None for r in rows),
 'new_api_calls':0,'source_sha256':hashlib.sha256((BASE/'result.json').read_bytes()).hexdigest()}
(OUT/'schema_sensitivity.json').write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in obj.items() if k!='changed'},ensure_ascii=False,indent=2))
