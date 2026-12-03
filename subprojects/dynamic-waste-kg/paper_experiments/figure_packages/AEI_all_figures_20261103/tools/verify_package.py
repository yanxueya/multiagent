"""Check source data, figure availability and frozen denominators; generate local indexes."""
from pathlib import Path
import csv,json,hashlib,html,sys,importlib.metadata,collections
from PIL import Image,ImageDraw,ImageFont

ROOT=Path(__file__).resolve().parents[1]
def load(p):return json.loads((ROOT/p).read_text(encoding='utf-8'))
def rows(p):
    with (ROOT/p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def yes(x):return str(x).lower() in {'1','true'}
def record(name,actual,expected):
    assert actual==expected,(name,actual,expected)
    CHECKS.append({'check':name,'actual':actual,'expected':expected,'pass':True})
CHECKS=[]
cal=load('modules/02_thresholds/calibration.json')
record('development candidates',len(cal['rows']),700)
record('development localization valid',sum(r['localized'] for r in cal['rows']),408)
record('chosen Tr/Ta',[cal['chosen']['tr'],cal['chosen']['ta']],[.4,.8])
record('chosen accepted/correct',[cal['chosen']['combined']['accepted'],cal['chosen']['combined']['a']],[282,269])
pub=rows('modules/02_thresholds/public_source.csv')
for t,matched,candidates in [(.01,19272,40245),(.02,19133,35424),(.03,19052,32982)]:
    r=next(r for r in pub if float(r['threshold'])==t)
    record('public val '+str(t),[int(r['gt']),int(r['matched']),int(r['candidates'])],[20608,matched,candidates])
record('integer 1pp budget',int(20608*.01),206)
test=load('modules/08_risk_retention/data/test400.json')['rows']
record('Test400 N',len(test),400)
record('Test400 localized',sum(r['localized'] for r in test),237)
record('Test400 accepted/correct',[sum(r['accepted'] for r in test),sum(r['accepted'] and r['correct'] for r in test)],[194,122])
record('Test400 localized accepted',sum(r['localized'] and r['accepted'] for r in test),130)
same=rows('modules/07_manuscript_support/data/same60_candidates.csv')
mid=[r for r in same if yes(r['vlm_required'])]
record('same60 all candidates',len(same),1566)
record('same60 reviewed/localized',[len(mid),sum(yes(r['localized']) for r in mid)],[221,135])
record('same60 VLM accepted correct/wrong',[
    sum(yes(r['accepted']) and yes(r['correct']) for r in mid),
    sum(yes(r['accepted']) and not yes(r['correct']) for r in mid)],[78,29])
record('same60 original correct/wrong',[sum(yes(r['correct']) for r in mid),sum(not yes(r['correct']) for r in mid)],[115,106])
cases=load('modules/07_manuscript_support/data/representative_cases.json')
case_labels={(True,True):'correct_accept',(True,False):'wrong_withhold',(False,True):'wrong_accept',(False,False):'correct_withhold'}
record('P16 data-derived panel labels',[case_labels[(bool(r['correct']),bool(r['accepted']))] for r in cases],
       ['correct_accept','correct_withhold','wrong_withhold','wrong_accept'])
api=rows('modules/04_selected/data/api_requests.csv')
record('API requests',len(api),281)
for task,n,tokens,seconds,usage in [('whole',60,[92020,127781],2208.17,60),('target',221,[336437,31907],1155.11,220)]:
    rr=[r for r in api if r['task']==task]
    record(task+' request count',len(rr),n)
    record(task+' tokens',[sum(int(float(r[k])) for r in rr if r[k]) for k in ['input_tokens','output_tokens']],tokens)
    record(task+' time',round(sum(float(r['seconds']) for r in rr),2),seconds)
    record(task+' usage count',sum(yes(r['usage_present']) for r in rr),usage)
per=rows('modules/04_selected/data/api_per_image.csv');record('API per image',len(per),60)
overlap=load('modules/07_manuscript_support/data/cohort_overlap.json')
record('same60/Test400 overlap images',overlap['same60_test400_common_images'],13)
record('same60/Test400 overlap candidates',overlap['same60_test400_common_candidate_keys'],23)
inv=load('manuscript_snapshot/inventory.json');record('Word embedded images',len(inv['media']),24)
record('Word all images used',sum(bool(x['uses']) for x in inv['media']),24)
source_doc=Path(inv['document'])
if source_doc.exists():record('source Word unchanged',hashlib.sha256(source_doc.read_bytes()).hexdigest(),inv['document_sha256'])

ties={}
for label,rr in [('Test400',test),('Val700',cal['rows']),('Same60_VLM221',mid)]:
    counts=collections.Counter(float(r['confidence']) for r in rr)
    ties[label]={'unique_scores':len(counts),'tied_score_groups':sum(n>1 for n in counts.values()),
                  'candidates_in_ties':sum(n for n in counts.values() if n>1)}

catalog=load('figure_catalog.json');missing=[]
for r in catalog:
    for ext in ['.png','.svg','.pdf']:
        if not (ROOT/(r['figure_stem']+ext)).is_file():missing.append(r['figure_stem']+ext)
    if not (ROOT/r['script']).is_file():missing.append(r['script'])
record('missing catalog outputs or scripts',missing,[])

# Tabulate actual fields and record counts for every packaged CSV/JSON input.
datas=[]
for p in sorted((ROOT/'modules').rglob('*')):
    if any(x in p.parts for x in ['__pycache__','mplconfig','python_deps']):continue
    if p.suffix.lower() not in {'.csv','.json'}:continue
    if any(s in p.name.lower() for s in ['qa','hash','audit','contract','checks','manifest']):continue
    if 'figures' in p.relative_to(ROOT).parts:continue
    if p.suffix=='.csv':
        with p.open(encoding='utf-8-sig',newline='') as f:
            reader=csv.DictReader(f);fields=reader.fieldnames or [];count=sum(1 for _ in reader)
        kind='CSV rows';cols='; '.join(fields)
    else:
        obj=json.loads(p.read_text(encoding='utf-8-sig'));kind=type(obj).__name__;count=len(obj) if isinstance(obj,(dict,list)) else 1
        cols='; '.join(obj.keys()) if isinstance(obj,dict) else ''
    datas.append({'file':str(p.relative_to(ROOT)).replace('\\','/'),'type':kind,'records_or_top_keys':count,
                  'fields':cols,'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
with (ROOT/'data_catalog.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=datas[0]);w.writeheader();w.writerows(datas)

md=['# 图件总索引','', 'P编号仅为归档编号，不重排Word图号。请优先选“当前/最新”，备选图不要与同一内容重复放正文。','',
    '|归档编号|内容与位置|状态|图件|数据和程序|','|---|---|---|---|---|']
for r in catalog:
    stem=r['figure_stem'];folder=r['data_folder']
    md.append(f"|{r['id']}|{r['title']}；{r['manuscript_location']}|{r['status']}|[PNG]({stem}.png) · [SVG]({stem}.svg) · [PDF]({stem}.pdf)|[程序]({r['script']}) · [数据目录]({folder})|")
md+=['','## 分母与用途','']+[f"- **{r['id']}**：{r['boundary']}。数据：`{r['data_files']}`。" for r in catalog]
(ROOT/'图件总索引.md').write_text('\n'.join(md)+'\n',encoding='utf-8')

cards=[]
for r in catalog:
    stem=r['figure_stem'];preview=stem+'_preview.png'
    if not (ROOT/preview).exists():preview=stem+'.png'
    cards.append(f"<article><h2>{html.escape(r['id']+' '+r['title'])}</h2><p>{html.escape(r['status']+' · '+r['manuscript_location'])}</p>"
                 f"<a href='{html.escape(stem+'.png')}'><img loading='lazy' src='{html.escape(preview)}'></a>"
                 f"<p>{html.escape(r['boundary'])}</p><nav><a href='{stem}.svg'>SVG</a><a href='{stem}.pdf'>PDF</a>"
                 f"<a href='{r['script']}'>Python</a><a href='{r['data_folder']}'>数据</a></nav></article>")
page='''<!doctype html><html lang="zh"><meta charset="utf-8"><title>AEI论文图件总览</title>
<style>body{font:16px/1.6 'Microsoft YaHei',sans-serif;background:#f2f5f8;color:#21384b;margin:32px}h1{margin-bottom:0}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(440px,1fr));gap:24px}article{background:white;padding:20px;border:1px solid #dce4eb;border-radius:12px}h2{font-size:19px;margin:0}p{color:#637383;font-size:14px}img{width:100%;height:340px;object-fit:contain;background:white}nav{display:flex;gap:22px}a{color:#286996}header{margin-bottom:26px}</style><header><h1>AEI论文图件与可复现数据</h1><p>当前图、补充图与备选图分别标注。原稿24张嵌图另存 manuscript_snapshot/embedded；不修改Word。</p><a href="图件总索引.md">完整索引</a> · <a href="数据口径与公式.md">数据口径</a> · <a href="manuscript_figure_mapping.csv">原稿图片对应关系</a></header><main>'''+''.join(cards)+'</main></html>'
(ROOT/'打开图件总览.html').write_text(page,encoding='utf-8')

font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',18)
for offset in range(0,len(catalog),8):
    batch=catalog[offset:offset+8];sheet=Image.new('RGB',(1600,460*((len(batch)+1)//2)),'white');d=ImageDraw.Draw(sheet)
    for j,r in enumerate(batch):
        im=Image.open(ROOT/(r['figure_stem']+'.png')).convert('RGB');im.thumbnail((770,405))
        x=(j%2)*800;y=(j//2)*460;sheet.paste(im,(x+(800-im.width)//2,y+40+(405-im.height)//2))
        d.text((x+12,y+8),r['id']+' '+r['title'],font=font,fill='#203747')
    (ROOT/'previews').mkdir(exist_ok=True);sheet.save(ROOT/'previews'/f'catalog_{offset//8+1:02d}.jpg',quality=90)

env={p:importlib.metadata.version(p) for p in ['matplotlib','numpy','Pillow','opencv-python']}
env['python']=sys.version
(ROOT/'environment_used.json').write_text(json.dumps(env,ensure_ascii=False,indent=2),encoding='utf-8')
render=load('verification/render_runs.json') if (ROOT/'verification/render_runs.json').exists() else []
summary={'numeric_checks':CHECKS,'score_ties':ties,'catalog_entries':len(catalog),'data_files_indexed':len(datas),
         'embedded_images':len(inv['media']),'render_runs':render,'render_all_pass':bool(render) and all(r['returncode']==0 for r in render),
         'new_model_inference':0,'new_api_requests':0,'source_document_modified':False}
(ROOT/'verification/package_verification.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
hashes={str(p.relative_to(ROOT)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest() for p in ROOT.rglob('*')
        if p.is_file() and not any(x in p.parts for x in ['__pycache__','mplconfig','python_deps']) and p.name!='SHA256SUMS.json'}
(ROOT/'SHA256SUMS.json').write_text(json.dumps(hashes,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'numeric_checks_passed':len(CHECKS),'catalog':len(catalog),'data_files':len(datas),'score_ties':ties,
                  'render_runs':len(render),'render_all_pass':summary['render_all_pass']},ensure_ascii=True))
