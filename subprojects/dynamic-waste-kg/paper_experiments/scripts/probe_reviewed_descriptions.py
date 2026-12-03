"""Development-only paired check of approved descriptions on other images."""
import argparse
import importlib.util
import json
import math
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from PIL import Image, ImageDraw
from wastekg.paper.attribute_pilot import match_boxes
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES

spec=importlib.util.spec_from_file_location('semantic_probe',Path(__file__).with_name('probe_semantic_review.py'))
probe=importlib.util.module_from_spec(spec); spec.loader.exec_module(probe)
OUT=ROOT/'artifacts/reviewed_descriptions_dev_20260911'
DOC=ROOT/'paper_experiments/docs/visual_descriptions_review_v1_20260911_zh.md'
EXCLUDED={'P05','P09','P11','P12'}

def prepare():
 d=json.loads(probe.SOURCE.read_text(encoding='utf-8'))
 selection_path=ROOT/'artifacts/attribute_pilot_plan_20260909/selection_manifest.json'
 selection=json.loads(selection_path.read_text(encoding='utf-8'))
 meta={r['image_id']:r for r in selection['images']}
 text=DOC.read_text(encoding='utf-8')
 descriptions=json.loads(re.search(r'```json\s*(.*?)```',text,re.S).group(1))
 if list(descriptions)!=KNOWN_VISUAL_CLASSES: raise ValueError('Taxonomy mismatch')
 OUT.mkdir(exist_ok=False)
 items=[]
 for row in d['images']:
  if row['image_id'] in EXCLUDED: continue
  source=meta[row['image_id']]
  for p,h in [(row['path'],row['sha256']),(row['cache'],row['cache_sha256']),(source['label_path'],source['label_sha256'])]:
   if probe.sha(p)!=h: raise ValueError('Changed input')
  records=json.loads(Path(row['cache']).read_text(encoding='utf-8'))
  with Image.open(row['path']) as im: rgb=im.convert('RGB')
  labels=[list(map(float,line.split())) for line in Path(source['label_path']).read_text().splitlines() if line.strip()]
  boxes=[[min(v[1::2])*rgb.width,min(v[2::2])*rgb.height,max(v[1::2])*rgb.width,max(v[2::2])*rgb.height] for v in labels]
  pairs=match_boxes(boxes,[r['bbox_xyxy'] for r in records])
  for gi,pi in sorted(pairs.items()):
   record=records[pi]
   if not .3<=record['yolo_confidence']<.85: continue
   identifier=row['image_id']+'_gt'+str(gi+1); folder=OUT/identifier; folder.mkdir()
   x1,y1,x2,y2=record['bbox_xyxy']; w=x2-x1; h=y2-y1
   box=[max(0,math.floor(x1-.3*w)),max(0,math.floor(y1-.3*h)),min(rgb.width,math.ceil(x2+.3*w)),min(rgb.height,math.ceil(y2+.3*h))]
   crop=rgb.crop(box); crop.thumbnail((1024,1024)); crop.save(folder/'crop.png')
   full=rgb.copy(); draw=ImageDraw.Draw(full); polygon=record.get('mask_polygon')
   if polygon:
    pts=[tuple(p) for p in polygon]; draw.line(pts+[pts[0]],fill=(255,0,255),width=max(2,round(max(rgb.size)/350)))
   else: draw.rectangle((x1,y1,x2,y2),outline=(255,0,255),width=max(2,round(max(rgb.size)/350)))
   full.thumbnail((1600,1600)); full.save(folder/'full.png')
   paths=[str(folder/'full.png'),str(folder/'crop.png')]
   items.append({'id':identifier,'paths':paths,'hashes':[probe.sha(p) for p in paths], 'crop_box':box,'yolo_class':record['yolo_class_name'],'confidence':record['yolo_confidence'],'gt':KNOWN_VISUAL_CLASSES[int(labels[gi][0])],'source':source['source'],'label_sha256':source['label_sha256'],'candidate_index':pi})
 prompts={variant:{'system':probe.SYSTEM,'user':'Identify the same marked target in both images. Category reference:\n'+json.dumps(content)} for variant,content in [('names',{k:[] for k in descriptions}),('reviewed',descriptions)]}
 probe.write(OUT/'manifest.json',{'status':'development_diagnostic_not_unseen_test','selection_rule':'all geometrically matched medium-confidence candidates in cached images excluding four earlier description-design images','description_sha256':probe.sha(DOC),'items':items,'prompts':prompts,'crop_padding_per_side':.3})
 for item in items: print(item['id'],item['yolo_class'],round(item['confidence'],4),'GT',item['gt'])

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
    row={'provider':provider,'variant':variant,'id':item['id'],'gt':item['gt'],'yolo':item['yolo_class'],'confidence':item['confidence'],'state':record['state'],'vlm':result.get('top_1_class'),'decision':result.get('decision'),'review':record.get('review'),'tokens':record.get('raw',{}).get('usage',{}).get('total_tokens',0)}
    rows.append(row); subset.append(row)
   done=[r for r in subset if r['state']=='completed']
   groups.append({'provider':provider,'variant':variant,'completed':len(done),'retained_correct':sum(r['review']=='agree' and r['yolo']==r['gt'] for r in done),'retained_wrong':sum(r['review']=='agree' and r['yolo']!=r['gt'] for r in done),'correct_sent_review':sum(r['review']!='agree' and r['yolo']==r['gt'] for r in done),'wrong_sent_review':sum(r['review']!='agree' and r['yolo']!=r['gt'] for r in done),'tokens':sum(r['tokens'] for r in subset)})
 probe.write(OUT/'summary.json',{'groups':groups,'rows':rows})
 print(json.dumps({'groups':groups,'rows':rows},ensure_ascii=False,indent=2))

if __name__=='__main__':
 p=argparse.ArgumentParser(); p.add_argument('mode',choices=['prepare','run','summarize']); p.add_argument('--allow-api',action='store_true'); a=p.parse_args()
 if a.mode=='prepare': prepare()
 elif a.mode=='summarize': summarize()
 elif not a.allow_api: p.error('--allow-api required')
 else:
  probe.OUT=OUT; probe.run(['glm','qwen'])
