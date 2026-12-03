"""Exploratory semantic review comparison. No training; explicit paid-call flag."""
import argparse
import base64
import hashlib
import json
import math
from pathlib import Path
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from PIL import Image, ImageDraw
from wastekg.llm.attribute_reviewer import pilot_config, normalize_transport_content

OUT = ROOT/'artifacts/semantic_review_probe_20260911_outline'
SOURCE = ROOT/'artifacts/attribute_pilot_signed_v2_20260910/prepared.json'
IDS = ('P05_gt10','P09_gt12','P11_gt9','P12_gt5')
DESCRIPTIONS = {
 'concrete': ['Broken surfaces may show distinct stone-like particles embedded in a finer continuous matrix.', 'Some faces look uniformly rough; embedded particles may only be visible at a fracture.'],
 'brick': ['Fragments may show a fairly uniform fine-grained body and remnants of straight manufactured edges.', 'Faces may be smooth or rough; a broken fragment may lack rectangular outlines or visible pores.'],
 'tile': ['Thin flat fragments may show a smooth face and angular broken edges.', 'The reverse or fracture may be rough or unglazed; a smooth upper face may be hidden.'],
 'wood': ['Surfaces or broken edges may show directional grain, elongated fibres or splinters.', 'Cut faces may look smooth; grain may be obscured by a coating or dirt.'],
 'gypsum_board': ['Board fragments may show a sheet-like facing over a finer core exposed at a broken edge.', 'A broad facing may look plain and smooth; the layered edge may be hidden.'],
 'foam': ['Surfaces or fractures may show repeated cells or bead-like units with visible boundaries.', 'Cut or coated faces may hide cells; block shape alone is not distinctive.'],
 'metal': ['Surfaces may show concentrated reflections, folds in a sheet, or manufactured edges.', 'Oxidation or coatings can make surfaces dull and rough; gloss alone is not distinctive.'],
 'soft_plastic': ['Thin film-like objects may show overlapping folds, wrinkles and locally translucent regions.', 'Opaque film can hide background; wrinkles alone do not distinguish it from paper.'],
 'hard_plastic': ['Objects may show smooth moulded surfaces, seams, repeated curves or formed walls.', 'Broken or coated pieces may be irregular and dull; smoothness alone is not distinctive.'],
 'paperboard': ['Sheet or board edges may show paper fibres, stacked layers or corrugated channels.', 'A printed or coated face may conceal fibres; flat shape alone is not distinctive.'],
 'glass': ['Fragments may show transmission of background detail, sharp-looking fracture edges or concentrated reflections.', 'Dark, dirty or frosted pieces may not reveal background; apparent opacity alone does not exclude this class.'],
}
SYSTEM = '''You are a construction-waste visual verifier. Classify only the marked target using visible evidence and the supplied category set. Image 1 locates the target in the whole scene; image 2 is its unmarked expanded crop. Use the target itself, not surrounding objects, as evidence. Descriptions are possible appearances, not required features. Do not infer invisible composition or mechanical properties. Never output confidence. Return JSON only with exactly: top_1_class, top_2_class, decision, evidence_for_top_1, evidence_against_top_1. supported means one listed class is preferred by visible evidence; ambiguous means insufficient evidence or unresolved alternatives; unknown means no listed class is reasonably supported. For unknown, top_1_class="unknown" and top_2_class=null. Otherwise top_1_class must be listed and top_2_class may be a distinct listed class or null. Evidence lists contain at most 3 brief visible observations each. If target identity is unclear, use ambiguous. Do not force a second class.'''

def sha(path):
 return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def write(path,data):
 path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')

def validate(data):
 if set(data) != {'top_1_class','top_2_class','decision','evidence_for_top_1','evidence_against_top_1'}:
  raise ValueError('Unexpected response fields')
 if data['decision'] not in ('supported','ambiguous','unknown'):
  raise ValueError('Invalid decision')
 if data['decision']=='unknown':
  if data['top_1_class']!='unknown' or data['top_2_class'] is not None: raise ValueError('Unknown mismatch')
 elif data['top_1_class'] not in DESCRIPTIONS: raise ValueError('Invalid top1')
 if data['top_2_class'] is not None and (data['top_2_class'] not in DESCRIPTIONS or data['top_2_class']==data['top_1_class']):
  raise ValueError('Invalid top2')
 for key in ('evidence_for_top_1','evidence_against_top_1'):
  if not isinstance(data[key],list) or len(data[key])>3 or any(not isinstance(s,str) or not s.strip() for s in data[key]):
   raise ValueError('Invalid evidence')
 if data['decision']=='supported' and not data['evidence_for_top_1']: raise ValueError('No supporting explanation')
 return data

def parse(raw):
 if raw['choices'][0]['finish_reason']!='stop': raise ValueError('Incomplete response')
 text,_=normalize_transport_content(raw['choices'][0]['message']['content'])
 text=text.strip()
 if text.startswith('```json\n') and text.endswith('```'):
  text=text[len('```json\n'):-3].strip()
 return validate(json.loads(text))

