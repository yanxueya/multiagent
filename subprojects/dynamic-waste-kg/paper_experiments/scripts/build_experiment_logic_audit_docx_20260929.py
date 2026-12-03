"""Build the audit companion DOCX from its reviewed Markdown, without API calls."""
from pathlib import Path
import re
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'paper_experiments/docs/YOLO_VLM实验逻辑审查与论文修订稿_20260929.md'


def el(tag, text=None):
    x = OxmlElement(tag)
    if text is not None:
        x.text = text
    return x


def mr(text):
    r = el('m:r'); r.append(el('m:t', text)); return r


def sub(base, lower):
    x = el('m:sSub'); a = el('m:e'); a.append(mr(base)); b = el('m:sub'); b.append(mr(lower))
    x.extend([a,b]); return x


def fraction(numerator, denominator):
    x = el('m:f'); a = el('m:num'); a.append(mr(numerator)); b = el('m:den'); b.append(mr(denominator))
    x.extend([a,b]); return x


def equation(doc, source):
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(5); p.paragraph_format.space_after = Pt(8)
    m = el('m:oMath')
    if source.startswith('Y_i'):
        nodes = [sub('Y','i'), mr(' = '), sub('L','i'), mr(' I('), sub('c','Y,i'), mr(' = '), sub('c','GT,i'), mr(')')]
    elif source.startswith('N ='):
        nodes = [mr('N = a+b+c+d;   K = a+b')]
    elif source.startswith('P_accept'):
        nodes = [sub('P','accept'), mr(' = '), fraction('a','a+b'), mr(';   Coverage = '), fraction('a+b','N')]
    elif source.startswith('Retention'):
        nodes = [mr('Retention = '), fraction('a','a+c'), mr(';   Interception = '), fraction('d','b+d')]
    elif source.startswith('R_loc'):
        nodes = [sub('R','loc'), mr(' = '), fraction('M','G'), mr(';   '), sub('R','correct'), mr(' = '), fraction('T','G')]
    elif source.startswith('P_box'):
        nodes = [sub('P','box'), mr(' = '), fraction('T','D'), mr(';   '), sub('A','class'), mr(' = '), fraction('T','M')]
    else:
        nodes = [mr('ΔT(K) = a − '), sub('T','Y'), mr('(K)')]
    m.extend(nodes); p._p.append(m)


def font(run, size=11):
    run.font.name = 'Calibri'; run.font.size = Pt(size); run.font.color.rgb = RGBColor(0,0,0)
    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'),'Microsoft YaHei')


def text_runs(p, text, size=11, wrap_paths=False):
    for index, part in enumerate(re.split(r'\*\*(.*?)\*\*', text)):
        part = part.replace('`','')
        if wrap_paths:
            part = part.replace('/', '/\u200b').replace('_','_\u200b')
        r = p.add_run(part); font(r,size); r.bold = bool(index%2)


