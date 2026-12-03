"""Read manuscript structure and independently audit request-level efficiency."""
from pathlib import Path
import json, statistics, hashlib, sys
sys.stdout.reconfigure(encoding='utf-8')
from collections import Counter
from docx import Document

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'artifacts/manuscript_efficiency_20261016';OUT.mkdir(exist_ok=True)
SRC=ROOT/'paper_experiments/docs/小论文1012_事件触发与关系约束修订稿_20261016.docx'
base=ROOT/'artifacts/whole_target_v3_same_images_20261016'
manifest=json.loads((base/'manifest.json').read_text(encoding='utf-8'))
d=Document(SRC);structure=[]
from docx.text.paragraph import Paragraph
from docx.table import Table
for i,el in enumerate(d.element.body):
    if el.tag.endswith('}p'):
        p=Paragraph(el,d);structure.append({'i':i,'kind':'p','style':p.style.name,'text':p.text,'images':len(el.xpath('.//w:drawing'))})
    elif el.tag.endswith('}tbl'):
        t=Table(el,d);structure.append({'i':i,'kind':'table','rows':[[c.text for c in r.cells] for r in t.rows]})
(OUT/'source_structure.json').write_text(json.dumps(structure,ensure_ascii=False,indent=2),encoding='utf-8')
(OUT/'source_text.txt').write_text('\n'.join(f"[{r['i']}] {r.get('style','TABLE')} {r.get('text',str(r.get('rows','')))}" for r in structure),encoding='utf-8')
ids=sorted({i['image_id'] for i in manifest['items']});stats={}
for task in ('whole','target'):
    items=[i for i in manifest['items'] if i['task']==task]
    records=[json.loads((base/'responses_qwen'/f'{i["id"]}.json').read_text(encoding='utf-8')) for i in items]
    per_image=[];usagekeys=Counter();finish=Counter();reasoning=[]
    for iid in ids:
        rs=[r for i,r in zip(items,records) if i['image_id']==iid]
        us=[r['raw']['usage'] for r in rs if isinstance(r.get('raw',{}).get('usage',{}).get('total_tokens'),(int,float))]
        for u in us:
            assert u['prompt_tokens']+u['completion_tokens']==u['total_tokens']
            usagekeys.update(u.keys());rd=u.get('completion_tokens_details') or {}
            if 'reasoning_tokens' in rd:reasoning.append(rd['reasoning_tokens'])
        for r in rs:
            for c in r.get('raw',{}).get('choices',[]):finish[str(c.get('finish_reason'))]+=1
        per_image.append({'id':iid,'requests':len(rs),'seconds':sum(r['seconds'] for r in rs),
                          'input':sum(u['prompt_tokens'] for u in us),'output':sum(u['completion_tokens'] for u in us),
                          'usage_missing':len(rs)-len(us)})
    def describe(values):return {'mean':statistics.mean(values),'sd':statistics.stdev(values),'median':statistics.median(values),'min':min(values),'max':max(values),'sum':sum(values)}
    stats[task]={'images':len(ids),'requests':len(items),'per_image':per_image,
      'requests_per_image':describe([r['requests'] for r in per_image]),
      'seconds_per_image':describe([r['seconds'] for r in per_image]),
      'input_tokens_per_image':describe([r['input'] for r in per_image]),
      'output_tokens_per_image':describe([r['output'] for r in per_image]),
      'known_total_tokens':sum(r['input']+r['output'] for r in per_image),
      'missing_usage_requests':sum(r['usage_missing'] for r in per_image),'usage_keys':dict(usagekeys),
      'finish_reasons':dict(finish),'reasoning_tokens_sum_if_reported':sum(reasoning) if reasoning else None}
for name,file in [('standard_yolo','yolo_standard025_timing.json'),('m2_frontend','yolo_candidate002_timing.json')]:
    x=json.loads((base/'presentation_v2'/file).read_text(encoding='utf-8'))
    vals=[r['median_seconds']*1000 for r in x['rows']]
    stats[name]={'mean_ms':statistics.mean(vals),'sd_ms':statistics.stdev(vals),'n':len(vals),'scope':x['timing_scope']}
audit={'source':str(SRC),'source_sha256':hashlib.sha256(SRC.read_bytes()).hexdigest(),
       'images':len(d.inline_shapes),'tables':len(d.tables),'equations':len(d.element.xpath('//m:oMath')),'efficiency':stats}
(OUT/'efficiency_audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:({a:b for a,b in v.items() if a!='per_image'} if isinstance(v,dict) else v) for k,v in stats.items()},ensure_ascii=False,indent=2))
print('Headings:')
for r in structure:
    if r['kind']=='p' and (r['style'].startswith('Heading') or r['text'].startswith(('摘要','Abstract','参考文献','表','图'))):print(r['i'],r['text'][:200])
