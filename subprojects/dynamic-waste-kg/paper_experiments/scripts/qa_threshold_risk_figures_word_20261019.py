"""Check figure counts, document preservation and rendered-page locations."""
from pathlib import Path
import hashlib,json,re
from docx import Document
from docx.oxml.ns import qn
from PIL import Image,ImageDraw
import pypdfium2 as pdfium

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/'artifacts/threshold_risk_figures_20261019'
load=lambda p:json.loads(p.read_text(encoding='utf8'))
fa=load(ART/'figure_audit.json');qa=load(ART/'document_qa.json')
src=ROOT/'paper_experiments/docs/小论文_组合阈值依据与双实验及资源开销完善稿_20261019.docx'
doc=Document(qa['document']);old=Document(src)
checks=dict(source_unchanged=hashlib.sha256(src.read_bytes()).hexdigest()==qa['source_sha256'],
    unchanged_tables=len(doc.tables)==len(old.tables)==48,
    one_added_figure=len(doc.inline_shapes)==len(old.inline_shapes)+1==27,
    no_new_API=fa['new_api_calls']==0,
    primary_thresholds=fa['thresholds']==dict(tp=.02,tr=.4,ta=.8),
    development_denominator=fa['calibration']['localized']==408)
def blobs(d):
    return {hashlib.sha256(d.part.related_parts[s._inline.xpath('.//a:blip')[0].get(qn('r:embed'))].blob).hexdigest()
        for s in d.inline_shapes}
checks['only_one_old_image_replaced']=len(blobs(old)-blobs(doc))==1
for name,z in fa['scopes'].items():
    checks[name+'_candidate_sum']=z['correct']+z['wrong']==z['n']
    checks[name+'_accept_sum']=z['accepted']==z['correct_accepted']+z['wrong_accepted']
    checks[name+'_correct_partition']=z['correct']==z['correct_accepted']+z['correct_deferred']
    checks[name+'_wrong_partition']=z['wrong']==z['wrong_accepted']+z['wrong_intercepted']
    checks[name+'_same_correct']=z['same_correct_yolo']['correct_accepted']==z['correct_accepted']==107
checks['all_wrong_comparison']=fa['scopes']['all']['same_correct_yolo']['wrong_accepted']==100 and fa['scopes']['all']['wrong_accepted']==97
checks['localized_wrong_comparison']=fa['scopes']['localized']['same_correct_yolo']['wrong_accepted']==22 and fa['scopes']['localized']['wrong_accepted']==7
for prefix in ['图','表']:
    nums=[int(m[1]) for p in doc.paragraphs if p.style.name=='Caption' and (m:=re.match(prefix+r'(\d+)',p.text))]
    checks[prefix+'_sequence_preserved']=nums==list(range(1,len(nums)+1))
assert all(checks.values()),checks
pdf=pdfium.PdfDocument(ART/'word_checked.pdf');texts=[];index=[]
for i,page in enumerate(pdf):
    tp=page.get_textpage();t=tp.get_text_range();texts.append(t)
    if any(s in t for s in ['补充图S2 ','补充图S10 ','补充图 S2','补充图 S10','补充图S10进一步','5.4.1']):
        index.append(dict(page=i+1,labels=[s for s in t.splitlines() if '补充图' in s or '5.4.1' in s]))
    tp.close();page.close()
pdf.close()
files=sorted((ART/'rendered').glob('page-*.png'),key=lambda p:int(re.search(r'page-(\d+)',p.name)[1]))
assert len(files)==len(texts)
for j in range(0,len(files),6):
    sheet=Image.new('RGB',(1800,1780),'#ddd');draw=ImageDraw.Draw(sheet)
    for k,p in enumerate(files[j:j+6]):
        with Image.open(p) as im:
            im=im.convert('RGB');im.thumbnail((590,850));x=k%3*600;y=k//3*890
            sheet.paste(im,(x,y+25));draw.text((x+8,y+5),p.stem,fill='black')
    sheet.save(ART/f'contact_{j//6+1}.jpg')
(ART/'pdf_page_text.txt').write_text('\n'.join(f'PAGE {i+1}\n{t}' for i,t in enumerate(texts)),encoding='utf8')
qa.update(checks=checks,all_checks_passed=True,pages=len(texts),empty_pages=[i+1 for i,t in enumerate(texts) if len(t.strip())<5],page_index=index)
(ART/'document_qa.json').write_text(json.dumps(qa,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(dict(pages=len(texts),checks=len(checks),key_pages=index),ensure_ascii=False,indent=2))
