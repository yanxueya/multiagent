"""Read the supplied manuscript without modifying it; preserve block IDs."""
from pathlib import Path
import hashlib
import json
from zipfile import ZipFile
from docx import Document
from docx.oxml.ns import qn

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path(r'C:\Users\12279\Desktop\小论文1012-知识图谱+视觉感知0929_知识图谱实景插图版.docx')
OUT = ROOT / 'artifacts/manuscript_1012_audit_20261013'
OUT.mkdir(parents=True, exist_ok=True)
doc = Document(SOURCE)
blocks = []
paragraph_id = table_id = 0
for index, node in enumerate(doc.element.body):
    if node.tag == qn('w:p'):
        p = doc.paragraphs[paragraph_id]
        drawings = node.xpath('.//a:blip')
        math = [''.join(t.text or '' for t in m.iter(qn('m:t'))) for m in node.xpath('.//m:oMath')]
        blocks.append(dict(block=index, type='paragraph', id=paragraph_id,
                           style=p.style.name, text=p.text, math=math,
                           images=[b.get(qn('r:embed')) for b in drawings]))
        paragraph_id += 1
    elif node.tag == qn('w:tbl'):
        table = doc.tables[table_id]
        blocks.append(dict(block=index, type='table', id=table_id,
                           rows=[[c.text for c in row.cells] for row in table.rows]))
        table_id += 1
info = dict(source=str(SOURCE), sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
            paragraphs=len(doc.paragraphs), tables=len(doc.tables), inline_shapes=len(doc.inline_shapes),
            sections=len(doc.sections), blocks=blocks)
(OUT/'source_blocks.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf-8')
lines = []
for item in blocks:
    if item['type']=='paragraph':
        lines.append(f"[P{item['id']} B{item['block']} {item['style']}] {item['text']}")
        if item['math']: lines.append('MATH: '+str(item['math']))
        if item['images']: lines.append('IMAGES: '+str(item['images']))
    else:
        lines.append(f"[T{item['id']} B{item['block']}]")
        lines.extend(' | '.join(row) for row in item['rows'])
(OUT/'source_text.txt').write_text('\n'.join(lines),encoding='utf-8')
with ZipFile(SOURCE) as z:
    media=[name for name in z.namelist() if name.startswith('word/media/')]
    info['media_count']=len(media)
print(json.dumps({key:value for key,value in info.items() if key!='blocks'},ensure_ascii=False))
print('\n'.join(line for line in lines if 'Heading' in line or line.startswith('[T')))
