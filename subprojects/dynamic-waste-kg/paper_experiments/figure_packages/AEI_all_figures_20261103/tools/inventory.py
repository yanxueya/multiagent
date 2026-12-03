from pathlib import Path
import zipfile,hashlib,json,re
import xml.etree.ElementTree as ET
from PIL import Image,ImageDraw,ImageFont

ROOT=Path(__file__).resolve().parents[1]
DOC=Path('C:/Users/12279/Desktop/AEI1023_中文完善稿.docx')
NS={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main',
    'a':'http://schemas.openxmlformats.org/drawingml/2006/main',
    'r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
OUT=ROOT/'manuscript_snapshot';(OUT/'embedded').mkdir(parents=True,exist_ok=True)
with zipfile.ZipFile(DOC) as z:
    rel={r.attrib['Id']:r.attrib['Target'] for r in ET.fromstring(z.read('word/_rels/document.xml.rels'))}
    tree=ET.fromstring(z.read('word/document.xml'))
    paras=[]
    for p in tree.findall('.//w:body//w:p',NS):
        text=''.join(t.text or '' for t in p.findall('.//w:t',NS))
        refs=[rel[b.attrib['{'+NS['r']+'}embed']] for b in p.findall('.//a:blip',NS) if '{'+NS['r']+'}embed' in b.attrib]
        paras.append({'index':len(paras),'text':text,'images':refs})
    captions=[p for p in paras if re.match(r'^(图\s*\d+|补充图\s*[A-Z]?\d+|Fig(?:ure)?\.?\s*\d+)',p['text']) and len(p['text'])<650]
    media=[]
    for name in z.namelist():
        if name.startswith('word/media/') and not name.endswith('/'):
            payload=z.read(name);path=OUT/'embedded'/Path(name).name;path.write_bytes(payload)
            wh=None
            try:
                with Image.open(path) as im:wh=list(im.size)
            except Exception:pass
            uses=[]
            for p in paras:
                if any(Path(ref).name==path.name for ref in p['images']):
                    c=sorted(captions,key=lambda c:abs(c['index']-p['index']))[:2]
                    uses.append({'paragraph':p['index'],'nearby_captions':c})
            media.append({'file':path.name,'bytes':len(payload),'sha256':hashlib.sha256(payload).hexdigest(),'size':wh,'uses':uses})
    result={'document':str(DOC),'document_sha256':hashlib.sha256(DOC.read_bytes()).hexdigest(),
            'captions':captions,'media':media,'paragraphs':paras}
    (OUT/'inventory.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    (OUT/'captions.txt').write_text('\n'.join(f"[{p['index']}] {p['text']}" for p in captions),encoding='utf-8')
    (OUT/'text_for_audit.txt').write_text('\n'.join(f"[{p['index']}] {p['text']}" for p in paras),encoding='utf-8')
    thumb=[m for m in media if m['size']]
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',17)
    for offset in range(0,len(thumb),12):
        items=thumb[offset:offset+12]; sheet=Image.new('RGB',(1500,330*((len(items)+2)//3)),'white');d=ImageDraw.Draw(sheet)
        for i,m in enumerate(items):
            x=(i%3)*500;y=(i//3)*330
            im=Image.open(OUT/'embedded'/m['file']).convert('RGB');im.thumbnail((478,278))
            sheet.paste(im,(x+(500-im.width)//2,y+36+(278-im.height)//2))
            d.text((x+8,y+5),f"{m['file']} | {m['size']}",font=font,fill='#203747')
        sheet.save(OUT/f'contact_{offset//12+1:02d}.jpg',quality=90)
print(json.dumps({'captions':captions,'media_count':len(media),'image_uses':sum(len(m['uses']) for m in media)},ensure_ascii=True))
