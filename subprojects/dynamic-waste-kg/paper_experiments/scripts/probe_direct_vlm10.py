"""Direct full-image VLM detection diagnostic, no YOLO hints in requests."""
import argparse
import base64
import importlib.util
import json
from pathlib import Path
import sys
import time
import urllib.request

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from wastekg.llm.attribute_reviewer import pilot_config, normalize_transport_content
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES
from wastekg.paper.attribute_pilot import match_boxes
from PIL import Image

OUT=ROOT/'artifacts/direct_vlm10_diagnostic_1000'
SOURCE=ROOT/'artifacts/clear_semantic_probe10_v2_20260911/selection_manifest.json'
PROMPT='''Find every separately visible construction-waste object in this image. Return JSON only: {"objects":[{"class_name":"...","bbox":[x1,y1,x2,y2]}]}. Coordinates are normalized integers from 0 to 1000 relative to the whole image: top left is (0,0), bottom right is (1000,1000), with x increasing rightwards and y downwards. Use tight boxes enclosing the visible part of each individual object. Do not merge adjacent objects or duplicate detections. Use unknown when material cannot be identified. Do not infer hidden objects. No confidence or extra fields. Allowed classes: '''+', '.join(KNOWN_VISUAL_CLASSES)+', unknown.'

def save(p,d): p.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')

def parse(raw):
    if raw['choices'][0]['finish_reason']!='stop': raise ValueError('Truncated')
    s,_=normalize_transport_content(raw['choices'][0]['message']['content']); s=s.strip()
    if s.startswith('```json\n') and s.endswith('```'): s=s[8:-3].strip()
    d=json.loads(s)
    if set(d)!={'objects'} or not isinstance(d['objects'],list): raise ValueError('Schema')
    for obj in d['objects']:
        if set(obj)!={'class_name','bbox'} or obj['class_name'] not in (*KNOWN_VISUAL_CLASSES,'unknown'): raise ValueError('Class')
        b=obj['bbox']
        if not isinstance(b,list) or len(b)!=4 or any(type(v) is not int or not 0<=v<=1000 for v in b) or b[0]>=b[2] or b[1]>=b[3]: raise ValueError('Box')
    return d

def main():
    p=argparse.ArgumentParser(); p.add_argument('--allow-api',action='store_true'); p.add_argument('--compatible-audit',action='store_true'); a=p.parse_args()
    if a.compatible_audit and a.allow_api: p.error('Compatibility audit is offline only')
    OUT.mkdir(exist_ok=True)
    items=json.loads(SOURCE.read_text(encoding='utf-8'))['items']
    config=pilot_config('qwen')
    for item in items:
        dest=OUT/(item['id']+'.json')
        if dest.exists(): continue
        if not a.allow_api: continue
        image_path=Path(item['image_path'])
        import hashlib
        digest=hashlib.sha256(image_path.read_bytes()).hexdigest()
        if digest!=item['image_sha256']: raise ValueError('Source changed')
        payload={'model':config.model,'temperature':0,'enable_thinking':False,'max_tokens':6000,'messages':[{'role':'user','content':[{'type':'text','text':PROMPT},{'type':'image_url','image_url':{'url':'data:image/jpeg;base64,'+base64.b64encode(image_path.read_bytes()).decode()}}]}]}
        record={'state':'pending','id':item['id'],'model':config.model,'image_sha256':digest,'prompt':PROMPT,'request_sha256':hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()}
        with dest.open('x',encoding='utf-8') as f: json.dump(record,f)
        start=time.perf_counter()
        try:
            req=urllib.request.Request(config.base_url+'/chat/completions',data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+config.api_key,'Content-Type':'application/json'})
            with urllib.request.urlopen(req,timeout=config.timeout) as response: record['raw']=json.loads(response.read())
            record['result']=parse(record['raw']); record['state']='completed'
        except Exception as exc: record.update(state='failed',error=type(exc).__name__)
        record['seconds']=time.perf_counter()-start; save(dest,record)
        print(item['id'],record['state'],flush=True)
    rows=[]
    for item in items:
        dest=OUT/(item['id']+'.json')
        if not dest.exists(): continue
        r=json.loads(dest.read_text(encoding='utf-8'))
        strict_state=r['state']; compatible=False
        if r['state']!='completed' and a.compatible_audit and 'raw' in r:
            try:
                text,_=normalize_transport_content(r['raw']['choices'][0]['message']['content']); text=text.strip()
                if text.startswith('```json\n') and text.endswith('```'): text=text[8:-3].strip()
                data=json.loads(text)
                for obj in data['objects']:
                    if set(obj)=={'label','bbox_2d'}:
                        obj['class_name']=obj.pop('label'); obj['bbox']=obj.pop('bbox_2d')
                    elif set(obj)=={'label','class_name','bbox'} and obj['label']==obj['class_name']: obj.pop('label')
                wrapped={'choices':[{'finish_reason':r['raw']['choices'][0]['finish_reason'],'message':{'content':json.dumps(data)}}]}
                r['result']=parse(wrapped); r['state']='completed'; compatible=True
            except (ValueError,KeyError,TypeError): pass
        if r['state']!='completed': rows.append({'id':item['id'],'state':r['state']}); continue
        gt=[]
        for line in Path(item['label_path']).read_text().splitlines():
            v=list(map(float,line.split()))
            if len(v)<7: continue
            gt.append({'class_name':KNOWN_VISUAL_CLASSES[int(v[0])],'bbox':[min(v[1::2]),min(v[2::2]),max(v[1::2]),max(v[2::2])]})
        preds=r['result']['objects']; pairs=match_boxes([g['bbox'] for g in gt],[[v/1000 for v in d['bbox']] for d in preds])
        class_pairs=pairs
        correct=sum(gt[gi]['class_name']==preds[pi]['class_name'] for gi,pi in class_pairs.items())
        rows.append({'id':item['id'],'state':r['state'],'strict_state':strict_state,'offline_field_compatibility':compatible,'gt':len(gt),'pred':len(preds),'geometric_matches_iou50':len(pairs),'correct_class_among_matches':correct,'seconds':r['seconds'],'tokens':r['raw'].get('usage',{}).get('total_tokens')})
    save(OUT/('compatible_summary.json' if a.compatible_audit else 'summary.json'),{'matching':'class-blind greedy one-to-one box IoU >= .5; diagnostic, not mAP','rows':rows})
    print(json.dumps(rows,indent=2))

if __name__=='__main__': main()
