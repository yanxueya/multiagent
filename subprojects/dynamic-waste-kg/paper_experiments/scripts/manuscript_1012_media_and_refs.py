"""Read-only media inventory and primary Crossref metadata check."""
from pathlib import Path
from zipfile import ZipFile
import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw
from docx import Document
from docx.oxml.ns import qn

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'artifacts/manuscript_1012_audit_20261013'
SOURCE=Path(r'C:\Users\12279\Desktop\小论文1012-知识图谱+视觉感知0929_知识图谱实景插图版.docx')
doc=Document(SOURCE)
media=OUT/'source_media';media.mkdir(exist_ok=True)
images=[]
for i,shape in enumerate(doc.inline_shapes):
    rid=shape._inline.graphic.graphicData.pic.blipFill.blip.get(qn('r:embed'))
    part=doc.part.related_parts[rid]
    target=media/Path(str(part.partname)).name
    target.write_bytes(part.blob)
    im=Image.open(target);images.append(dict(index=i,rid=rid,path=str(target),pixels=list(im.size)))
for start in range(0,len(images),6):
    selected=images[start:start+6]
    sheet=Image.new('RGB',(1600,1000),'#ededed');draw=ImageDraw.Draw(sheet)
    for j,entry in enumerate(selected):
        im=Image.open(entry['path']).convert('RGB');im.thumbnail((775,275))
        x=(j%2)*800;y=(j//2)*333
        sheet.paste(im,(x+(800-im.width)//2,y+30))
        draw.text((x+10,y+6),f"#{entry['index']} {entry['rid']} {entry['pixels']}",fill='black')
    sheet.save(OUT/f'media_sheet_{start//6+1}.png')
(OUT/'source_media_inventory.json').write_text(json.dumps(images,indent=2),encoding='utf-8')
dois=['10.1016/j.jobe.2020.101769','10.1016/j.autcon.2022.104387','10.1016/j.wasman.2024.02.017','10.1016/j.wasman.2025.115123','10.1016/j.aei.2025.103478','10.1016/j.aei.2025.103454','10.1016/j.autcon.2024.105451','10.17632/wds85kt64j.3','10.1109/AAIML67890.2026.11498098','10.1038/s41598-024-77916-3']
def check(doi):
    try:
        req=urllib.request.Request('https://api.crossref.org/works/'+doi,headers={'User-Agent':'ResearchManuscriptVerification/1.0'})
        with urllib.request.urlopen(req,timeout=18) as r: m=json.load(r)['message']
        return dict(doi=doi,title=m.get('title'),authors=[a.get('family','')+', '+a.get('given','') for a in m.get('author',[])],journal=m.get('container-title'),volume=m.get('volume'),page=m.get('page'),article_number=m.get('article-number'),date=m.get('published',m.get('issued')),url=m.get('URL'))
    except Exception as e:return dict(doi=doi,error=str(e))
with ThreadPoolExecutor(max_workers=4) as pool: refs=list(pool.map(check,dois))
(OUT/'reference_metadata.json').write_text(json.dumps(refs,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(refs,ensure_ascii=False,indent=2))
