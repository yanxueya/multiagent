from pathlib import Path
import json,csv,hashlib,shutil
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'paper_experiments/figure_packages/AEI_results_20261030'
for sub in ['data','figures','scripts']: (OUT/sub).mkdir(parents=True,exist_ok=True)
load=lambda p:json.loads(p.read_text(encoding='utf8'))
def dump(name,rows):
 with (OUT/'data'/name).open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
test=ROOT/'artifacts/threshold_ta90_test600_20261019'
rows=[]
for x in load(test/'evaluation_key.json')['items']:
 if not .4<=x['confidence']<.8:continue
 r=load(test/'responses_qwen'/f"{x['id']}.json")
 rows.append(dict(id=x['id'],image=x['image'],confidence=x['confidence'],localized=int(x['localization_valid']),correct=int(x['yolo_correct']),accepted=int(r['state']=='completed' and r['result']['top_1_class']==x['yolo_class'])))
dump('test400.csv',rows)
same=ROOT/'artifacts/whole_target_v3_same_images_20261016'
req=[]
for x in load(same/'manifest.json')['items']:
 r=load(same/'responses_qwen'/f"{x['id']}.json");u=r.get('raw',{}).get('usage') or {}
 req.append(dict(id=x['id'],image=x['image_id'],task=x['task'],seconds=r['seconds'],input_tokens=u.get('prompt_tokens',''),output_tokens=u.get('completion_tokens',''),usage_present=int(bool(u)),state=r['state']))
dump('api_requests.csv',req)
meta={'threshold_budget':206,'public_gt':20608,'source_doc_sha256':hashlib.sha256(Path('C:/Users/12279/Desktop/AEI1023_中文完善稿.docx').read_bytes()).hexdigest(),'new_api_calls':0,'scope':'F3-F8 key quantitative results; diagrams and image examples unchanged'}
(OUT/'data/provenance.json').write_text(json.dumps(meta,indent=2),encoding='utf8')
shutil.copy2(__file__,OUT/'scripts/extract_sources.py')
print(OUT)
