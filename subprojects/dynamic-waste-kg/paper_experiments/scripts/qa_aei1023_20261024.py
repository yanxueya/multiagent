"""Structural, numeric and rendered-page audit for the final manuscript."""
from pathlib import Path
import re,json,hashlib
from docx import Document
import pdfplumber
from PIL import Image,ImageOps,ImageDraw
ROOT=Path(__file__).resolve().parents[2];ART=ROOT/'artifacts/aei1023_full_audit'
DOC=ROOT/'paper_experiments/docs/AEI1023正文_逻辑参数与证据校核修订稿_20261024.docx'
d=Document(DOC); pdf=pdfplumber.open(ART/'word_final.pdf')
assert len(d.inline_shapes)==13 and len(d.tables)==27
caps=[p.text for p in d.paragraphs if p.style.name=='Caption']
tabnums=[int(re.match(r'表(\d+)',x)[1]) for x in caps if re.match(r'表\d',x)]
fignums=[int(re.match(r'图(\d+)',x)[1]) for x in caps if re.match(r'图\d',x)]
assert tabnums==list(range(1,23)),tabnums
assert fignums==list(range(1,13)),fignums
checks=[]
def ratio(name,n,den,cell):
    number=float(re.search(r'-?\d+(?:\.\d+)?',cell)[0])
    expected=100*n/den
    assert abs(number-expected)<.011,(name,number,expected)
    checks.append({'metric':name,'numerator':n,'denominator':den,'shown_percent':number})
for i,row in enumerate(d.tables[14].rows[1:]):
    v=[c.text for c in row.cells];a,b,c,dd=map(int,v[2].split('/'))
    for n,den,col,label in [(a,a+b,3,'precision'),(a,a+c,4,'correct_retention'),(a+b,a+b+c+dd,5,'coverage')]:ratio('val700_'+str(i)+'_'+label,n,den,v[col])
for i,row in enumerate(d.tables[15].rows[1:]):
    v=[c.text for c in row.cells];N=int(v[1]);a,b,c,dd=map(int,v[2].split('/'));assert N==a+b+c+dd
    for n,den,col,label in [(a,a+b,3,'precision'),(a,a+c,4,'correct_retention'),(dd,b+dd,5,'interception'),(a+b,N,6,'coverage')]:ratio('val_test_'+str(i)+'_'+label,n,den,v[col])
for i,row in enumerate(d.tables[16].rows[1:]):
    v=[c.text for c in row.cells];D,M,T,E=map(int,v[1:5]);assert D-T==E and T<=M<=D
    ratio('same60_'+str(i)+'_precision',T,D,v[5]);ratio('same60_'+str(i)+'_recall',T,1052,v[6])
for i,row in enumerate(d.tables[13].rows[1:]):
    v=[c.text for c in row.cells];a,b=map(int,v[1].split('/'));ratio('threshold_'+str(i),a,b,v[2])
for i,row in enumerate(d.tables[18].rows[1:]):
    v=[c.text for c in row.cells];assert int(v[1])==sum(map(int,v[2:]))
text='\n'.join(p.text for p in d.paragraphs)
for m in re.finditer(r'(\d+)/(\d+)\s*[=＝]\s*(\d+(?:\.\d+)?)%',text):ratio('prose',int(m[1]),int(m[2]),m[3])
assert not any(x in text for x in ['4.7节','第4.5节','【再丰富','[加一部分','D_cal','D_check'])
stats=[];outside=[]
for i,page in enumerate(pdf.pages,1):
    for word in page.extract_words():
        x0,y0,x1,y1=word['x0'],word['top'],word['x1'],word['bottom']
        if x0<12 or x1>page.width-12 or y0<8 or y1>page.height-8:outside.append({'page':i,'bbox':[x0,y0,x1,y1],'text':word['text'][:80]})
    txt=page.extract_text() or ''
    stats.append({'page':i,'chars':len(txt),'head':txt[:100],'tail':txt[-120:]})
pages=sorted((ART/'rendered').glob('page-*.png'),key=lambda p:int(re.search(r'(\d+)\.png$',p.name)[1]))
assert len(pages)==len(pdf.pages)
for start in range(0,len(pages),6):
    canvas=Image.new('RGB',(960,920),'#dadada');draw=ImageDraw.Draw(canvas)
    for j,p in enumerate(pages[start:start+6]):
        im=Image.open(p).convert('RGB');im.thumbnail((310,430));x=(j%3)*320+(320-im.width)//2;y=(j//3)*460+22
        canvas.paste(im,(x,y));draw.text(((j%3)*320+12,(j//3)*460+4),str(start+j+1),fill='black')
    canvas.save(ART/f'contact_{start//6+1}.jpg',quality=92)
result={'document':str(DOC),'sha256':hashlib.sha256(DOC.read_bytes()).hexdigest(),'rendered_pages':len(pdf.pages),'source_images_retained':13,'tables':27,'main_figure_numbers':fignums,'main_table_numbers':tabnums,'ratio_checks':len(checks),'checked_ratios':checks,'outside_page_text':outside,'page_stats':stats,'visual_review':'pending'}
(ART/'final_qa.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
(ART/'pdf_text.txt').write_text('\n\n'.join('PAGE '+str(i+1)+'\n'+(p.extract_text() or '') for i,p in enumerate(pdf.pages)),encoding='utf8')
print(json.dumps({k:v for k,v in result.items() if k not in ['checked_ratios','page_stats']},ensure_ascii=False,indent=2))
print('PAGE_OUTLINE',json.dumps(stats,ensure_ascii=False))
