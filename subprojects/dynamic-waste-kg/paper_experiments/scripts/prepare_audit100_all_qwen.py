"""Prepare all 100 audited observations for independent Qwen replay."""
from __future__ import annotations
import json, hashlib, shutil
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
SRC=ROOT/'artifacts/medium_confidence_human_audit100_20260915'
OUT=ROOT/'artifacts/medium_confidence_human_audit100_all_qwen_20260915'
PROMPT=ROOT/'artifacts/actionable_val_medium_vlm_pilot_20260915/tightened_prompt_v2_manifest.json'
CACHE=SRC/'dedup_glm_tightened_v2/responses_qwen'

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    OUT.mkdir(exist_ok=True); (OUT/'responses_qwen').mkdir(exist_ok=True)
    rows=json.loads((SRC/'unblinded_with_repeat_groups.json').read_text(encoding='utf-8'))['items']; prompt=json.loads(PROMPT.read_text(encoding='utf-8'))
    items=[]
    for r in rows:
        rid=r['review_id']; paths=[str(SRC/'pairs'/f'{rid}_full.jpg'),str(SRC/'pairs'/f'{rid}_crop.jpg')]
        items.append({'id':rid,'source':r['source'],'sequence':r['sequence'],'human_class':r['human_class'],'yolo_class':r['yolo_class'],'confidence':r['confidence'],'short_side_at_640':r['short_side_at_640'],'member_ids':[rid],'paths':paths,'hashes':[sha(p) for p in paths]})
        cached=CACHE/(rid+'.json')
        if cached.exists(): shutil.copy2(cached,OUT/'responses_qwen'/cached.name)
    manifest={'status':'frozen all-observation replay','protocol':'all 100 human-audited rows treated independently; no sequence/object deduplication','system':prompt['system'],'user':prompt['user'],'items':items}
    (OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'items':len(items),'cached':len(list((OUT/'responses_qwen').glob('*.json'))),'remaining':len(items)-len(list((OUT/'responses_qwen').glob('*.json')))},ensure_ascii=False))

if __name__=='__main__': main()
