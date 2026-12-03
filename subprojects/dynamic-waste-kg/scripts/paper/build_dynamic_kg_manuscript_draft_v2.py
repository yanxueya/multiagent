from __future__ import annotations

import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "paper_experiments" / "docs"
ASSET_DIR = ROOT / "paper_experiments" / "draft_assets_20260925"
OUT = OUT_DIR / "建筑废弃物选择性感知复核与动态知识状态_论文初稿_V2_20260925.docx"
THRESHOLD_FIG = ROOT / "paper_experiments" / "figures" / "three_threshold_selection_20260924.png"

BEFORE_IMG = Path(r"E:\博论相关\test_my\My First Project.yolov11\train\images\image_3-after_jpg.rf.7dUJB3BVukxkUS2Qgye8.jpg")
AFTER_IMG = Path(r"E:\博论相关\test_my\My First Project.yolov11\train\images\image_2-after1_jpg.rf.ytuqfrBe5Um00sPjnTJd.jpg")
BEFORE_LABEL = Path(r"E:\博论相关\test_my\My First Project.yolov11\train\labels\image_3-after_jpg.rf.7dUJB3BVukxkUS2Qgye8.txt")

NAVY = "17365D"
PALE_BLUE = "EAF2F8"
PALE_GRAY = "F4F6F7"
LIGHT_BORDER = "D9D9D9"
TEXT = RGBColor(0, 0, 0)


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_border(cell, color: str = LIGHT_BORDER, size: str = "6") -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tag = f"w:{edge}"
        el = borders.find(qn(tag))
        if el is None:
            el = OxmlElement(tag)
            borders.append(el)
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), size)
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), color)


def set_cell_margins(cell, top=100, start=120, bottom=100, end=120) -> None:
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for m, v in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{m}"))
        if node is None:
            node = OxmlElement(f"w:{m}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(v))
        node.set(qn("w:type"), "dxa")


def set_repeat_table_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def set_run_font(run, east_asia="宋体", latin="Times New Roman", size=10.5, bold=None, color=None) -> None:
    run.font.name = latin
    run._element.rPr.rFonts.set(qn("w:eastAsia"), east_asia)
    run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color is not None:
        run.font.color.rgb = color


def configure_document(doc: Document) -> None:
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.4)
    section.right_margin = Cm(2.2)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Times New Roman"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = TEXT
    normal.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    normal.paragraph_format.space_after = Pt(4)
    normal.paragraph_format.first_line_indent = Cm(0.74)

    title = styles["Title"]
    title.font.name = "Times New Roman"
    title._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
    title.font.size = Pt(20)
    title.font.bold = True
    title.font.color.rgb = TEXT
    title.paragraph_format.space_after = Pt(14)
    title.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_ppr = title._element.get_or_add_pPr()
    title_border = title_ppr.find(qn("w:pBdr"))
    if title_border is not None:
        title_ppr.remove(title_border)

    for style_name, size in (("Heading 1", 15), ("Heading 2", 12.5), ("Heading 3", 11.5)):
        style = styles[style_name]
        style.font.name = "Times New Roman"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = TEXT
        style.paragraph_format.keep_with_next = True
        style.paragraph_format.space_before = Pt(10 if style_name == "Heading 1" else 7)
        style.paragraph_format.space_after = Pt(5)

    caption = styles["Caption"]
    caption.font.name = "Times New Roman"
    caption._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    caption.font.size = Pt(9)
    caption.font.color.rgb = TEXT
    caption.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.space_before = Pt(3)
    caption.paragraph_format.space_after = Pt(8)


def add_page_number(paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run()
    fld_char1 = OxmlElement("w:fldChar")
    fld_char1.set(qn("w:fldCharType"), "begin")
    instr_text = OxmlElement("w:instrText")
    instr_text.set(qn("xml:space"), "preserve")
    instr_text.text = " PAGE "
    fld_char2 = OxmlElement("w:fldChar")
    fld_char2.set(qn("w:fldCharType"), "end")
    run._r.append(fld_char1)
    run._r.append(instr_text)
    run._r.append(fld_char2)
    set_run_font(run, size=9)


def add_text(doc: Document, text: str, bold_lead: str | None = None, indent=True, italic=False) -> None:
    p = doc.add_paragraph()
    if indent:
        p.paragraph_format.first_line_indent = Cm(0.74)
    else:
        p.paragraph_format.first_line_indent = Cm(0)
    if bold_lead and text.startswith(bold_lead):
        r1 = p.add_run(bold_lead)
        set_run_font(r1, bold=True)
        r2 = p.add_run(text[len(bold_lead):])
        set_run_font(r2)
        r2.italic = italic
    else:
        r = p.add_run(text)
        set_run_font(r)
        r.italic = italic


def add_bullets(doc: Document, items: list[str]) -> None:
    for item in items:
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.left_indent = Cm(0.7)
        p.paragraph_format.first_line_indent = Cm(0)
        p.paragraph_format.space_after = Pt(3)
        r = p.add_run(item)
        set_run_font(r)


def add_numbered(doc: Document, items: list[str]) -> None:
    for idx, item in enumerate(items, start=1):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.7)
        p.paragraph_format.first_line_indent = Cm(-0.7)
        p.paragraph_format.space_after = Pt(3)
        r = p.add_run(f"{idx}.  {item}")
        set_run_font(r)


def add_table(doc: Document, headers: list[str], rows: list[list[str]], widths: list[float] | None = None, font_size=8.8):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    hdr = table.rows[0]
    set_repeat_table_header(hdr)
    for i, h in enumerate(headers):
        cell = hdr.cells[i]
        set_cell_shading(cell, NAVY)
        set_cell_border(cell)
        set_cell_margins(cell)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.first_line_indent = Cm(0)
        r = p.add_run(h)
        set_run_font(r, east_asia="黑体", size=font_size, bold=True, color=RGBColor(255, 255, 255))
        if widths:
            cell.width = Inches(widths[i])
    for ridx, row in enumerate(rows):
        cells = table.add_row().cells
        for i, value in enumerate(row):
            cell = cells[i]
            if ridx % 2 == 1:
                set_cell_shading(cell, PALE_BLUE)
            set_cell_border(cell)
            set_cell_margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p = cell.paragraphs[0]
            p.paragraph_format.first_line_indent = Cm(0)
            p.paragraph_format.space_after = Pt(0)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if i == 0 or value.replace(".", "", 1).replace("%", "").replace("−", "").replace("+", "").isdigit() else WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(str(value))
            set_run_font(r, size=font_size)
            if widths:
                cell.width = Inches(widths[i])
    doc.add_paragraph().paragraph_format.space_after = Pt(0)
    return table


def caption(doc: Document, text: str) -> None:
    p = doc.add_paragraph(style="Caption")
    r = p.add_run(text)
    set_run_font(r, size=9)