def table(doc, lines):
    rows = [[v.strip() for v in line.strip().strip('|').split('|')] for line in lines]
    rows = [r for r in rows if not all(re.fullmatch(r':?-+:?',v) for v in r)]
    count = len(rows[0]); t = doc.add_table(rows=0, cols=count); t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    ratios = {3:[.34,.45,.21],4:[.23,.25,.25,.27],5:[.26,.18,.2,.16,.2]}.get(count,[1/count]*count)
    for c,w in zip(t.columns,ratios): c.width = Inches(7.0*w)
    borders=el('w:tblBorders')
    for side in ['top','left','bottom','right','insideH','insideV']:
        b=el('w:'+side); b.set(qn('w:val'),'single'); b.set(qn('w:sz'),'4'); b.set(qn('w:color'),'D9D9D9'); borders.append(b)
    t._tbl.tblPr.append(borders)
    for i,row in enumerate(rows):
        cells=t.add_row().cells; trpr=t.rows[-1]._tr.get_or_add_trPr(); trpr.append(el('w:cantSplit'))
        if i==0: trpr.append(el('w:tblHeader'))
        for j,value in enumerate(row):
            cell=cells[j]; cell.width=Inches(7.0*ratios[j]); cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            tcpr=cell._tc.get_or_add_tcPr(); margin=el('w:tcMar')
            for side in ['top','bottom','left','right']:
                v=el('w:'+side); v.set(qn('w:w'),'85'); v.set(qn('w:type'),'dxa'); margin.append(v)
            tcpr.append(margin)
            if i==0:
                sh=el('w:shd'); sh.set(qn('w:fill'),'E5EDF2'); tcpr.append(sh)
            p=cell.paragraphs[0]; p.paragraph_format.space_after=Pt(1); p.paragraph_format.line_spacing=1.08
            if i==0: p.paragraph_format.keep_with_next=True
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if j==0 or len(value)>22 else WD_ALIGN_PARAGRAPH.CENTER
            text_runs(p,value,9.5)
            if i==0:
                for r in p.runs: r.bold=True
    doc.add_paragraph().paragraph_format.space_after=Pt(1)


def main():
    doc=Document(); sec=doc.sections[0]; sec.page_width=Inches(8.5); sec.page_height=Inches(11)
    sec.top_margin=Inches(.70); sec.bottom_margin=Inches(.70); sec.left_margin=Inches(.75); sec.right_margin=Inches(.75)
    for name in ['Normal','Title','Heading 1','Heading 2','Heading 3']:
        s=doc.styles[name]; s.font.name='Calibri'; s.font.color.rgb=RGBColor(0,0,0)
        s.element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'),'Microsoft YaHei')
        for border in s.element.xpath('./w:pPr/w:pBdr'):
            border.getparent().remove(border)
    normal=doc.styles['Normal']; normal.font.size=Pt(11); normal.paragraph_format.line_spacing=1.18; normal.paragraph_format.space_after=Pt(7)
    doc.styles['Title'].font.size=Pt(21)
    for name,size in [('Heading 1',15),('Heading 2',12.5),('Heading 3',11.5)]:
        s=doc.styles[name]; s.font.size=Pt(size); s.paragraph_format.space_before=Pt(12); s.paragraph_format.space_after=Pt(7)
    footer=sec.footer.paragraphs[0]; footer.alignment=WD_ALIGN_PARAGRAPH.CENTER
    text_runs(footer,'实验逻辑审查  |  ',9)
    f=el('w:fldSimple'); f.set(qn('w:instr'),'PAGE'); footer._p.append(f)
    lines=SOURCE.read_text(encoding='utf-8').splitlines(); i=0; appendix=False
    while i<len(lines):
        line=lines[i].strip()
        if not line: i+=1; continue
        if line.startswith('|'):
            batch=[]
            while i<len(lines) and lines[i].strip().startswith('|'): batch.append(lines[i]); i+=1
            table(doc,batch); continue
        if line.startswith('$$'):
            equation(doc,line.strip('$ ').strip())
        elif line.startswith('# '):
            doc.add_paragraph(line[2:],style='Title')
        elif line.startswith('## '):
            appendix=line.startswith('## 附录'); doc.add_paragraph(line[3:],style='Heading 1')
        elif line.startswith('### '):
            doc.add_paragraph(line[4:],style='Heading 2')
        else:
            p=doc.add_paragraph(style='List Bullet' if line.startswith('- ') else None)
            if appendix:
                p.paragraph_format.space_after=Pt(3)
                p.paragraph_format.line_spacing=1.05
            text_runs(p,line[2:] if line.startswith('- ') else line,10 if appendix else 11,appendix)
        i+=1
    target=SOURCE.with_suffix('.docx'); doc.save(target)
    print(target)
    print(f'paragraphs={len(doc.paragraphs)} tables={len(doc.tables)} equations={len(doc.element.xpath("//m:oMath"))}')


if __name__=='__main__': main()
