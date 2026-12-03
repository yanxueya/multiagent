from pathlib import Path
import json, sys
sys.stdout.reconfigure(encoding='utf-8')
import pypdfium2 as pdfium
from PIL import Image, ImageDraw
ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/'artifacts/manuscript_efficiency_20261016'
out=ART/'rendered'; out.mkdir(exist_ok=True)
pdf=pdfium.PdfDocument(ART/'manuscript.pdf')
pages=[]
for i,page in enumerate(pdf):
    page.render(scale=1.6).to_pil().save(out/f'page-{i+1}.png')
    text=page.get_textpage().get_text_range()
    pages.append({'page':i+1,'text':text})
    print(i+1,text[:90].replace('\r',' ').replace('\n',' '))
for start in range(0,len(pdf),8):
    sheet=Image.new('RGB',(1600,1160),'#dddddd');draw=ImageDraw.Draw(sheet)
    for i in range(start,min(start+8,len(pdf))):
        im=Image.open(out/f'page-{i+1}.png');im.thumbnail((390,545))
        j=i-start;x=(j%4)*400+(400-im.width)//2;y=(j//4)*580+27
        sheet.paste(im,(x,y));draw.text((x,y-20),f'Page {i+1}',fill='black')
    sheet.save(out/f'contact-{start//8+1}.png')
(ART/'page_text.json').write_text(json.dumps(pages,ensure_ascii=False,indent=2),encoding='utf-8')

