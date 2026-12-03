"""Deterministic report/data checks and Word-export page renders (no inference/API)."""
from pathlib import Path
import json, shutil, sys
import pypdfium2 as pdfium
from PIL import Image, ImageDraw
from docx import Document

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/'artifacts/whole_target_v3_same_images_20261016'
OUT=ART/'presentation_v3'; QA=OUT/'qa';QA.mkdir(exist_ok=True)
s=json.loads((OUT/'summary.json').read_text(encoding='utf-8'))
raw=json.loads((ART/'result.json').read_text(encoding='utf-8'))
rows=raw['candidates'];assert len(rows)==1566
for name,z in s['selection'].items():
    assert z['a']+z['b']+z['c']+z['d']==z['N']
    assert abs(z['correct_retention']+z['correct_false_rejection']-1)<1e-12
    assert abs(z['risk']+z['precision']-1)<1e-12
    assert z['wrong_output_reduction']==z['equal_correct_yolo']['b']-z['b']
assert tuple(s['standard_yolo_fixed_pool'][k] for k in ('a','b','c','d'))==(896,210,41,419)
assert tuple(s['selection']['medium'][k] for k in ('a','b','c','d'))==(78,29,37,77)
assert all(not r['accepted'] or r['confidence']>=.4 for r in rows)
assert len(list((OUT/'image_comparisons').glob('I*_three_methods.png')))==60
docpath=ROOT/'paper_experiments/docs/V3整图与目标确认同图消融实验结果_20261016_阈值与风险覆盖校核版.docx'
d=Document(docpath); text='\n'.join(p.text for p in d.paragraphs)
assert '0.675个百分点' in text and '72.64%' in text and '32.17%' in text
assert '不是用这60张测试图调出的最优值' in text
pdf=pdfium.PdfDocument(str(QA/'report.pdf'));texts=[]
for i,page in enumerate(pdf):
    tp=page.get_textpage();texts.append(tp.get_text_range());tp.close()
    bitmap=page.render(scale=1.5);im=bitmap.to_pil();im.save(QA/f'page-{i+1}.png');bitmap.close();page.close()
for start in range(0,len(pdf),6):
    sheet=Image.new('RGB',(3*420,2*620),'#dddddd')
    for j,i in enumerate(range(start,min(start+6,len(pdf)))):
        with Image.open(QA/f'page-{i+1}.png') as im:
            im.thumbnail((410,590));sheet.paste(im,(j%3*420+5,j//3*620+22))
        ImageDraw.Draw(sheet).text((j%3*420+8,j//3*620+5),f'Page {i+1}',fill='black')
    sheet.save(QA/f'contact-{start//6+1}.png')
qc={'document':str(docpath),'pages':len(pdf),'tables':len(d.tables),'figures':len(d.inline_shapes),
    'native_equations':len(d.element.xpath('//m:oMath')),'all_metric_checks_passed':True,
    'renderer':'Microsoft Word read-only PDF export, then pypdfium2 at 1.5x; LibreOffice unavailable',
    'visual_review':'pending','new_api_calls':0,'new_training_runs':0,'atlas_images':60,
    'main_baseline_conf':.25,'m2_thresholds':[.02,.4,.8],
    'page_text_lengths':[len(t) for t in texts]}
if '--visual-approved' in sys.argv:
    qc['visual_review']='All 18 pages inspected; changed captions and conclusion re-rendered and re-inspected; no clipping or broken tables.'
    index=ROOT/'paper_experiments/docs/README.md'
    lines=index.read_text(encoding='utf-8').splitlines()
    for i,line in enumerate(lines):
        if line.startswith('2026-10-16同图消融与阈值依据修订：'):
            lines[i]=line.replace('V3整图与目标确认同图消融实验结果_20261016.docx',docpath.name)
            lines[i]+=' 原报告被Word占用，本次另存为阈值与风险覆盖校核版（18页、16表、7图、11个原生公式），正文及图注已完成排版核验。'
            break
    index.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    plan=ROOT/'paper_experiments/docs/V3整图与目标复核同图消融预案_20261015.md'
    note=f'> 最新校核结果：[阈值与风险覆盖校核版]({docpath.name})，同步包含阈值不同职责、错误拦截和正确误拒计数，以及常规YOLO≥0.25的同图对照。\n\n'
    text=plan.read_text(encoding='utf-8')
    if note not in text:
        first,rest=text.split('\n',1);plan.write_text(first+'\n\n'+note+rest.lstrip('\n'),encoding='utf-8')
(QA/'page_text.txt').write_text('\n\n'.join(f'PAGE {i+1}\n{t}' for i,t in enumerate(texts)),encoding='utf-8')
(OUT/'final_qc.json').write_text(json.dumps(qc,ensure_ascii=False,indent=2),encoding='utf-8')
shutil.copy2(OUT/'report_manifest.json',ART/'report_manifest.json')
oldqc=json.loads((ART/'final_qc.json').read_text(encoding='utf-8'))
oldqc.update(current_document=str(docpath),document_pages=len(pdf),current_presentation_qc=str(OUT/'final_qc.json'))
(ART/'final_qc.json').write_text(json.dumps(oldqc,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(qc,ensure_ascii=False,indent=2))
pdf.close()