def prepare():
 OUT.mkdir(parents=True,exist_ok=False)
 d=json.loads(SOURCE.read_text(encoding='utf-8'))
 images={x['image_id']:x for x in d['images']}
 rows=[]
 for item in d['items']:
  if item['id'] not in IDS: continue
  source=images[item['image_id']]
  if sha(source['path'])!=source['sha256']: raise ValueError('Source changed')
  if not .3<=item['record']['yolo_confidence']<.85: raise ValueError('Outside review interval')
  folder=OUT/item['id']; folder.mkdir()
  with Image.open(source['path']) as im: rgb=im.convert('RGB')
  x1,y1,x2,y2=item['record']['bbox_xyxy']; w=x2-x1; h=y2-y1
  box=[max(0,math.floor(x1-.3*w)),max(0,math.floor(y1-.3*h)),min(rgb.width,math.ceil(x2+.3*w)),min(rgb.height,math.ceil(y2+.3*h))]
  crop=rgb.crop(box); crop.thumbnail((1024,1024)); crop.save(folder/'crop.png')
  full=rgb.copy(); draw=ImageDraw.Draw(full)
  polygon=item['record'].get('mask_polygon')
  if polygon:
   points=[tuple(p) for p in polygon]
   draw.line(points+[points[0]],fill=(255,0,255),width=max(2,round(max(rgb.size)/350)))
  else:
   draw.rectangle((x1,y1,x2,y2),outline=(255,0,255),width=max(2,round(max(rgb.size)/350)))
  full.thumbnail((1600,1600)); full.save(folder/'full.png')
  paths=[str(folder/'full.png'),str(folder/'crop.png')]
  rows.append({'id':item['id'],'paths':paths,'hashes':[sha(p) for p in paths], 'crop_box':box,
    'yolo_class':item['record']['yolo_class_name'],'confidence':item['record']['yolo_confidence'],
    'gt':item['audit_gt']['class_name']})
 prompts={}
 for variant in ('names','visible','variation'):
  categories={k: ([] if variant=='names' else v[:1] if variant=='visible' else v) for k,v in DESCRIPTIONS.items()}
  prompts[variant]={'system':SYSTEM,'user':'Identify the same marked target in both images. Category reference:\n'+json.dumps(categories,ensure_ascii=False)}
 manifest={'status':'exploratory_not_test','source_sha256':sha(SOURCE),'crop_padding_per_side':.3,'items':rows,'prompts':prompts}
 write(OUT/'manifest.json',manifest)
 print('Prepared',len(rows),'targets and',len(prompts),'variants',flush=True)

def run(providers):
 manifest=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))
 for provider in providers:
  config=pilot_config(provider)
  for variant,prompt in manifest['prompts'].items():
   folder=OUT/provider/variant; folder.mkdir(parents=True,exist_ok=True)
   for item in manifest['items']:
    path=folder/(item['id']+'.json')
    if path.exists():
     old=json.loads(path.read_text(encoding='utf-8'))
     if old['state']=='failed' and 'raw' in old:
      try:
       result=parse(old['raw']); old['result']=result; old['state']='completed'; old['reparsed_locally']=True
       old['review']='agree' if result['decision']=='supported' and result['top_1_class']==item['yolo_class'] else 'disagree' if result['decision']=='supported' else 'uncertain'
       write(path,old)
      except ValueError: pass
     print('Existing record; skipped',provider,variant,item['id'],flush=True); continue
    if [sha(p) for p in item['paths']]!=item['hashes']: raise ValueError('Images changed')
    content=[{'type':'text','text':prompt['user']}]+[{'type':'image_url','image_url':{'url':'data:image/png;base64,'+base64.b64encode(Path(p).read_bytes()).decode()}} for p in item['paths']]
    payload={'model':config.model,'temperature':0,'max_tokens':1536,'enable_thinking':False,'messages':[{'role':'system','content':prompt['system']},{'role':'user','content':content}]}
    state={'state':'pending','provider':provider,'variant':variant,'id':item['id'],'model':config.model,'manifest_sha256':sha(OUT/'manifest.json'),'request_sha256':hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()}
    with path.open('x',encoding='utf-8') as f: json.dump(state,f)
    start=time.perf_counter()
    try:
     req=urllib.request.Request(config.base_url+'/chat/completions',data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+config.api_key,'Content-Type':'application/json'})
     with urllib.request.urlopen(req,timeout=config.timeout) as response:
      state['request_id']=response.headers.get('x-request-id'); raw=json.loads(response.read().decode())
     state['raw']=raw
     result=parse(raw); state['result']=result; state['state']='completed'
     state['review']='agree' if result['decision']=='supported' and result['top_1_class']==item['yolo_class'] else 'disagree' if result['decision']=='supported' else 'uncertain'
    except Exception as exc:
     state.update(state='failed',error_type=type(exc).__name__)
    state['seconds']=time.perf_counter()-start; write(path,state)
    print(provider,variant,item['id'],state['state'],state.get('review',''),flush=True)
    if state['state']=='failed': break

if __name__=='__main__':
 p=argparse.ArgumentParser(); p.add_argument('mode',choices=['prepare','run']); p.add_argument('--allow-api',action='store_true'); p.add_argument('--providers',nargs='+',choices=['glm','qwen'],default=['glm','qwen']); a=p.parse_args()
 if a.mode=='prepare': prepare()
 elif not a.allow_api: p.error('run requires --allow-api')
 else: run(a.providers)
