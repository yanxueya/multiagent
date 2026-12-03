"""Numerical identities, DOCX structure, and page-index helpers for review."""
from pathlib import Path
import hashlib,json,re
from PIL import Image,ImageDraw
import pypdfium2 as pdfium
from docx import Document
ROOT=Path(__file__).resolve().parents[2];ART=ROOT/'artifacts/ta80_revision_20261019'
def load(p):return json.loads(Path(p).read_text(encoding='utf8'))
v=load(ART/'validation.json');t=load(ART/'test400.json');s=load(ART/'result.json');audit=load(ART/'manuscript_audit.json')
checks={}
for scope,z in t['scopes'].items():
    checks[f'{scope}_four_cell_sum']=z['N']==sum(z[k] for k in ['a','b','c','d'])
    checks[f'{scope}_precision']=abs(z['precision']-z['a']/(z['a']+z['b']))<1e-12
checks['sample_n_400']=len(t['rows'])==400
checks['sample_images_247']=len({r['image'] for r in t['rows']})==247
checks['sample_population_4108']=sum(z['population'] for z in t['strata'])==4108
checks['main_bounds']=all(.4<=r['confidence']<.8 for r in t['rows'])
e=t['population_estimate'];checks['system_population_sum']=abs(sum(e[k] for k in ['a','b','c','d'])-27461)<1e-8
checks['system_three_branches']=e['direct']+e['calls']+e['low_deferred']==27461
checks['estimated_a']=abs(e['a']-(12376+sum(z['estimated_a'] for z in t['strata'])))<1e-8
checks['estimated_b']=abs(e['b']-(704+sum(z['estimated_b'] for z in t['strata'])))<1e-8
checks['val_fixed_denominator']=all(r['N']==700 and r['a']+r['c']==373 and r['b']+r['d']==327 for r in v['joint_panel'])
checks['same60_box_result']=s['common_box_results']['all']['M2_selective']['T']==848 and s['common_box_results']['all']['M2_selective']['D']==892
doc=Document(audit['output']);body=doc.element.body
checks['valid_body_children']=all(el.tag.rsplit('}',1)[-1] in {'p','tbl','sectPr'} for el in body)
for kind in ['表','图']:
    nums=[int(m[1]) for p in doc.paragraphs if p.style.name=='Caption' and (m:=re.match(kind+r'(\d+)',p.text))]
    checks[f'{kind}_caption_sequence']=nums==list(range(1,len(nums)+1))
full='\n'.join(p.text for p in doc.paragraphs)
checks['no_old_final_status_symbol']='另以接受状态Zᵢ' not in full
checks['source_unchanged']=hashlib.sha256(Path(audit['source']).read_bytes()).hexdigest()==audit['source_sha256']
assert all(checks.values()),checks
(ART/'numeric_structural_qa.json').write_text(json.dumps(dict(checks=checks,all_numeric_and_structural_checks_passed=True,document=audit['output'],sha256=hashlib.sha256(Path(audit['output']).read_bytes()).hexdigest()),ensure_ascii=False,indent=2),encoding='utf8')
files=sorted((ART/'rendered').glob('page-*.png'),key=lambda p:int(re.search(r'page-(\d+)',p.name)[1]))
for j in range(0,len(files),6):
    canvas=Image.new('RGB',(1800,1780),'#ddd');draw=ImageDraw.Draw(canvas)
    for k,p in enumerate(files[j:j+6]):
        with Image.open(p) as raw:
            im=raw.convert('RGB');im.thumbnail((590,850));x=(k%3)*600;y=(k//3)*890;canvas.paste(im,(x,y+25));draw.text((x+8,y+5),p.stem,fill='black')
    canvas.save(ART/f'contact_{j//6+1}.jpg')
pdf_path=ART/'word_final.pdf'
if not pdf_path.exists():
    (ART/'final_qa.json').write_text(json.dumps(dict(checks=checks,all_numeric_and_structural_checks_passed=True,visual_review='New figure independently rendered and inspected; final DOCX pagination not verified',blocker='Native Word export/file check requires escalation. Automatic approval review unavailable because of usage limit. No bypass attempted.',prior_preview='word_preview.pdf covers the pre-figure revision only; not the final document',document=audit['output'],document_sha256=hashlib.sha256(Path(audit['output']).read_bytes()).hexdigest()),ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(numeric_checks=len(checks),passed=True,final_word_pagination='not verified; export blocked'),ensure_ascii=False))
    raise SystemExit(0)
pdf=pdfium.PdfDocument(pdf_path);texts=[];index=[]
for i,page in enumerate(pdf):
    tp=page.get_textpage();text=tp.get_text_range();texts.append(text)
    heads=[line.strip() for line in text.splitlines() if re.match(r'^(3\.3|4\.3|4\.4|4\.6|5\.|6\.2|表\d|图\d)',line.strip())]
    if heads:index.append(dict(page=i+1,labels=heads))
    tp.close();page.close()
pdf.close()
(ART/'pdf_page_text.txt').write_text('\n'.join(f'PAGE {i+1}\n{t}' for i,t in enumerate(texts)),encoding='utf8')
qa=dict(checks=checks,all_numeric_and_structural_checks_passed=True,pages=len(texts),empty_pages=[i+1 for i,x in enumerate(texts) if len(x.strip())<5],page_index=index,visual_review='pending',document_sha256=hashlib.sha256(Path(audit['output']).read_bytes()).hexdigest())
(ART/'final_qa.json').write_text(json.dumps(qa,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(dict(pages=qa['pages'],checks=len(checks),empty_pages=qa['empty_pages'],index=index),ensure_ascii=False))