def equation_image(name: str, latex: str, width=7.0, height=0.8) -> Path:
    path = ASSET_DIR / f"eq_{name}.png"
    # Equations are rendered as high-resolution images for stable Word/LibreOffice layout.
    # The strings below are display notation rather than raw LaTeX placed in the document.
    display = {
        "pareto": "wₐ ≻ wᵦ  iff  Mpub(wₐ) ≥ Mpub(wᵦ),  Mlab(wₐ) ≥ Mlab(wᵦ),  and at least one inequality is strict",
        "routing": "g(Cᵢ) = { discard, Cᵢ<Tp ; human review, Tp≤Cᵢ<Tr ; VLM review, Tr≤Cᵢ<Ta ; YOLO accept, Cᵢ≥Ta }",
        "agreement": "aᵢ = 𝟙(ĉᵢⱽ = cᵢʸ),     zᵢ = 𝟙(Cᵢ ≥ Ta) + 𝟙(Tr ≤ Cᵢ < Ta) aᵢ",
        "outcome": "Oᵢ = { removed, qᵢ(Sₜ)=1 and qᵢ(Sₜ₊₁)=0 ; still present, both=1 ; uncertain, otherwise }",
        "psem": "Psem = Σ wᵢaᵢyᵢ / Σ wᵢaᵢzᵢ,          Pe2e = Σ wᵢaᵢyᵢ / Σ wᵢaᵢ",
        "delta": "ΔN@K = Ncorrect(YOLO+Qwen) − Ncorrect(YOLO Top-K)",
        "maskdiag": "Qpurity = |Pᵢ ∩ Gⱼ| / |Pᵢ|,          Qcompleteness = |Pᵢ ∩ Gⱼ| / |Gⱼ|",
    }[name]
    font_path = r"C:\Windows\Fonts\cambria.ttc"
    if not Path(font_path).exists():
        font_path = r"C:\Windows\Fonts\times.ttf"
    font = ImageFont.truetype(font_path, 48)
    canvas = Image.new("RGBA", (2200, 190), (255, 255, 255, 0))
    draw = ImageDraw.Draw(canvas)
    bbox = draw.textbbox((0, 0), display, font=font)
    x = max(20, (2200 - (bbox[2] - bbox[0])) // 2)
    y = max(10, (190 - (bbox[3] - bbox[1])) // 2 - bbox[1])
    draw.text((x, y), display, font=font, fill=(0, 0, 0, 255))
    canvas.save(path)
    return path


def add_equation(doc: Document, name: str, latex: str, width=5.7) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.keep_together = True
    p.add_run().add_picture(str(equation_image(name, latex)), width=Inches(width))


def load_font(size: int, bold=False):
    path = r"C:\Windows\Fonts\msyhbd.ttc" if bold else r"C:\Windows\Fonts\msyh.ttc"
    return ImageFont.truetype(path, size=size)


def rounded(draw, box, radius, fill, outline=None, width=2):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def make_pipeline_figure() -> Path:
    path = ASSET_DIR / "fig1_pipeline.png"
    W, H = 2200, 850
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    title_f = load_font(46, True)
    body_f = load_font(34, True)
    small_f = load_font(25)
    d.text((W // 2, 40), "从二维感知到可审计动态知识状态", font=title_f, fill="#111111", anchor="ma")
    labels = [
        ("YOLO11n seg", "候选 掩膜 类别 置信度"),
        ("三阈值路由", "丢弃 人工复核 Qwen 直通"),
        ("选择性 Qwen", "独立 Top 1 与可见证据"),
        ("程序裁决", "一致则确认 不一致则转人工"),
        ("三层知识状态", "长期知识 短期实例 事件日志"),
        ("动作后重观测", "removed still present uncertain"),
    ]
    xs = [45, 405, 765, 1125, 1485, 1845]
    colors = ["#DCE6F1", "#E2F0D9", "#FFF2CC", "#FCE4D6", "#E4DFEC", "#DDEBF7"]
    for i, ((head, sub), x) in enumerate(zip(labels, xs)):
        rounded(d, (x, 230, x + 310, 520), 30, colors[i], outline="#6B7A8F", width=4)
        d.text((x + 155, 300), head, font=body_f, fill="#111111", anchor="mm")
        words = sub.split()
        for j, line in enumerate([" ".join(words[:2]), " ".join(words[2:4]), " ".join(words[4:])]):
            if line:
                d.text((x + 155, 375 + j * 45), line, font=small_f, fill="#333333", anchor="mm")
        if i < len(labels) - 1:
            d.line((x + 310, 375, xs[i + 1] - 18, 375), fill="#17365D", width=6)
            d.polygon([(xs[i + 1] - 18, 375), (xs[i + 1] - 42, 360), (xs[i + 1] - 42, 390)], fill="#17365D")
    d.text((W // 2, 650), "当前证据边界  二维实例分割  选择性语义确认  人工对应的动作前后场景", font=small_f, fill="#444444", anchor="ma")
    d.text((W // 2, 705), "未验证  自动动作结果识别  RGB D 三维关联  真实机械臂抓取闭环", font=small_f, fill="#7A1F1F", anchor="ma")
    im.save(path, quality=95)
    return path


def make_kg_figure() -> Path:
    path = ASSET_DIR / "fig2_kg_layers.png"
    W, H = 2000, 1200
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    title_f = load_font(44, True)
    head_f = load_font(34, True)
    body_f = load_font(27)
    d.text((W // 2, 35), "三层知识状态与两条独立更新轴", font=title_f, fill="#111111", anchor="ma")
    layers = [
        ("长期知识层", "WasteCategory\n风险  易碎性  抓取先验  默认处理策略", "#DCE6F1"),
        ("短期记忆层", "Scene  ObjectInstance\nUnknownSample  UnknownCluster", "#E2F0D9"),
        ("事件日志层", "Detection  VLMReview  HumanReview\nPlanning  Execution  SceneTransition", "#FFF2CC"),
    ]
    ys = [150, 445, 740]
    for (name, content, color), y in zip(layers, ys):
        rounded(d, (120, y, 1280, y + 220), 30, color, outline="#67788A", width=4)
        d.text((180, y + 60), name, font=head_f, fill="#111111")
        for j, line in enumerate(content.split("\n")):
            d.text((500, y + 58 + j * 62), line, font=body_f, fill="#222222")
    rounded(d, (1410, 190, 1900, 470), 26, "#F2F2F2", outline="#7F7F7F", width=4)
    d.text((1655, 245), "识别状态轴", font=head_f, fill="#111111", anchor="ma")
    for j, line in enumerate(["candidate", "accepted", "review required", "unknown"]):
        d.text((1655, 315 + j * 40), line, font=body_f, fill="#333333", anchor="ma")
    rounded(d, (1410, 650, 1900, 960), 26, "#F2F2F2", outline="#7F7F7F", width=4)
    d.text((1655, 705), "任务状态轴", font=head_f, fill="#111111", anchor="ma")
    for j, line in enumerate(["pending", "processing", "completed", "failed"]):
        d.text((1655, 780 + j * 40), line, font=body_f, fill="#333333", anchor="ma")
    d.line((1280, 300, 1410, 300), fill="#17365D", width=6)
    d.polygon([(1410, 300), (1382, 283), (1382, 317)], fill="#17365D")
    d.line((1280, 820, 1410, 820), fill="#17365D", width=6)
    d.polygon([(1410, 820), (1382, 803), (1382, 837)], fill="#17365D")
    d.text((1000, 1085), "长期知识不因单次观测改变  短期状态随观测更新  事件只追加不覆盖", font=body_f, fill="#333333", anchor="ma")
    im.save(path, quality=95)
    return path


def make_before_after_figure() -> Path:
    path = ASSET_DIR / "fig3_before_after.png"
    before = Image.open(BEFORE_IMG).convert("RGB")
    after = Image.open(AFTER_IMG).convert("RGB")
    target_w, target_h = 920, 690
    before = before.resize((target_w, target_h))
    after = after.resize((target_w, target_h))
    W, H = 1960, 900
    out = Image.new("RGB", (W, H), "white")
    out.paste(before, (40, 120))
    out.paste(after, (1000, 120))
    d = ImageDraw.Draw(out)
    title_f = load_font(40, True)
    body_f = load_font(28, True)
    small_f = load_font(24)
    d.text((W // 2, 35), "动作前后二维场景的事件化表示", font=title_f, fill="#111111", anchor="ma")

    lines = BEFORE_LABEL.read_text(encoding="utf-8").strip().splitlines()
    vals = [float(x) for x in lines[5].split()[1:]]
    pts = []
    for i in range(0, len(vals), 2):
        pts.append((40 + vals[i] * target_w, 120 + vals[i + 1] * target_h))
    d.line(pts + [pts[0]], fill="#FF00B7", width=8, joint="curve")
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    d.rectangle((min(xs), min(ys), max(xs), max(ys)), outline="#FF00B7", width=4)
    d.text((40, 820), "动作前  人工标注目标为 hard plastic", font=body_f, fill="#111111")
    d.text((1000, 820), "动作后  该目标未继续观测", font=body_f, fill="#111111")
    d.text((W // 2, 867), "该实例由作者报告为人工移除  同时存在两个未归因消失实例  因此仅作状态更新示例", font=small_f, fill="#7A1F1F", anchor="ma")
    out.save(path, quality=95)
    return path


def add_picture(doc: Document, path: Path, width_inches: float, caption_text: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.keep_together = True
    p.add_run().add_picture(str(path), width=Inches(width_inches))
    caption(doc, caption_text)


def add_prompt_block(doc: Document, title: str, lines: list[str]) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)
    r = p.add_run(title)
    set_run_font(r, east_asia="黑体", size=10, bold=True)
    for line in lines:
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.5)
        p.paragraph_format.first_line_indent = Cm(0)
        p.paragraph_format.line_spacing = 1.15
        r = p.add_run(line)
        set_run_font(r, east_asia="微软雅黑", latin="Consolas", size=8.3)


def build() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    fig1 = make_pipeline_figure()
    fig2 = make_kg_figure()
    fig3 = make_before_after_figure()
    if not THRESHOLD_FIG.exists():
        raise FileNotFoundError(f"Missing threshold figure: {THRESHOLD_FIG}")

    doc = Document()
    configure_document(doc)
    add_page_number(doc.sections[0].footer.paragraphs[0])

    p = doc.add_paragraph(style="Title")
    p.add_run("面向建筑废弃物机器人分拣的选择性感知复核与动态知识状态方法")
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    r = p.add_run("中文论文初稿 V2")
    set_run_font(r, east_asia="黑体", size=13, bold=True)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    r = p.add_run("作者  [待补充]    单位  [待补充]")
    set_run_font(r, size=10.5)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    r = p.add_run("版本日期  2026年9月25日")
    set_run_font(r, size=10)
    doc.add_paragraph()
    add_text(doc, "初稿说明：本稿依据当前冻结的10类数据、模型C、三阈值选择、独立公开测试和知识图谱代码事实撰写。文中把已测定结果、加权估计、软件功能验证和未来真机实验严格分开。当前结论限定于受控二维实例分割、选择性语义确认和人工对应的动作前后场景，不声称已经完成RGB D自动关联或真实机械臂抓取闭环。", bold_lead="初稿说明：", indent=False)
    doc.add_page_break()

    doc.add_heading("摘要", level=1)
    add_text(doc, "建筑与拆除废弃物的机器人分拣既要求实例分割前端提供对象级位置和掩膜，也要求系统在类别不确定、人工复核和动作反馈之间维持可查询且可追溯的任务状态。单一检测器难以同时承担快速候选发现、语义消歧和跨时刻状态管理，而直接对全部候选调用视觉语言模型会显著增加延迟与计算成本。本文提出一种由YOLO11n seg、选择性视觉语言模型复核和三层动态知识状态组成的感知方法。YOLO负责生成掩膜、类别假设与置信度；验证集上依次确定候选阈值、复核阈值和高置信直通阈值，将候选路由至丢弃、人工复核、Qwen复核或直接接受四条路径；Qwen不接收YOLO类别和置信度，仅从固定10类中形成独立Top 1类别假设，程序仅在二者一致时确认YOLO原类别，不自动改类。长期类别知识、短期场景实例与不可变事件分别存入知识图谱的三个语义层，并通过SceneTransitionEvent区分控制器执行报告与动作后场景观测。模型C在838张公开测试图上取得Mask mAP50 95为0.6852，在36张实验室测试图上取得0.9237。独立公开测试中，Qwen区间占置信度不低于候选阈值的候选总数14.96%；定位有效条件下的语义接受精度为94.37%，但端到端接受精度为66.05%。与相同自动输出量的纯YOLO相比，正确结果点估计增加81.77项，95%区间跨0，因而尚不能声称总体性能显著提高。知识状态演示在三张人工标注图像上生成10个实例、3个场景和17条事件，验证了识别状态、任务状态和证据来源的分离，但不构成真机抓取效果证据。研究表明，选择性复核能够在定位有效实例上提供高可靠语义确认，知识图谱则将视觉结论、人工复核和动作后观测转化为可审计状态；当前主要瓶颈仍是前端候选的重复、弱重叠和掩膜纯度。")
    add_text(doc, "关键词：建筑与拆除废弃物；实例分割；视觉语言模型；选择性复核；动态知识图谱；事件溯源", bold_lead="关键词：", indent=False)

    doc.add_heading("研究亮点", level=1)
    add_bullets(doc, [
        "将YOLO定位和分割、VLM语义复核、知识状态管理划分为职责清晰的模块，避免把VLM接受精度误写为掩膜精度提升。",
        "在验证集上依次确定Tp等于0.02、Tr等于0.40和Ta等于0.80，并在独立公开测试中评价调用率、条件语义精度、端到端精度和同输出量增益。",
        "采用VLM只确认不改类的保守规则，使语义冲突进入人工复核，同时保留完整模型版本、提示词版本、证据、延迟和token记录。",
        "提出控制器报告与场景观测分离的两阶段任务完成规则，使动作后的removed、still present和uncertain状态能够被追溯。",
    ])

    doc.add_heading("1 引言", level=1)
    add_text(doc, "建筑与拆除废弃物具有材质异质、尺度跨度大、断裂形态不规则和相互遮挡等特征。面向现场或实验室自动分拣时，视觉系统不仅要指出物体类别，还要为抓取对象提供实例级位置和轮廓。已有建筑垃圾机器人研究已经证明，实例分割、RGB D定位和机械臂执行能够被集成为原型系统，但其可靠性高度依赖识别、掩膜和抓取位姿的共同质量[1,2]。因此，建筑垃圾视觉研究不能只报告分类准确率，还需要说明候选对象是否定位有效、错误是否被拦截、处理状态如何随复核和动作而变化。")
    add_text(doc, "知识图谱为这一问题提供了结构化载体。建筑工程领域已有研究把连续图像中的检测结果链接到时空知识图谱，用于过程分析和异常识别[3]；机器人领域的KnowRob强调知识表示必须服务于具体控制任务，并能够整合观察、环境模型和动作知识[4]。动态场景图进一步将对象、空间关系和时间变化组织为层次图，用于规划和决策[5]。然而，这些研究通常依赖三维传感、稳定跟踪或真实机器人执行，而本文当前拥有的是二维RGB图像、实例分割结果、云端VLM复核和人工移除前后的图像。若直接把现有原型称为世界模型或机械臂闭环，会产生证据越界。")
    add_text(doc, "本文聚焦三个可由当前数据回答的研究问题。RQ1：混合域微调能否在显著提高实验室域实例分割性能的同时限制公开域遗忘？RQ2：在固定分割前端后，三阈值选择性复核能否以有限VLM调用形成比单纯降低YOLO阈值更可靠的自动输出？RQ3：在尚无深度关联和真实机械臂遥测时，如何把检测、复核、人工审核与动作后观测保存为边界清楚且可追溯的动态知识状态？为避免证据越界，本文不把知识图谱视为额外分类器，也不让VLM自动改写YOLO类别。")
    add_text(doc, "本文的贡献为：")
    add_numbered(doc, [
        "构建10类建筑废弃物实例分割与选择性Qwen复核流水线，并用验证集而非测试集确定三个路由阈值。",
        "提出定位条件语义精度、端到端接受精度及同自动输出量增益的分层评价，使VLM的语义收益与候选几何缺陷能够被分别观察。",
        "构建长期知识、短期记忆与事件日志三层知识状态，并把识别状态与任务状态分成两条独立更新轴。",
        "建立动作执行报告与动作后场景观测分离的两阶段完成规则，为未来RGB D关联和机械臂真机接入保留稳定接口。",
    ])
    add_picture(doc, fig1, 7.25, "图1  本文视觉处理与动态知识状态的总体流程及当前证据边界")

    doc.add_heading("2 相关研究与行文依据", level=1)
    doc.add_heading("2.1 建筑废弃物视觉识别与机器人分拣", level=2)
    add_text(doc, "Wang等将实例分割、SLAM和RGB D传感用于现场建筑废弃物分拣原型，说明对象级轮廓和三维位置是机械臂处置的重要前提[1]。Chen等进一步研究了不同光照和空间密度条件下的建筑垃圾识别与抓取[2]。这些工作通常按问题背景、系统组成、感知与抓取方法、实验室或现场验证、局限性依次展开。本文沿用这种工程论文组织方式，但当前只验证视觉和知识状态层，不复制其真机抓取主张。")

    doc.add_heading("2.2 增量场景图与知识驱动机器人", level=2)
    add_text(doc, "Rosinol等提出三维动态场景图，把对象、空间、场所和动态主体组织为层次化表示，强调场景表示应支持规划和决策[5]。SceneGraphFusion从RGB D序列增量构建语义场景图[6]，Hydra进一步研究了实时三维场景图的构建与优化[7]。Wu等证明，仅使用RGB序列也可以增量估计一致的三维语义场景图[8]。这些研究提供了两个可借鉴的原则：场景应以连续观测增量更新；高层语义表示需要保留与原始观测的对应关系。本文把这两个原则缩减到二维实例和事件日志层，不推断缺失的三维关系。")
    add_text(doc, "ConceptGraphs将二维基础模型的语义与对象级三维图表示结合，用于开放词汇查询和规划[9]。VeriGraph则把场景图作为规划和执行可验证性的中间表示[10]。二者表明，图结构的意义不在于替代视觉模型，而在于把对象、关系和约束组织成规划可以检查的表示。本文据此把知识图谱定位为状态与证据管理层，分类结果仍来自YOLO及受约束VLM流程。")

    doc.add_heading("2.3 选择性预测与拒绝选项", level=2)
    add_text(doc, "选择性预测允许模型在证据不足时拒绝自动输出，并以降低覆盖率换取较低风险。Geifman和El-Yaniv提出的选择性分类及SelectiveNet均把风险与覆盖率的权衡作为核心评价对象[12,13]。本文没有重新训练带拒绝头的网络，而是把该思想用于现有实例分割与云端VLM组合：高置信YOLO直接输出，中置信候选由VLM提供独立类别证据，低置信候选转人工。相应地，论文不能只比较确认精度，还必须同时报告自动覆盖率、正确结果保留率、错误拦截率和同输出量对照。")

    doc.add_heading("2.4 事件链与动作后状态", level=2)
    add_text(doc, "Wörgötter等的扩展语义事件链研究表明，操作动作可以由对象关系变化的时间序列表示[11]。本文不复现其完整动作语法，而只采用最小事件思想：一次操作至少要区分动作命令、控制器反馈和动作后观测。这个区分直接解决了常见的逻辑跳跃，即控制器返回success并不等于目标已经从场景中移除。")

    doc.add_heading("2.5 研究缺口", level=2)
    add_text(doc, "现有工作尚未直接回答本文数据条件下的三个问题。其一，VLM对中置信候选的语义筛选能否提供置信度排序之外的信息。其二，VLM语义判断和YOLO候选几何质量如何分开评价。其三，在没有真实机器人遥测和深度关联时，如何以不夸大的方式展示动作前后知识状态变化。本文分别以冻结阈值的独立测试、候选错误分解和人工对应的状态更新示例回答这些问题。")

    doc.add_heading("3 材料与方法", level=1)
    doc.add_heading("3.1 数据来源与统一类别", level=2)
    add_text(doc, "公开数据由CODD、InstSeg和GlassDebris三个来源组成，共5,409张图像和127,620条原始实例标注。InstSeg按完整拍摄序列划分，避免同一连续序列跨训练、验证和测试；该处理减少了明显的帧级数据泄漏，但不能证明不同序列中不存在同一实物。实验室数据共239张，划分为167张训练图、36张验证图和36张测试图。公开数据保留全部小目标和边缘目标，不通过删除困难目标改善数值。")
    caption(doc, "表1  数据来源、图像数量及研究用途")
    add_table(doc, ["来源", "图像数", "实例标注或用途", "处理原则"], [
        ["CODD", "2,660", "15,203条原始实例", "保留来源标注"],
        ["InstSeg", "2,501", "110,530条原始实例", "按拍摄序列隔离划分"],
        ["GlassDebris", "248", "1,887条原始实例", "补充玻璃类别"],
        ["实验室数据", "239", "167训练 36验证 36测试", "目标域适配与独立测试"],
    ], widths=[1.25, 0.85, 2.1, 2.7])
    caption(doc, "表2  各来源原始语义、统一10类映射与类别贡献")
    add_table(doc, ["来源", "来源语义", "统一映射", "进入当前训练的类别"], [
        ["CODD", "concrete, brick, tile, pipes, foam, gypsum board, wood", "concrete与brick并入mineral aggregate；pipes按当前数据口径映射为hard plastic", "mineral aggregate、tile、hard plastic、foam、gypsum board、wood"],
        ["InstSeg", "aggregate, timber, hard plastic, soft plastic, metal, cardboard", "aggregate并入mineral aggregate；timber改为wood；cardboard改为paperboard", "mineral aggregate、wood、hard plastic、soft plastic、metal、paperboard"],
        ["GlassDebris", "glass", "同名映射", "glass"],
        ["实验室", "原11类标注中concrete与brick并存，无gypsum board", "concrete与brick并入mineral aggregate，其余按统一ID重排", "除gypsum board外的9类"],
    ], widths=[1.05, 2.35, 2.25, 1.65], font_size=7.8)
    add_text(doc, "统一类别为mineral aggregate、tile、wood、gypsum board、foam、metal、soft plastic、hard plastic、paperboard和glass。mineral aggregate合并历史concrete、brick及来源数据中宽口径矿物骨料。unknown不是YOLO训练类别，而是短期识别状态。类别映射只改变类别ID，不改变多边形顶点与坐标。")
    add_text(doc, "这种合并不是为了提高测试数值，而是消除跨来源监督冲突：InstSeg的aggregate同时包含混凝土、砖、石和骨料，无法由现有标签稳定恢复为brick或concrete；若继续强制二分，会把标注者猜测写入训练监督。来源级旧标签仍保存在清单中，以便追溯和未来重新标注。")

    doc.add_heading("3.2 实例分割模型与域适配", level=2)
    add_text(doc, "模型A以COCO预训练的YOLO11n seg为初始化，在公开训练集上训练100轮，作为公开域基线。模型C沿用相同网络结构，从模型A权重继续进行混合域微调：每轮数据由167张公开回放图像与167张实验室图像的三倍重复采样组成，共668个训练条目，训练60轮。模型C并非结构创新，其目的在于提高实验室域性能并通过源域回放限制遗忘。最终权重由公开验证集和实验室验证集的Mask mAP50 95组成的Pareto准则选择，而不是使用人为加权总分。")
    add_equation(doc, "pareto", r"w_a \succ w_b \iff M_{pub}(w_a)\ge M_{pub}(w_b)\;\land\;M_{lab}(w_a)\ge M_{lab}(w_b)\;\land\;\exists\,\text{strict}")
    add_text(doc, "模型C采用YOLO11n seg、2,836,518个参数和9.6 GFLOPs，输入尺寸640，batch为4，优化器为AdamW，初始学习率为0.0001。训练与推理均在RTX 5060 Laptop GPU约8 GB显存环境下完成。")

    doc.add_heading("3.3 三阈值选择性路由", level=2)
    add_text(doc, "对第i个YOLO候选，记预测类别为cYi、置信度为Ci、边界框为Bi、实例掩膜为Mi。三个阈值满足Tp小于Tr小于Ta，并将候选分为四个互斥区间。")
    add_equation(doc, "routing", r"g(C_i)=\begin{cases}\mathrm{discard},&C_i<T_p\\\mathrm{human\ review},&T_p\le C_i<T_r\\\mathrm{VLM\ review},&T_r\le C_i<T_a\\\mathrm{YOLO\ accept},&C_i\ge T_a\end{cases}", width=4.8)
    add_text(doc, "Tp以conf等于0.01的低阈值缓存为参考，在公开验证域和实验室验证域同时约束类别无关Mask IoU不小于0.50的定位召回损失不超过1个百分点。公开域在0.02时召回由93.517%降至92.843%，损失0.675个百分点；0.03时损失1.068个百分点，因此取Tp等于0.02。")
    add_text(doc, "Ta从高置信直通分支的开发精度曲线选择。Ta等于0.80是候选点中首次达到95%开发精度目标的最低值，实测95.32%。固定Ta后，Tr从VLM Top 1一致确认分支选择，Tr等于0.40是首次达到95%开发精度目标的最低值，实测95.37%。最终阈值绑定模型C、640输入、NMS IoU 0.70和max det 300，不能作为跨模型常数。")
    caption(doc, "表3  三阈值的定义、确定依据和运行处理")
    add_table(doc, ["阈值", "冻结值", "验证集选择依据", "运行结果"], [
        ["Tp", "0.02", "两域定位召回损失不超过1个百分点", "低于阈值丢弃"],
        ["Tr", "0.40", "固定Ta后 VLM一致接受分支首次达到95%", "以下转人工复核"],
        ["Ta", "0.80", "高置信YOLO直通分支首次达到95%", "以上直接接受"],
    ], widths=[0.7, 0.7, 3.1, 2.0])
    add_picture(doc, THRESHOLD_FIG, 7.25, "图3  三阈值的顺序确定。a，候选阈值下两域定位召回；b，高置信直通分支精度；c，固定Ta后VLM一致确认精度；d，精度、覆盖率、调用量与同覆盖增益的联合检查。虚线表示95%开发精度目标或允许召回损失边界，红色标记为冻结工作点。")

    doc.add_heading("3.4 选择性Qwen复核与程序裁决", level=2)
    add_text(doc, "当Tr不大于Ci且Ci小于Ta时，Qwen接收两张图：带洋红色目标标记的完整场景图用于定位目标，30%扩边的无标记裁剪图用于观察局部细节。提示词不传入YOLO类别或置信度，避免把VLM变成对YOLO结论的顺从性判断。VLM从10类加unknown中输出Top 1、Top 2、支持证据和反对证据，不输出自报置信度。")
    add_equation(doc, "agreement", r"a_i=\mathbb{1}(\hat c_i^{V}=c_i^{Y}),\qquad z_i=\mathbb{1}(C_i\ge T_a)+\mathbb{1}(T_r\le C_i<T_a)a_i", width=5.0)
    add_text(doc, "只有合法响应且VLM Top 1与YOLO Top 1一致时，系统确认YOLO原类别。二者不一致、VLM输出unknown、JSON非法、超时或调用失败均进入review required，不自动改类。证据文本用于审计和人工理解，不进入额外加权公式。该规则的优势是参数少、决策路径清楚；代价是VLM不能直接纠正错误类别，只能拦截和转交。")
    add_text(doc, "提示词版本必须区分。阈值开发的700项验证缓存和独立测试的400项真实调用使用历史V1五字段提示词，重放时忽略decision字段并采用Top 1一致规则。当前精简V3已删除decision字段，但尚未产生同规模独立测试证据。因此，本稿把已有结果表述为V1响应上的Top 1一致裁决验证，并把V3列为当前运行协议。")

    doc.add_heading("3.5 三层动态知识状态", level=2)
    add_text(doc, "知识图谱不是分类器，而是感知与规划之间的状态层。长期知识层包含10个WasteCategory节点，保存风险、易碎性、抓取先验和默认处理策略。短期记忆层包含Scene、ObjectInstance、UnknownSample和UnknownCluster，保存当前场景、实例、复核状态和任务状态。事件日志层以追加方式保存DetectionEvent、VLMReviewEvent、DepthUpdateEvent、HumanReviewEvent、PlanningEvent、ExecutionEvent、SceneTransitionEvent和KnowledgeEvolutionEvent。长期知识不被单次观测修改，短期状态随观测更新，事件只追加而不覆盖。")
    add_picture(doc, fig2, 7.1, "图2  三层知识状态结构以及识别状态轴和任务状态轴")
    add_text(doc, "识别状态回答实例类别是否可自动接受，任务状态回答对象是否被选择、执行并在动作后确认移除。两条状态轴必须分离：类别被确认不能证明抓取完成，动作命令返回成功也不能证明目标已经离开场景。")

    doc.add_heading("3.6 VLM复核后的图更新", level=2)
    add_text(doc, "高置信直通实例设置recognition status为accepted和vlm consistency为not checked。中置信且Top 1一致时，建立CONFIRMED AS关系并追加VLMReviewEvent；Top 1不一致或响应无效时，只保留CANDIDATE OF关系并设置review required。VLMReviewEvent记录模型、提示词版本、Top 1与Top 2、可见证据、响应有效性、耗时、token和当次阈值。只有人工confirm existing或mark unknown时，才由HumanReviewEvent正式确认类别或创建未知样本。")

    doc.add_heading("3.7 动作后场景更新", level=2)
    add_text(doc, "本文把控制器执行和动作后场景变化分成两个阶段。ExecutionEvent记录物理尝试是否开始及控制器结果；控制器返回success后，对象仍保持processing。系统必须创建新Scene并写入SceneTransitionEvent，只有观测结果为removed时，任务状态才变为completed。")
    add_equation(doc, "outcome", r"O_i=\begin{cases}\mathrm{removed},&q_i(S_t)=1\land q_i(S_{t+1})=0\\\mathrm{still\ present},&q_i(S_t)=1\land q_i(S_{t+1})=1\\\mathrm{uncertain},&\mathrm{otherwise}\end{cases}", width=4.9)
    add_text(doc, "其中qi为目标在场景中的观测状态，1表示通过对应关系确认可见，0表示通过有效比较确认不再可见，底符号表示遮挡、检测失败或对应关系不足。当前没有深度和真实机器人遥测，qi由固定场景下的人工单目标操作和人工对应关系给出，matching method记录为manual correspondence。这能验证图谱更新接口，不能称为自动抓取成功检测。")

    doc.add_heading("3.8 评价指标", level=2)
    add_text(doc, "YOLO几何能力使用Box与Mask的Precision、Recall、mAP50和mAP50 95评价。Qwen不生成掩膜，因此加入Qwen后这些指标在定义上保持不变。对中置信候选，令zi等于1表示候选与某个GT满足类别无关的一对一Mask IoU不小于0.50；yi等于1表示候选既定位有效又分类正确；ai等于1表示Qwen Top 1与YOLO Top 1一致并被自动确认。")
    add_equation(doc, "psem", r"P_{sem}=\frac{\sum_i w_i a_i y_i}{\sum_i w_i a_i z_i},\qquad P_{e2e}=\frac{\sum_i w_i a_i y_i}{\sum_i w_i a_i}", width=5.2)
    add_text(doc, "Psem只评价定位有效候选上的类别语义可靠性；Pe2e把重复候选、弱重叠和无重叠候选计为错误，评价最终自动输出。由于400项独立测试按四个置信分层等量抽样，wi等于该层总体候选数除以抽样数，仅用于恢复自然总体，不用于选择阈值。")
    add_equation(doc, "delta", r"\Delta N@K=N_{correct}^{YOLO+Qwen}-N_{correct}^{YOLO\ TopK}", width=4.8)
    add_text(doc, "同自动输出量对照把所有Ci不小于Tp的纯YOLO候选按置信度排序，取与三阈值系统相同的K项。这个指标排除了只靠减少输出数量提高精度的伪收益。知识状态部分当前只报告节点、场景和事件的可复现计数、状态迁移示例及异常边界；状态转移准确率和假完成率必须在未来有独立动作真值的受控序列上计算。")

    doc.add_heading("3.9 证据层级与可复现性约束", level=2)
    add_text(doc, "为避免把不同强度的证据写成同一层级，本文在方法阶段预先区分直接测量、抽样扩展、软件功能演示与未来验证四类结果。所有阈值、权重、输入尺寸、NMS设置、提示词版本和采用规则均随实验记录保存；独立测试开始后不再依据测试结果修改工作点。")
    caption(doc, "表4  论文中的证据层级及允许主张")
    add_table(doc, ["证据层级", "本文实例", "允许的结论", "不得推断"], [
        ["直接测量", "两套独立test的YOLO指标；399次Qwen耗时与token", "报告对应样本与设置下的观测值", "跨相机、跨工地或真机实时性"],
        ["分层抽样扩展", "400项Qwen样本扩展至4,108个中置信候选", "报告权重、抽样框和bootstrap区间", "把点估计写成精确总体计数"],
        ["软件功能演示", "3个Scene、10个实例和17条事件", "证明接口、状态机和溯源路径可运行", "机械臂抓取成功率或自动对应精度"],
        ["未来验证", "RGB D、ROS2、真机动作后重观测", "作为预注册实验设计", "写成已完成结果"],
    ], widths=[1.15, 2.2, 2.15, 1.8], font_size=7.8)

    doc.add_heading("4 实验设计", level=1)
    doc.add_heading("4.1 训练与测试设置", level=2)
    add_text(doc, "所有模型以640像素输入运行。模型C最终权重SHA 256为76511f0d3644726d0431428c1c7948791b24c847a4c2a823c7176c349faddd79。阈值开发只使用公开验证集和实验室验证集，独立测试集不参与模型选择、阈值选择、提示词修改或采用规则调整。公开测试集包含838张图像和17,684个Ultralytics有效GT实例；实验室测试集包含36张图像和107个实例。")

    doc.add_heading("4.2 独立Qwen测试", level=2)
    add_text(doc, "公开测试图在conf不小于0.01时生成30,800个候选。其中3,339个低于Tp，10,273个进入人工复核区间，4,108个进入Qwen区间，13,080个高置信直通。考虑云端成本，从0.40至0.50、0.50至0.60、0.60至0.70和0.70至0.80四个分层各按SHA 256固定排序抽取100项。400项来自247张图，不依据GT、类别对错、尺寸、来源或图像内容选择。每个候选均接受双图输入。")

    doc.add_heading("4.3 候选几何错误分解", level=2)
    add_text(doc, "在320乘320栅格上执行类别无关、最大基数、一对一的Mask IoU不小于0.50匹配。对4,108个中置信候选，额外计算掩膜纯度和完整度。纯度为预测掩膜与匹配GT交集占预测掩膜的比例，完整度为交集占GT掩膜的比例。这两个量只用于离线诊断，不进入在线路由，因为运行时没有GT掩膜。")
    add_equation(doc, "maskdiag", r"Q_i^{purity}=\frac{|P_i\cap G_j|}{|P_i|},\qquad Q_i^{completeness}=\frac{|P_i\cap G_j|}{|G_j|}", width=4.6)

    doc.add_heading("4.4 知识状态演示", level=2)
    add_text(doc, "从实验室数据中选取两张动作前后图像和一张低置信人工复核图像。脚本读取人工YOLO多边形标注，构建3个Scene、10个ObjectInstance和17条真实触发事件，其中DetectionEvent为15条、HumanReviewEvent为1条、SceneTransitionEvent为1条。示例不运行模型推理，0.90和0.50置信度为流程夹具，不作为模型测量。")

    doc.add_heading("5 结果", level=1)
    doc.add_heading("5.1 模型C的跨域实例分割表现", level=2)
    caption(doc, "表5  模型C在公开与实验室独立测试集上的实例分割结果")
    add_table(doc, ["测试域", "图像 实例", "Mask P", "Mask R", "Mask mAP50", "Mask mAP50 95"], [
        ["公开test", "838  17,684", "87.67%", "83.16%", "87.71%", "68.52%"],
        ["实验室test", "36  107", "98.50%", "95.36%", "99.50%", "92.37%"],
    ], widths=[1.05, 1.2, 0.95, 0.95, 1.05, 1.2])
    add_text(doc, "模型C相对模型A，实验室Mask mAP50 95由30.65%提高到92.37%，公开域由70.81%下降到68.52%。结果说明混合微调显著适配了同一实验室域，同时把公开域损失限制为2.29个百分点，但没有完全消除遗忘。实验室测试仅36张图，且metal、soft plastic和glass分别只有3、4和5个实例，因此不能据此推断新实验室、新相机或复杂堆叠条件下的普遍迁移能力。")
    caption(doc, "表6  模型C的逐类别Mask mAP50–95及实验室测试实例数")
    add_table(doc, ["类别", "公开test", "实验室test", "实验室实例"], [
        ["mineral aggregate", "0.715", "0.913", "24"],
        ["tile", "0.819", "0.949", "18"],
        ["wood", "0.679", "0.968", "15"],
        ["gypsum board", "0.886", "—", "0"],
        ["foam", "0.818", "0.984", "12"],
        ["metal", "0.499", "0.797", "3"],
        ["soft plastic", "0.529", "0.945", "4"],
        ["hard plastic", "0.634", "0.887", "12"],
        ["paperboard", "0.639", "0.975", "14"],
        ["glass", "0.633", "0.895", "5"],
    ], widths=[2.4, 1.3, 1.4, 1.2], font_size=8.3)
    add_text(doc, "公开域的主要薄弱类别是metal、soft plastic、hard plastic、paperboard和glass；实验室域虽然多数类别较高，但metal、soft plastic和glass的样本量过小。该分解说明后续优先级应是补充困难类别与改善实例几何，而不是仅依赖总体mAP或继续增加VLM类别描述。")

    doc.add_heading("5.2 验证集阈值结果", level=2)
    add_text(doc, "在验证开发样本中，Tr等于0.40和Ta等于0.80时得到279项自动接受，其中266项正确，自动接受精度为95.34%。在相同自动输出量下，比纯YOLO置信度排序多13项正确结果。该结果用于冻结工作点，不作为独立测试结论。")

    doc.add_heading("5.3 独立公开测试中的选择性复核", level=2)
    caption(doc, "表7  400项真实Qwen调用与分层扩展结果")
    add_table(doc, ["指标", "400项实测", "4,108项总体估计"], [
        ["定位有效候选", "237", "2,402  精确计数"],
        ["YOLO定位且分类正确", "188", "2,036  精确计数"],
        ["Qwen自动接受", "207", "2,201.05"],
        ["接受且正确", "129", "1,453.77"],
        ["端到端接受精度", "62.32%", "66.05%"],
        ["定位有效条件语义精度", "94.16%", "94.37%"],
        ["正确结果保留率", "68.62%", "71.40%"],
        ["错误候选拦截率", "63.21%", "63.93%"],
    ], widths=[2.7, 1.55, 2.15])
    add_text(doc, "400项中399项得到合法响应。分层bootstrap 10,000次后，端到端接受精度95%区间为59.78%至72.09%，定位有效条件语义精度为90.08%至97.97%。两者差异说明Qwen能够在定位有效候选上筛选较可靠的类别语义，但不能判断候选是否为唯一、完整且与GT有效对应的实例。")
    add_text(doc, "三阈值系统整体估计自动输出15,281.05项，其中13,829.77项正确，自动输出精度90.50%。相同数量的纯YOLO Top K有13,748项正确，精度89.97%。点估计增加81.77项正确结果，约0.53个百分点；然而Delta N at K的95%区间为负64.81至正219.32，跨过0。因此，当前证据只支持小幅正向趋势，不支持统计显著的总体性能提升。")

    doc.add_heading("5.4 调用成本与响应时间", level=2)
    add_text(doc, "399次成功调用共消耗691,662 token，其中输入631,752、输出59,910，平均每次1,733.49 token。平均响应时间为3.95秒，中位数3.93秒，P95为5.09秒。Qwen区间占Ci不小于Tp候选的14.96%，说明三阈值显著减少了调用范围；但在公开密集场景中，若对4,108项全部串行调用，估计需要约4.51小时，不能称为实时。实验室场景物体较少，实际调用量可能下降，但仍需在真机任务节拍下实测。")

    doc.add_heading("5.5 候选几何诊断", level=2)
    add_text(doc, "4,108个中置信候选中，2,402个满足一对一IoU匹配。匹配候选的纯度中位数为85.71%，完整度中位数为94.39%，IoU中位数为78.56%，表明掩膜通常覆盖目标主体，混入额外区域比严重漏掉主体更常见。1,706个未匹配候选包括742个重复候选、721个弱重叠候选和243个无重叠候选。")
    add_text(doc, "Qwen在400项样本中接受了70个未一对一匹配候选，其中40个为重复候选、24个为弱重叠、6个为无重叠。大量端到端错误并非VLM完全不理解材料类别，而是它看到了语义合理的真实物体或局部，却无法知道该候选在检测评价中属于重复输出或掩膜重叠不足。这一结果支持继续优化YOLO的NMS、实例去重和掩膜几何，而不支持继续堆叠类别描述或新增在线GT质量阈值。")

    doc.add_heading("5.6 知识状态更新示例", level=2)
    add_picture(doc, fig3, 7.25, "图4  人工移除目标的动作前后图像及SceneTransitionEvent证据边界")
    add_text(doc, "动作前图包含8个实例，动作后图包含5个持续对应实例。作者报告人工移除了硬塑料实例ins labexample 06，因此图谱创建manual removal类型的SceneTransitionEvent并把该实例的任务状态更新为completed，不创建PlanningEvent或ExecutionEvent，也不增加机器人尝试次数。与此同时，一个玻璃实例和一个纸板实例也未继续出现。由于缺少中间Scene和执行遥测，这两个消失不能归因于同一次操作。该异常被写入manifest，而不是从展示图中省略。")
    caption(doc, "表8  知识状态演示中的节点与事件计数")
    add_table(doc, ["对象", "数量", "证据性质"], [
        ["WasteCategory", "10", "当前长期知识种子"],
        ["Scene", "3", "两张前后图和一张复核图"],
        ["ObjectInstance", "10", "来自人工多边形标注"],
        ["DetectionEvent", "15", "流程夹具置信度 非模型实测"],
        ["HumanReviewEvent", "1", "人工确认低置信纸板"],
        ["SceneTransitionEvent", "1", "人工移除对应关系"],
        ["事件总数", "17", "功能与溯源演示"],
    ], widths=[2.2, 0.8, 3.5])
    add_text(doc, "该示例证明当前代码能够把场景、实例、类别关系和事件链写入统一图结构，并保留不能归因的变化。它不证明自动跨帧匹配准确率、机械臂抓取成功率或动作识别精度。")

    doc.add_heading("6 讨论", level=1)
    doc.add_heading("6.1 选择性VLM的真实作用", level=2)
    add_text(doc, "VLM的作用是对中置信候选进行语义确认，而不是生成新候选或修复掩膜。若VLM只确认不改类，其理论最优结果也不是提高Mask mAP，而是在保持较高输出可靠性的同时，从Ta以下区域恢复一部分正确YOLO结果并拦截错误结果。定位有效条件下94.37%的语义接受精度支持这一角色；端到端66.05%及同输出量增益区间跨0则说明，候选质量限制了它转化为系统级收益。")
    add_text(doc, "这一结论并不意味着VLM完全无用。纯YOLO在高阈值下具有较高精度但覆盖率下降，直接把阈值降到0.40又会引入大量错误。三阈值加VLM位于两者之间，为中置信结果提供第二种与置信度排序不同的语义证据。现阶段更科学的主张是高可靠选择性确认，而不是总体识别精度显著提升。")

    doc.add_heading("6.2 知识图谱解决的科学问题", level=2)
    add_text(doc, "知识图谱的贡献不是提高类别识别率，而是解决感知结果如何转化为可审计任务状态的问题。它统一回答四类查询：当前场景有哪些实例；实例的类别为何被接受或转人工；计划与执行针对哪个实例；动作后哪个观测使任务完成。事件溯源还能防止旧状态被新观测静默覆盖，并为未来规划器提供稳定接口。Pfitzner等在施工过程监测中展示了从连续图像到时空知识图谱的价值[3]；本文进一步把这种数据到知识的转换缩小到对象级分拣状态。")

    doc.add_heading("6.3 两阶段完成规则的意义", level=2)
    add_text(doc, "若把控制器success直接写成completed，系统可能在未夹住、运输中掉落或目标仍在原位时产生假完成。两阶段规则把ExecutionEvent success解释为动作尝试已执行，把SceneTransitionEvent removed解释为目标移除已被观测确认。对于当前小论文，这一机制主要证明系统状态逻辑没有把命令执行和物理结果混淆；对于未来真机，它可以直接承接ROS2执行反馈、跟踪ID、掩膜IoU、外观相似度和深度位置，而无需改变上层事件接口。")

    doc.add_heading("6.4 局限性", level=2)
    add_numbered(doc, [
        "公开数据含连续帧和来源标注误差。虽然InstSeg按序列隔离划分，仍可能存在同一实物在不同序列重复出现，且部分细小、边缘或密集实例难以人工辨认。",
        "模型C的实验室性能来自同一采集环境，测试集规模小且类别不均衡，不能证明广泛跨环境迁移。",
        "独立Qwen实验只抽样400个中置信候选，统计区间仍跨0。全量调用成本高，且历史V1提示词结果不能直接等同于当前V3提示词。",
        "VLM无法判断候选是否重复、掩膜是否与唯一GT有效匹配，也不能提高Mask mAP。候选几何仍由YOLO前端负责。",
        "动作后示例依赖人工对应关系，且前后图存在两个未归因消失实例。它只能展示数据模型和更新路径，不能验证自动动作结果识别。",
        "当前尚未接入D435i深度、ROS2真实执行和机械臂安全控制，因此不能报告三维抓取位姿、抓取成功率或现场自主运行。",
    ])

    doc.add_heading("6.5 对机械臂任务的工程含义", level=2)
    add_text(doc, "对机械臂而言，自动输出精度与自动覆盖率分别对应错误动作风险和人工介入频率。提高Ta可以减少错误直通，但会降低覆盖并增加VLM或人工处理；降低Tr会扩大VLM调用，却可能把定位无效候选交给语义模型。当前工作点不是安全阈值，而是验证集上两个自动分支达到约95%开发精度时的最低边界。规划器只应消费recognition status为accepted的实例，并继续检查风险、抓取先验和任务状态；review required实例不得直接生成执行命令。")
    add_text(doc, "知识图谱在这一链条中的作用是保持决策前提可查询：规划器可以读取对象由高置信YOLO还是Qwen一致确认、是否存在人工复核、当前是否已进入processing，以及何种动作后观测把它更新为completed。这样做不能替代控制安全，但能避免类别、执行和结果状态在系统集成时被混为一个布尔值。")

    doc.add_heading("6.6 后续实验优先级", level=2)
    add_numbered(doc, [
        "在固定V3提示词和现有阈值下，对一组未参与开发的候选进行V1与V3配对回归，确认删除decision字段没有改变Top 1分布。",
        "优先处理YOLO重复候选与弱重叠问题，并在相同独立测试协议下复测三阈值系统，而不是继续修改类别描述。",
        "固定相机、光照和工作台，每次只人工拿走一个已标记实例，采集Scene t、Scene t加1和一个未拿走的负对照，报告removed、still present和uncertain的状态转移混淆矩阵。",
        "真机接入后，把人工对应替换为实例跟踪、掩膜、外观和深度联合关联，并用ROS2执行日志创建ExecutionEvent；仍保留动作后重观测门控。",
    ])

    doc.add_heading("7 结论", level=1)
    add_text(doc, "本文提出面向建筑废弃物分拣的选择性感知复核与动态知识状态方法。模型C通过公开回放与实验室监督混合微调，在实验室测试集取得0.9237的Mask mAP50 95，同时公开域较模型A下降0.0229。验证集冻结的Tp等于0.02、Tr等于0.40、Ta等于0.80把快速YOLO与高成本Qwen分成互补路径。独立测试表明，Qwen在定位有效候选上的语义接受精度达到94.37%，三阈值仅调用14.96%的有效候选区间；然而同自动输出量的总体增益区间跨0，当前不能声称端到端显著优于纯YOLO。三层知识状态进一步把类别知识、实例状态和事件来源分开，并用SceneTransitionEvent避免把控制器成功等同于目标移除。当前工作证明的是可审计二维感知和状态更新原型，而不是机械臂抓取闭环。后续工作的关键不在于增加更多规则或提示词，而在于提高前端实例唯一性、完成固定场景的单目标状态转移实验，并用深度和执行遥测替代人工对应。")

    doc.add_heading("附录A 当前精简运行提示词V3", level=1)
    add_text(doc, "V3提示词用于后续新调用。已有700项验证缓存和400项独立测试仍属于V1响应，正式论文若把V3作为最终协议，应补充固定样本配对回归。", bold_lead="V3提示词用于后续新调用。")
    add_prompt_block(doc, "System prompt", [
        "You are a construction-waste visual verifier. Classify only the magenta-marked target.",
        "Image 1 shows its location in the whole scene; Image 2 is an expanded unmarked crop of the same target.",
        "Use visible evidence from the target, not nearby objects. Select one category from the supplied category set or unknown.",
        "Category descriptions show possible appearances, not mandatory features. Do not infer invisible composition, density, stiffness, or mechanical properties.",
        "If visible evidence is insufficient, use unknown. Return JSON only with exactly: top_1_class, top_2_class, evidence_for_top_1, evidence_against_top_1. Do not output confidence.",
    ])
    add_prompt_block(doc, "User prompt prefix", [
        "Identify the same marked target in both images. Category reference: [10类视觉描述JSON]"
    ])
    add_prompt_block(doc, "Output example", [
        '{"top_1_class":"hard_plastic","top_2_class":"metal","evidence_for_top_1":["shape-retaining curved pipe","smooth manufactured surface"],"evidence_against_top_1":[]}'
    ])

    doc.add_heading("参考文献", level=1)
    refs = [
        "[1] Wang Z, Li H, Yang X. Vision-based robotic system for on-site construction and demolition waste sorting and recycling. Journal of Building Engineering, 2020, 32: 101769. https://doi.org/10.1016/j.jobe.2020.101769.",
        "[2] Chen X, Huang H, Liu Y, et al. Robot for automatic waste sorting on construction sites. Automation in Construction, 2022, 141: 104387. https://doi.org/10.1016/j.autcon.2022.104387.",
        "[3] Pfitzner F, Braun A, Borrmann A. From data to knowledge: Construction process analysis through continuous image capturing, object detection, and knowledge graph creation. Automation in Construction, 2024, 164: 105451. https://doi.org/10.1016/j.autcon.2024.105451.",
        "[4] Tenorth M, Beetz M. KnowRob: Knowledge processing for autonomous personal robots. IEEE RSJ International Conference on Intelligent Robots and Systems, 2009.",
        "[5] Rosinol A, Gupta A, Abate M, Shi J, Carlone L. 3D Dynamic Scene Graphs: Actionable Spatial Perception with Places, Objects, and Humans. arXiv:2002.06289, 2020.",
        "[6] Wu S C, Wald J, Tateno K, Navab N, Tombari F. SceneGraphFusion: Incremental 3D Scene Graph Prediction from RGB-D Sequences. Proceedings of CVPR, 2021.",
        "[7] Hughes N, Chang Y, Carlone L. Hydra: A Real-time Spatial Perception System for 3D Scene Graph Construction and Optimization. Robotics: Science and Systems, 2022.",
        "[8] Wu S C, Tateno K, Navab N, Tombari F. Incremental 3D Semantic Scene Graph Prediction from RGB Sequences. Proceedings of CVPR, 2023.",
        "[9] Gu Q, Kuwajerwala A, Morin S, et al. ConceptGraphs: Open-Vocabulary 3D Scene Graphs for Perception and Planning. arXiv:2309.16650, 2023.",
        "[10] Ekpo D, Levy M, Suri S, et al. VeriGraph: Scene Graphs for Execution Verifiable Robot Planning. arXiv:2411.10446, accepted by ICRA 2026.",
        "[11] Wörgötter F, Ziaeetabar F, Pfeiffer S, et al. Humans Predict Action using Grammar-like Structures. Scientific Reports, 2020, 10: 3999. https://doi.org/10.1038/s41598-020-60923-5.",
        "[12] Geifman Y, El-Yaniv R. Selective Classification for Deep Neural Networks. Advances in Neural Information Processing Systems, 2017, 30: 4878–4887.",
        "[13] Geifman Y, El-Yaniv R. SelectiveNet: A Deep Neural Network with an Integrated Reject Option. Proceedings of the 36th International Conference on Machine Learning, PMLR 97, 2019: 2151–2159.",
    ]
    for ref in refs:
        p = doc.add_paragraph()
        p.paragraph_format.first_line_indent = Cm(-0.7)
        p.paragraph_format.left_indent = Cm(0.7)
        p.paragraph_format.line_spacing = 1.15
        p.paragraph_format.space_after = Pt(4)
        r = p.add_run(ref)
        set_run_font(r, size=9)

    doc.core_properties.title = "面向建筑废弃物机器人分拣的选择性感知复核与动态知识状态方法"
    doc.core_properties.subject = "中文论文初稿"
    doc.core_properties.author = "待补充"
    doc.core_properties.keywords = "construction waste, instance segmentation, VLM, knowledge graph, event sourcing"
    doc.save(OUT)
    print(OUT)


if __name__ == "__main__":
    build()
