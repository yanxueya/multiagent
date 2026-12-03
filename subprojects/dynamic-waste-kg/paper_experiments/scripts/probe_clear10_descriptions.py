"""Run the fixed clear-target ten-image semantic-description comparison."""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
spec=importlib.util.spec_from_file_location('semantic_probe',Path(__file__).with_name('probe_semantic_review.py'))
probe=importlib.util.module_from_spec(spec); spec.loader.exec_module(probe)

SOURCE=ROOT/'artifacts/clear_semantic_probe10_v2_20260911/selection_manifest.json'
DOC=ROOT/'paper_experiments/docs/visual_descriptions_review_v1_20260911_zh.md'
OUT=ROOT/'artifacts/clear10_description_compare_20260911'


def prepare():
    if OUT.exists(): raise FileExistsError(f'Refusing overwrite: {OUT}')
    OUT.mkdir(parents=True)
    source=json.loads(SOURCE.read_text(encoding='utf-8'))
    match=re.search(r'```json\s*(\{.*?\})\s*```',DOC.read_text(encoding='utf-8'),re.S)
    if not match: raise ValueError('Description JSON not found')
    descriptions=json.loads(match.group(1))
    items=[]
    for src in source['items']:
        if probe.sha(src['image_path'])!=src['image_sha256'] or probe.sha(src['label_path'])!=src['label_sha256']:
            raise ValueError('Source or label changed')
        if [probe.sha(p) for p in src['paths']]!=src['hashes']: raise ValueError('Prepared images changed')
        items.append({'id':src['id'],'paths':src['paths'],'hashes':src['hashes'],
                      'yolo_class':src['yolo_class'],'confidence':src['confidence'],
                      'gt':src['gt']['class'],'domain':src['domain'],
                      'bbox_width_px':src['bbox_width_px'],'bbox_height_px':src['bbox_height_px'],
                      'bbox_area_ratio':src['bbox_area_ratio'],'edge_margin_ratio':src['edge_margin_ratio']})
    intro=('Image 1 is the full scene; the magenta outline marks the target. '
           'Image 2 is an unmarked expanded crop of that same target. '
           'Judge only that target. Category reference:\n')
    prompts={
      'names':{'system':probe.SYSTEM,'user':intro+json.dumps({k:[] for k in descriptions})},
      'reviewed':{'system':probe.SYSTEM,'user':intro+json.dumps(descriptions)},
    }
    probe.write(OUT/'manifest.json',{
      'status':'development_diagnostic_not_unseen_test',
      'source_manifest':str(SOURCE.resolve()),'source_manifest_sha256':probe.sha(SOURCE),
      'description_document':str(DOC.resolve()),'description_sha256':probe.sha(DOC),
      'selection_is_gt_balanced':True,'items':items,'prompts':prompts})
    print('Prepared',len(items),'targets and',len(prompts),'variants')


def summarize():
    manifest=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))
    rows=[]; groups=[]
    for provider in ('glm','qwen'):
      for variant in manifest['prompts']:
        subset=[]
        for item in manifest['items']:
          path=OUT/provider/variant/(item['id']+'.json')
          record=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {'state':'missing'}
          result=record.get('result',{})
          row={'provider':provider,'variant':variant,'id':item['id'],'gt':item['gt'],
               'yolo':item['yolo_class'],'yolo_correct':item['yolo_class']==item['gt'],
               'confidence':item['confidence'],'state':record['state'],'vlm':result.get('top_1_class'),
               'decision':result.get('decision'),'review':record.get('review'),
               'tokens':record.get('raw',{}).get('usage',{}).get('total_tokens',0)}
          rows.append(row); subset.append(row)
        done=[r for r in subset if r['state']=='completed']
        groups.append({'provider':provider,'variant':variant,'completed':len(done),
          'vlm_top1_correct':sum(r['vlm']==r['gt'] and r['decision']=='supported' for r in done),
          'retained_correct':sum(r['review']=='agree' and r['yolo_correct'] for r in done),
          'correct_sent_review':sum(r['review']!='agree' and r['yolo_correct'] for r in done),
          'wrong_intercepted':sum(r['review']!='agree' and not r['yolo_correct'] for r in done),
          'wrong_accepted':sum(r['review']=='agree' and not r['yolo_correct'] for r in done),
          'tokens':sum(r['tokens'] for r in done)})
    probe.write(OUT/'summary.json',{'groups':groups,'rows':rows})
    print(json.dumps({'groups':groups,'rows':rows},ensure_ascii=False,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('mode',choices=['prepare','run','summarize']); p.add_argument('--allow-api',action='store_true'); a=p.parse_args()
    if a.mode=='prepare': prepare()
    elif a.mode=='summarize': summarize()
    elif not a.allow_api: p.error('--allow-api required')
    else:
      probe.OUT=OUT; probe.run(['glm','qwen'])
