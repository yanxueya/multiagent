"""Structural/numeric checks and render-review sheets, without changing the manuscript."""
from pathlib import Path
import json, hashlib, re
from docx import Document
from docx.oxml.ns import qn
import pypdfium2 as pdfium
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[2]; ART=ROOT/'artifacts/single_val_manuscript_20261019'
load=lambda p:json.loads(p.read_text(encoding='utf8'))
qa=load(ART/'document_qa.json'); result=load(ART/'analysis.json');doc=Document(qa['document']);src=Document(qa['source_document'])
checks={'source_unchanged':hashlib.sha256(Path(qa['source_document']).read_bytes()).hexdigest()==qa['source_sha256'],
        'no_new_api_calls':result['new_api_requests']==0,'val700':result['sample']==dict(candidates=700,images=327,localized=408,correct=351)}
text='\n'.join(p.text for p in doc.paragraphs)+'\n'+'\n'.join(c.text for t in doc.tables for r in t.rows for c in r.cells)
for s in ['D_cal','D_check','597张','107/114','107/204','716397','3166.55','原370','历史11类','第二批']:
    checks['removed_'+s]=s not in text
for k in ['105/110＝95.45%','105/212＝49.53%','122/130＝93.85%','122/194＝62.89%',
          '269/412＝65.29%','260/424＝61.32%','668078','1180072','203项','237项','0.02、0.40、0.80']:
    checks['present_'+k]=k in text
for pref in ['图','表','补充图S']:
    nums=[int(m[1]) for p in doc.paragraphs if p.style.name=='Caption' and (m:=re.match(pref+r'(\d+) ',p.text))]
    checks[pref+'_sequence']=nums==list(range(1,len(nums)+1))
checks['equations_preserved']=len(doc.element.xpath('.//m:oMath'))==len(src.element.xpath('.//m:oMath'))
for scope,strategies in result['strategies'].items():
    for name,z in strategies.items():
        checks[f'{scope}_{name}_partition']=z['a']+z['b']+z['c']+z['d']==z['N']
        checks[f'{scope}_{name}_accepted']=z['a']+z['b']==z['accepted']
for scope,z in result['medium'].items():
    checks[f'{scope}_same_correct']=z['same_correct_retention_yolo']['a']==z['a']==105
checks['val_all_error_comparison']=result['medium']['all']['same_correct_retention_yolo']['b']==114 and result['medium']['all']['b']==107
checks['val_local_error_comparison']=result['medium']['localized']['same_correct_retention_yolo']['b']==21 and result['medium']['localized']['b']==5

def get_image(p,d):
    el=p._p.getprevious()
    if not el.xpath('.//a:blip'):return None
    rid=el.xpath('.//a:blip')[0].get(qn('r:embed'));return d.part.related_parts[rid].blob
for caption_prefix in ['图1 ','图2 ','图3 ','图4 ','图7 ','图8 ','图13 ','图14 ','图15 ','图16 ','图17 ','补充图S2 ']:
    old=get_image(next(p for p in src.paragraphs if p.text.startswith(caption_prefix)),src)
    new=get_image(next(p for p in doc.paragraphs if p.text.startswith(caption_prefix)),doc)
    checks['kept_image_'+caption_prefix.strip()]=old==new and old is not None

pdf=pdfium.PdfDocument(ART/'word_final.pdf');texts=[];index=[]
for i,page in enumerate(pdf):
    tp=page.get_textpage();textpage=tp.get_text_range();texts.append(textpage)
    labels=[s.strip() for s in textpage.splitlines() if re.match(r'(?:4\.3|4\.4|5\.2|5\.4|6\.2|图11|图12|表2[89]|表3[012]|补充图S[268])',s.strip())]
    if labels:index.append({'page':i+1,'labels':labels})
    tp.close();page.close()
pdf.close()
files=sorted((ART/'rendered').glob('page-*.png'),key=lambda p:int(re.search(r'page-(\d+)',p.name)[1]))
checks['all_pages_rendered']=len(files)==len(texts)==48
checks['no_empty_pages']=all(len(t.strip())>10 for t in texts)
for j in range(0,len(files),6):
    sheet=Image.new('RGB',(1800,1780),'#ddd');draw=ImageDraw.Draw(sheet)
    for k,p in enumerate(files[j:j+6]):
        with Image.open(p) as im:
            im=im.convert('RGB');im.thumbnail((590,850));x=k%3*600;y=k//3*890
            sheet.paste(im,(x,y+25));draw.text((x+8,y+5),p.stem,fill='black')
    sheet.save(ART/f'contact_{j//6+1}.jpg')
(ART/'pdf_page_text.txt').write_text('\n'.join(f'PAGE {i+1}\n{t}' for i,t in enumerate(texts)),encoding='utf8')
qa.update(checks=checks,all_checks_passed=all(checks.values()),pages=len(texts),page_index=index,
          equation_count=len(doc.element.xpath('.//m:oMath')),visual_review='rendered_pending_inspection')
(ART/'document_qa.json').write_text(json.dumps(qa,ensure_ascii=False,indent=2),encoding='utf8')
assert all(checks.values()),{k:v for k,v in checks.items() if not v}
print(json.dumps({'pages':len(texts),'checks':len(checks),'key_pages':index},ensure_ascii=False,indent=2))
