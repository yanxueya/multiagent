"""Replace appendix S2 and add the frozen reassessment risk figure locally."""
from pathlib import Path
import hashlib
import json
from docx import Document
from docx.shared import Inches, Pt
from docx.oxml.ns import qn

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/'artifacts/threshold_risk_figures_20261019'
FIG=ART/'figures'
SRC=ROOT/'paper_experiments/docs/小论文_组合阈值依据与双实验及资源开销完善稿_20261019.docx'
OUT=ROOT/'paper_experiments/docs/小论文_组合阈值与风险覆盖图更新稿_20261019.docx'
before=hashlib.sha256(SRC.read_bytes()).hexdigest()
d=Document(SRC)
old_image_blobs={hashlib.sha256(s._inline.xpath('.//a:blip')[0].get(qn('r:embed')).encode()).hexdigest() for s in d.inline_shapes}
caption=next(p for p in d.paragraphs if p.text.startswith('补充图S2 '))
image_el=caption._p.getprevious()
assert image_el.xpath('.//w:drawing')
from docx.text.paragraph import Paragraph
image_p=Paragraph(image_el,d._body)
image_p.clear()
image_p.add_run().add_picture(str(FIG/'supplement_S2_threshold_evidence_zh.png'),width=Inches(6.1))
image_p.paragraph_format.keep_with_next=True
caption.text=('补充图S2 三阈值开发证据 按当前统一配对重绘。（a）两域定位预算：公开域少匹配139个GT，预算206个；实验室仍匹配90/92。（b、c）同一开发700项的高分直通与同类确认；95%为条件开发目标，0.40为局部峰值和首次达标网格点。（d）组合共用408项固定分母：正确269/282，覆盖282/408；色条为实际调用数，主配置400次，其中203项定位有效。条件结果不代表完整候选总体保证。')
caption.paragraph_format.keep_with_next=False
caption.paragraph_format.keep_together=True
intro=next(p for p in d.paragraphs if p.text.startswith('下列图件保留已有的可视化证据。'))
intro.text=('补充图S2按当前统一候选—GT配对重绘，补充图S10报告冻结复评D_check的完整中置信面板及其定位有效诊断。其余图件保留已有可视化证据；涉及旧条件子集、旧样本数量或11类标签的图只对应各自原评价口径，不与当前主结果合并计数。S2的开发700项与S10所在的冻结复评700项是不同面板。')

# Add the explanation exactly where the D_check rates are discussed.
anchor=next(p for p in d.paragraphs if p.text.startswith('定位有效分支为107/(107+7)'))
explanation=d.add_paragraph('补充图S10进一步比较同一候选集合的风险—覆盖关系及同正确保留率的错误输出。全部400项原正确169项、错误231项；VLM确认204项，其中正确107项、错误97项，接受错误风险97/204＝47.55%，覆盖204/400＝51.00%。离线定位有效210项原正确169项、错误41项；VLM确认114项，其中正确107项、错误7项，风险7/114＝6.14%，覆盖114/210＝54.29%。两组正确保留率均为107/169＝63.31%。')
anchor._p.addnext(explanation._p)
explanation2=d.add_paragraph('为避免仅因接受结果变少而显示较低错误数，按YOLO原置信度从高到低取首次累计保留107项正确结果的最短前缀作离线参照：完整400项中该前缀错误100项，VLM为97项；定位有效210项中该前缀错误22项，VLM为7项。图中竖虚线连接这些同正确保留率的结果。定位有效条件下减少15项错误，完整候选减少3项错误；这说明目标定位质量影响语义复核收益，不能将条件子集优势直接外推到全部候选。GT仅用来确定诊断标签和比较点，不参与实际接受规则。')
explanation._p.addnext(explanation2._p)

# Preserve all existing figures; append a new supplement without renumbering them.
end=next(p for p in d.paragraphs if p.text.startswith('附录D '))
end.paragraph_format.page_break_before=True
ip=d.add_paragraph()
ip.add_run().add_picture(str(FIG/'risk_coverage_correct_retention_zh.png'),width=Inches(6.1))
ip.paragraph_format.page_break_before=True
ip.paragraph_format.keep_with_next=True
end._p.addprevious(ip._p)
cp=d.add_paragraph('补充图S10 冻结复评中VLM确认的风险 覆盖与正确保留。（a、c）全部400项中置信候选；（b、d）其中210项离线定位有效候选。上排横轴为接受数除以相应候选总数，纵轴为错误接受数除以接受数；蓝线按YOLO置信度取前缀，紫线仅在VLM同类确认集合中按原YOLO置信度取前缀。星号为无附加截断的完整确认输出。下排横轴为正确接受数除以该集合原正确数，纵轴为错误输出个数；竖虚线连接同样保留107项正确结果时的两种方法。所有曲线采用相同固定正误标签，未引入VLM自报置信度或新的运行阈值；零接受时风险未定义。',style='Caption')
cp.paragraph_format.keep_with_next=False
end._p.addprevious(cp._p)

for p in [caption,cp]:
    for r in p.runs:r.font.size=Pt(9)
d.save(OUT)
check=Document(OUT)
assert len(check.inline_shapes)==len(Document(SRC).inline_shapes)+1
assert len(check.tables)==len(Document(SRC).tables)
assert before==hashlib.sha256(SRC.read_bytes()).hexdigest()
assert sum(p.text.startswith('补充图S2 ') for p in check.paragraphs)==1
assert sum(p.text.startswith('补充图S10 ') for p in check.paragraphs)==1
assert not any('图中199等' in p.text for p in check.paragraphs)
audit=dict(document=str(OUT),source_sha256=before,source_unchanged=True,
    document_sha256=hashlib.sha256(OUT.read_bytes()).hexdigest(),
    tables=len(check.tables),inline_images=len(check.inline_shapes),
    new_api_calls=0,visual_review='pending',
    changes=['S2 redrawn with current fixed calibration key','S10 added with same-correct comparison',
             'D_check explanation and appendix introduction updated'])
(ART/'document_qa.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(audit,ensure_ascii=False,indent=2))
