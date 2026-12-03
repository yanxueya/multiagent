from __future__ import annotations

from pathlib import Path
from typing import Iterable, Sequence

from PIL import Image, ImageDraw, ImageFont

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "paper_experiments" / "docs" / "YOLO_VLM三阈值确定全过程与证据汇编_20260924.docx"
FIG_DIR = ROOT / "paper_experiments" / "figures" / "three_threshold_history_20260924"
FIG_DIR.mkdir(parents=True, exist_ok=True)

BLUE = "1F4E79"
MID_BLUE = "D9EAF7"
LIGHT_BLUE = "EEF5FA"
ORANGE = "C65911"
GREEN = "548235"
RED = "C00000"
GRAY = "666666"
LIGHT_GRAY = "F2F2F2"
WHITE = "FFFFFF"


def find_font() -> str:
    candidates = [
        Path(r"C:\Windows\Fonts\msyh.ttc"),
        Path(r"C:\Windows\Fonts\simhei.ttf"),
        Path(r"C:\Windows\Fonts\simsun.ttc"),
    ]
    for p in candidates:
        if p.exists():
            return str(p)
    raise FileNotFoundError("No Chinese font found under C:\\Windows\\Fonts")


FONT_PATH = find_font()


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=70, start=85, bottom=70, end=85) -> None:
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


def set_cell_width(cell, cm: float) -> None:
    cell.width = Cm(cm)
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_w = tc_pr.find(qn("w:tcW"))
    if tc_w is None:
        tc_w = OxmlElement("w:tcW")
        tc_pr.append(tc_w)
    tc_w.set(qn("w:w"), str(int(Cm(cm).twips)))
    tc_w.set(qn("w:type"), "dxa")


def add_page_number(paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = paragraph.add_run("第 ")
    fld_char1 = OxmlElement("w:fldChar")
    fld_char1.set(qn("w:fldCharType"), "begin")
    instr_text = OxmlElement("w:instrText")
    instr_text.set(qn("xml:space"), "preserve")
    instr_text.text = "PAGE"
    fld_char2 = OxmlElement("w:fldChar")
    fld_char2.set(qn("w:fldCharType"), "end")
    run._r.append(fld_char1)
    run._r.append(instr_text)
    run._r.append(fld_char2)
    paragraph.add_run(" 页")


def set_run_font(run, east="宋体", west="Arial", size=10.5, bold=None, color=None, italic=None):
    run.font.name = west
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), east)
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), west)
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), west)
    run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def add_body(doc: Document, text: str, *, bold_prefix: str | None = None, indent=True, space_after=4, keep=False):
    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = 1.35
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.first_line_indent = Cm(0.74) if indent else None
    p.paragraph_format.keep_with_next = keep
    if bold_prefix and text.startswith(bold_prefix):
        r1 = p.add_run(bold_prefix)
        set_run_font(r1, bold=True)
        r2 = p.add_run(text[len(bold_prefix):])
        set_run_font(r2)
    else:
        r = p.add_run(text)
        set_run_font(r)
    return p


def add_bullet(doc: Document, text: str, level=0):
    p = doc.add_paragraph(style="List Bullet" if level == 0 else "List Bullet 2")
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.25
    for r in p.runs:
        set_run_font(r)
    if not p.runs:
        set_run_font(p.add_run(text))
    else:
        p.runs[0].text = text
    return p


def add_numbered(doc: Document, text: str):
    p = doc.add_paragraph(style="List Number")
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.25
    if p.runs:
        p.runs[0].text = text
        set_run_font(p.runs[0])
    else:
        set_run_font(p.add_run(text))
    return p


def add_heading(doc: Document, text: str, level=1):
    p = doc.add_heading(text, level=level)
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_before = Pt(10 if level == 1 else 7)
    p.paragraph_format.space_after = Pt(4)
    for r in p.runs:
        set_run_font(r, east="微软雅黑", west="Arial", size={1: 15, 2: 12.5, 3: 11}[level], bold=True, color=BLUE if level < 3 else "333333")
    return p


def add_equation(doc: Document, text: str):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(6)
    r = p.add_run(text)
    set_run_font(r, east="Cambria Math", west="Cambria Math", size=11.5, italic=True)
    return p


def add_table(doc: Document, headers: Sequence[str], rows: Iterable[Sequence[object]], widths: Sequence[float] | None = None,
              font_size=8.7, header_fill=BLUE, first_col_fill=None):
    rows = list(rows)
    if widths and sum(widths) > 16.0:
        scale = 16.0 / sum(widths)
        widths = [w * scale for w in widths]
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    table.autofit = False
    hdr = table.rows[0]
    set_repeat_table_header(hdr)
    for j, h in enumerate(headers):
        cell = hdr.cells[j]
        cell.text = str(h)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        set_cell_shading(cell, header_fill)
        set_cell_margins(cell)
        if widths:
            set_cell_width(cell, widths[j])
        for p in cell.paragraphs:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(0)
            for r in p.runs:
                set_run_font(r, east="微软雅黑", size=font_size, bold=True, color=WHITE)
    for i, row in enumerate(rows):
        cells = table.add_row().cells
        for j, value in enumerate(row):
            cell = cells[j]
            cell.text = str(value)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            set_cell_margins(cell)
            if widths:
                set_cell_width(cell, widths[j])
            if i % 2 == 1:
                set_cell_shading(cell, "F8FAFC")
            if first_col_fill and j == 0:
                set_cell_shading(cell, first_col_fill)
            for p in cell.paragraphs:
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.05
                if j > 0 and len(str(value)) < 22:
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for r in p.runs:
                    set_run_font(r, size=font_size)
    doc.add_paragraph().paragraph_format.space_after = Pt(1)
    return table


def add_caption(doc: Document, text: str):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(7)
    r = p.add_run(text)
    set_run_font(r, size=9, color=GRAY)
    return p


def add_source(doc: Document, text: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(3)
    r = p.add_run("证据文件：" + text)
    set_run_font(r, size=8.3, color=GRAY)
    return p


def add_status_box(doc: Document, label: str, text: str, color: str):
    table = doc.add_table(rows=1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    table.autofit = False
    set_cell_width(table.cell(0, 0), 2.4)
    set_cell_width(table.cell(0, 1), 13.6)
    set_cell_shading(table.cell(0, 0), color)
    set_cell_shading(table.cell(0, 1), "F8FAFC")
    table.cell(0, 0).text = label
    table.cell(0, 1).text = text
    for j, cell in enumerate(table.rows[0].cells):
        set_cell_margins(cell, top=95, bottom=95)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        for p in cell.paragraphs:
            p.paragraph_format.space_after = Pt(0)
            for r in p.runs:
                set_run_font(r, east="微软雅黑" if j == 0 else "宋体", size=9.2, bold=(j == 0), color=WHITE if j == 0 else "222222")
    doc.add_paragraph().paragraph_format.space_after = Pt(1)


def make_bootstrap_figure() -> Path:
    path = FIG_DIR / "image_cluster_bootstrap_explained.png"
    canvas = Image.new("RGB", (2400, 760), "white")
    draw = ImageDraw.Draw(canvas)
    title = ImageFont.truetype(FONT_PATH, 38)
    body = ImageFont.truetype(FONT_PATH, 29)
    small = ImageFont.truetype(FONT_PATH, 24)
    colors = ["#2E75B6", "#ED7D31", "#70AD47"]
    draw.text((120, 25), "① 原始验证集：同图候选相关", fill="#1F4E79", font=title)
    clusters = [("图像A", 70, 180, 3), ("图像B", 335, 180, 2), ("图像C", 600, 180, 4)]
    for idx, (name, x, y, n) in enumerate(clusters):
        draw.rounded_rectangle((x, y, x+220, y+360), radius=20, outline=colors[idx], width=6)
        draw.text((x+66, y+18), name, fill=colors[idx], font=body)
        for j in range(n):
            cx = x + 70 + (j % 2) * 90
            cy = y + 110 + (j // 2) * 115
            draw.ellipse((cx-24, cy-24, cx+24, cy+24), fill=colors[idx], outline="white", width=4)
    draw.text((110, 580), "候选共享背景、光照、遮挡，不能视为完全独立", fill="#555555", font=small)

    draw.line((900, 360, 1080, 360), fill="#777777", width=7)
    draw.polygon([(1080, 360), (1035, 334), (1035, 386)], fill="#777777")
    draw.text((1030, 25), "② 一次簇抽样", fill="#1F4E79", font=title)
    draw.text((1060, 190), "抽取：B、B、C", fill="#1F4E79", font=ImageFont.truetype(FONT_PATH, 42))
    draw.text((1050, 285), "B内全部候选整体重复两次\nC内全部候选整体进入\nA本次不进入", fill="#333333", font=body, spacing=18)

    draw.line((1570, 360, 1740, 360), fill="#777777", width=7)
    draw.polygon([(1740, 360), (1695, 334), (1695, 386)], fill="#777777")
    draw.text((1690, 25), "③ 重复2,000次", fill="#1F4E79", font=title)
    base_x, base_y = 1770, 570
    heights = [60, 110, 190, 330, 250, 150, 80]
    for i, h in enumerate(heights):
        x1 = base_x + i*75
        draw.rectangle((x1, base_y-h, x1+55, base_y), fill="#5B9BD5", outline="white")
    zero_x = base_x + 105
    draw.line((zero_x, 165, zero_x, 605), fill="#C00000", width=5)
    draw.text((1760, 625), "取统计量的2.5%与97.5%分位数", fill="#333333", font=body)
    draw.text((1885, 130), "得到95%图像簇\nbootstrap区间", fill="#548235", font=body, spacing=12)
    canvas.save(path, quality=95)
    return path


def make_model_compare_figure() -> Path:
    path = FIG_DIR / "qwen_glm_fixed_geometry_compare.png"
    labels = ["接受精度", "正确保留率", "错误拦截率", "系统自动精度"]
    qwen = [96.00, 88.89, 75.00, 94.15]
    glm = [100.00, 59.26, 100.00, 94.35]
    canvas = Image.new("RGB", (1800, 900), "white")
    draw = ImageDraw.Draw(canvas)
    title = ImageFont.truetype(FONT_PATH, 42)
    body = ImageFont.truetype(FONT_PATH, 30)
    small = ImageFont.truetype(FONT_PATH, 25)
    draw.text((260, 25), "固定尺寸、0.80–0.85区间的模型敏感性（31项）", fill="#1F4E79", font=title)
    left, top, right, bottom = 150, 130, 1720, 720
    draw.line((left, bottom, right, bottom), fill="#333333", width=3)
    draw.line((left, top, left, bottom), fill="#333333", width=3)
    for pct in (0, 25, 50, 75, 100):
        y = bottom - int((pct/105)*(bottom-top))
        draw.line((left, y, right, y), fill="#E0E0E0", width=2)
        draw.text((70, y-16), str(pct), fill="#555555", font=small)
    group_w = 360
    for i, label in enumerate(labels):
        cx = left + 190 + i*group_w
        for dx, val, color in [(-55, qwen[i], "#4472C4"), (55, glm[i], "#ED7D31")]:
            h = int((val/105)*(bottom-top))
            draw.rectangle((cx+dx-42, bottom-h, cx+dx+42, bottom), fill=color)
            draw.text((cx+dx-38, bottom-h-38), f"{val:.1f}", fill="#333333", font=small)
        bbox = draw.textbbox((0,0), label, font=body)
        draw.text((cx-(bbox[2]-bbox[0])/2, bottom+30), label, fill="#333333", font=body)
    draw.rectangle((260, 795, 300, 830), fill="#4472C4")
    draw.text((315, 790), "Qwen3.8-Max", fill="#333333", font=body)
    draw.rectangle((700, 795, 740, 830), fill="#ED7D31")
    draw.text((755, 790), "GLM-4.5V", fill="#333333", font=body)
    canvas.save(path, quality=95)
    return path


def make_prb0502_composite() -> Path:
    full_path = ROOT / "artifacts" / "waste10_full_C_vlm_probability_recalibration_20260923" / "pairs" / "PRB0502_full.jpg"
    crop_path = ROOT / "artifacts" / "waste10_full_C_vlm_probability_recalibration_20260923" / "pairs" / "PRB0502_crop.jpg"
    out = FIG_DIR / "PRB0502_matching_diagnostic.png"
    full = Image.open(full_path).convert("RGB")
    crop = Image.open(crop_path).convert("RGB").resize((520, 520))
    canvas = Image.new("RGB", (1500, 670), "white")
    full.thumbnail((900, 560))
    canvas.paste(full, (35, 75))
    canvas.paste(crop, (950, 75))
    draw = ImageDraw.Draw(canvas)
    font_title = ImageFont.truetype(FONT_PATH, 30)
    font_body = ImageFont.truetype(FONT_PATH, 23)
    draw.text((35, 18), "PRB0502：候选—GT一对一匹配口径会改变‘正确/错误’标签", fill="#1F4E79", font=font_title)
    draw.text((45, 610), "整图：紫色轮廓为待复核候选；YOLO=metal，c=0.849", fill="#333333", font=font_body)
    draw.text((955, 610), "扩展裁剪：目标清晰，Qwen支持 metal", fill="#333333", font=font_body)
    canvas.save(out, quality=95)
    return out


def make_historical_curve_banner() -> Path:
    src = ROOT / "artifacts" / "waste10_full_C_vlm_threshold_calibration_20260923" / "threshold_curve_frozen_development.png"
    out = FIG_DIR / "historical_withdrawn_threshold_curve.png"
    im = Image.open(src).convert("RGB")
    banner_h = 110
    canvas = Image.new("RGB", (im.width, im.height + banner_h), "white")
    canvas.paste(im, (0, banner_h))
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.truetype(FONT_PATH, 46)
    draw.rectangle((0, 0, im.width, banner_h), fill="#FFF2CC")
    draw.text((45, 25), "历史图（‘已冻结’表述已撤回）：用于展示当时的曲线证据，不代表当前最终阈值", fill="#9C5700", font=font)
    canvas.save(out, quality=95)
    return out


def style_document(doc: Document) -> None:
    sec = doc.sections[0]
    sec.page_width = Inches(8.5)
    sec.page_height = Inches(11)
    sec.top_margin = Cm(2.0)
    sec.bottom_margin = Cm(1.8)
    sec.left_margin = Cm(2.1)
    sec.right_margin = Cm(2.0)
    sec.header_distance = Cm(0.8)
    sec.footer_distance = Cm(0.8)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Arial"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    normal.font.size = Pt(10.5)
    normal.paragraph_format.line_spacing = 1.35
    normal.paragraph_format.space_after = Pt(4)

    for name, size in (("Title", 22), ("Heading 1", 15), ("Heading 2", 12.5), ("Heading 3", 11)):
        st = styles[name]
        st.font.name = "Arial"
        st._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = RGBColor.from_string(BLUE if name != "Heading 3" else "333333")

    header = sec.header
    p = header.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = p.add_run("YOLO–VLM三阈值实验证据汇编  |  2026-09-24")
    set_run_font(r, size=8.5, color=GRAY)
    pPr = p._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "3")
    bottom.set(qn("w:color"), "B4C6E7")
    borders.append(bottom)
    pPr.append(borders)
    footer = sec.footer
    add_page_number(footer.paragraphs[0])
    for r in footer.paragraphs[0].runs:
        set_run_font(r, size=8.5, color=GRAY)


def add_title_page(doc: Document) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(76)
    p.paragraph_format.space_after = Pt(18)
    r = p.add_run("YOLO–VLM三阈值确定全过程\n与证据汇编")
    set_run_font(r, east="微软雅黑", west="Arial", size=24, bold=True, color=BLUE)
    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p2.add_run("从 brick/concrete 分设的11类阶段，到 mineral_aggregate 合并后的10类模型C")
    set_run_font(r, east="微软雅黑", size=13, color="44546A")
    p2.paragraph_format.space_after = Pt(38)

    add_status_box(doc, "文档目的", "完整追溯阈值如何提出、验证、撤回与重新确定；保留失败实验和证据边界，避免论文选择性报告。", BLUE)
    add_status_box(doc, "最新状态", "固定尺寸适用条件后，验证集开发工作点暂定为 Tp=0.02、Tr=0.80、Ta=0.85；尚未经过一次性独立测试确认。", GREEN)
    add_status_box(doc, "关键边界", "Qwen只确认YOLO类别，不改类别、不改掩膜。三阈值衡量的是候选路由与自动接受可靠性，不能直接提高分割mAP。", ORANGE)

    p3 = doc.add_paragraph()
    p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p3.paragraph_format.space_before = Pt(70)
    r = p3.add_run("动态建筑废弃物感知与知识图谱项目\n版本：2026-09-24")
    set_run_font(r, size=10.5, color=GRAY)
    doc.add_page_break()


def add_toc(doc: Document) -> None:
    add_heading(doc, "内容索引", 1)
    items = [
        "1  图像簇 bootstrap 区间：含义、算法与解释边界",
        "2  三阈值的职责、评价口径与图像证据",
        "3  11类阶段：从旧默认值到首次验证集工作点",
        "4  类别合并：brick/concrete → mineral_aggregate",
        "5  10类新模型C：重校准、失败诊断与规则修正",
        "6  固定尺寸后的最新阈值选择与VLM模型敏感性",
        "7  全部尝试的统一时间线与状态判定",
        "8  当前可用于论文的表述、不可主张事项与下一步",
        "附录A  关键阈值表",
        "附录B  图像及文件证据索引",
    ]
    for item in items:
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.5)
        p.paragraph_format.space_after = Pt(3)
        r = p.add_run(item)
        set_run_font(r, size=10.5)
    add_body(doc, "说明：本报告按实验发生顺序保留历史结果。‘历史工作点’‘诊断值’与‘最新开发工作点’具有不同证据等级，不能跨阶段直接比较数值。", indent=False)
    doc.add_page_break()


def build_doc() -> Path:
    bootstrap_fig = make_bootstrap_figure()
    model_compare_fig = make_model_compare_figure()
    prb_fig = make_prb0502_composite()
    old_curve_fig = make_historical_curve_banner()

    doc = Document()
    style_document(doc)
    doc.core_properties.title = "YOLO–VLM三阈值确定全过程与证据汇编"
    doc.core_properties.subject = "建筑废弃物实例分割与选择性VLM复核阈值历史"
    doc.core_properties.author = "dynamic-waste-kg project"
    doc.core_properties.keywords = "YOLO, VLM, 三阈值, bootstrap, 建筑废弃物, 实例分割"

    add_title_page(doc)
    add_toc(doc)

    add_heading(doc, "1 图像簇 bootstrap 区间：它到底是什么", 1)
    add_body(doc, "图像簇 bootstrap 区间是一种在不假设候选实例彼此独立的前提下，估计结果波动范围的方法。当前一张建筑废弃物图像常含多个候选，它们共享背景、光照、拍摄角度和遮挡关系；若把每个候选当成独立样本，会人为放大有效样本量，使区间过窄。")
    add_heading(doc, "1.1 为什么按图像成簇", 2)
    add_body(doc, "设验证集共有 B 张图像，第 b 张图像含 n_b 个候选。一次重采样不是从全部候选中逐个抽取，而是从 B 张图像中有放回地抽取 B 个图像编号。某张图像被抽中时，该图中的全部候选共同进入本次样本；若同一图像被抽中两次，其候选整体重复两次。")
    add_equation(doc, "D* = {图像簇 b₁*, b₂*, …, bᴮ*}，bⱼ* 从 {1,…,B} 中有放回抽取")
    doc.add_picture(str(bootstrap_fig), width=Cm(16.0))
    add_caption(doc, "图1  图像簇 bootstrap 的重采样逻辑。候选始终随所属图像整体进入或离开样本。")
    add_heading(doc, "1.2 区间如何形成", 2)
    add_numbered(doc, "固定候选、匹配规则、几何适用规则、VLM响应和阈值方案。")
    add_numbered(doc, "按图像簇有放回重采样；在每次重采样中重新计算策略正确数与同覆盖量YOLO Top-K正确数。")
    add_numbered(doc, "重复2,000次；将 ΔN@K 的2.5%和97.5%分位数作为95%图像簇 bootstrap 区间。")
    add_equation(doc, "ΔN@K = N⁺(YOLO+VLM，接受K项) − N⁺(YOLO置信度Top-K)")
    add_body(doc, "例如最新固定尺寸实验中，Tr=0.80、Ta=0.85时，ΔN@K的点估计为+99.4，95%图像簇区间为[+47.0,+151.9]。其含义是：在当前验证图像总体内按图像重采样时，VLM选择相对同数量YOLO的正确输出增量仍保持为正。")
    add_heading(doc, "1.3 不能怎样解释", 2)
    add_bullet(doc, "它不是“未来新场景一定有95%概率落在此区间”的保证。")
    add_bullet(doc, "它只反映当前验证集内部的抽样波动，不能消除验证集被反复用于开发造成的选择偏差。")
    add_bullet(doc, "InstSeg连续帧中同一实物跨多张图重复；按图像聚类仍把相邻帧当作不同簇。若有可靠序列ID，正式论文最好再报告序列簇/实物簇bootstrap。")
    add_bullet(doc, "若区间跨0，只能说正负方向不稳定；不能依据正的点估计宣称VLM有效。区间整体大于0才是当前验证集内较强的内部证据。")
    add_status_box(doc, "一句话", "图像簇 bootstrap 是把“图像”当作抽样单位的内部不确定性区间；它比候选级bootstrap严谨，但仍不是跨背景泛化证明。", BLUE)

    add_heading(doc, "2 三阈值的职责、评价口径与图像证据", 1)
    add_heading(doc, "2.1 三个阈值分别回答三个问题", 2)
    add_table(doc, ["阈值", "问题", "当前含义", "不应承担的任务"], [
        ("Tₚ", "候选是否保留", "低于Tₚ不进入自动识别输出；通过候选召回与冗余候选权衡", "不判断类别是否正确"),
        ("Tᵣ", "候选是否进入VLM", "Tᵣ≤C<Tₐ且满足尺寸适用规则时调用VLM", "不能修复错误mask或重复候选"),
        ("Tₐ", "是否跳过VLM", "C≥Tₐ时直接接受YOLO类别", "不是安全概率，也不是跨域保证"),
    ], widths=[1.5, 3.1, 6.0, 5.0], font_size=9)
    add_equation(doc, "Tₚ < Tᵣ < Tₐ")
    add_heading(doc, "2.2 当前只确认规则", 2)
    add_body(doc, "VLM不接收YOLO类别提示，读取原图标记图与扩展裁剪图；仅当VLM输出 supported 且Top-1类别与YOLO类别相同，程序才接受原YOLO类别。冲突、ambiguous、unknown、解析失败和调用失败均进入 review_required。VLM不改写类别，也不改变掩膜。")
    add_equation(doc, "aᵢ = 1[VLMᵢ=supported 且 cᵢⱽᴸᴹ=cᵢʸᴼᴸᴼ]")
    add_heading(doc, "2.3 匹配口径为何决定阈值结果", 2)
    add_body(doc, "候选是否正确必须先解决“它对应哪个GT实例”。项目后期发现，最大基数一对一匹配可能把同一个GT分给较低置信候选，使较高置信且掩膜更好的候选被标成未匹配。阈值搜索若沿用这种标签，会把匹配算法误差当成VLM或YOLO错误。最新口径对每个策略最终接受集合重新执行类别无关、置信度优先、mask IoU≥0.50的一对一配对，再核对类别。")
    doc.add_picture(str(prb_fig), width=Cm(16.1))
    add_caption(doc, "图2  PRB0502匹配诊断实例。旧最大基数匹配把GT分给较低置信候选，导致该清晰metal候选被错误记为未匹配。")
    add_source(doc, "artifacts/waste10_full_C_vlm_probability_recalibration_20260923/pairs/PRB0502_*.jpg")
    add_heading(doc, "2.4 固定尺寸适用规则", 2)
    add_equation(doc, "Gᵢ = 1[sᵢ≥64  或  (qᵢ≥3 且 lᵢ≥128 且 Aᵢᵐ≥1024)]")
    add_body(doc, "其中sᵢ、lᵢ分别为640输入尺度下的短边和长边，qᵢ=lᵢ/sᵢ，Aᵢᵐ为预测mask面积。该规则只判断RGB裁剪是否具有基本语义可辨性：常规目标短边至少64 px；细长金属、塑料管和木条通过长宽比、长边与mask面积例外保留。它不是额外的第四阈值，也不写入三阈值路由，不代表真实物理可抓取性。")
    doc.add_page_break()

    add_heading(doc, "3 11类阶段：从旧默认值到首次验证集工作点", 1)
    add_body(doc, "初期类别为 concrete、brick、tile、wood、gypsum_board、foam、metal、soft_plastic、hard_plastic、paperboard、glass，共11类。brick与concrete仍分开，InstSeg的aggregate却被整体映射到concrete，类别边界后来被证明不一致。以下结果均属于这一阶段，除非特别说明。")

    add_heading(doc, "3.1 旧默认路由：0.05 / 0.30 / 0.85", 2)
    add_status_box(doc, "已归档", "这是早期流程默认值，不是验证集统计选择。旧流程还包含glass/gypsum_board强制复核、属性一致性和融合门槛，内部参数不止三个。", RED)
    add_body(doc, "该阶段的主要价值是跑通YOLO→双图VLM→KG/程序裁决流程；它不能用于论文中声称阈值由实验得到。随后项目取消类别例外，固定为VLM只确认YOLO类别，阈值才具备可比较含义。")
    add_source(doc, "paper_experiments/docs/complete_example_P03_20260910_zh.md；three_threshold_freeze_draft_20260908_zh.md")

    add_heading(doc, "3.2 六图视觉充分性预试验：尺寸比Top1–Top2分差更有用", 2)
    add_table(doc, ["短边@640", "候选", "匹配GT", "VLM分类正确/匹配", "未明确支持"], [
        ("8–16", 4, 1, "1/1", 2),
        ("16–32", 23, 12, "8/12", 11),
        ("32–64", 52, 37, "25/37", 23),
        ("≥64", 65, 62, "47/62", 6),
    ], widths=[2.7, 2.4, 2.6, 4.0, 3.0])
    add_body(doc, "在144个候选中，YOLO置信度与Top1–Top2分差的Pearson相关系数为0.9941，分差几乎只是置信度的重复表达；一个错误候选的分差仍达到0.6707，说明分差并不能稳定识别语义冲突。短边小于32 px时，定位和视觉充分性显著恶化；但细长物体并非自动无效。这个预试验形成了后续“短边64＋细长例外”的方向。")
    add_source(doc, "paper_experiments/docs/visual_sufficiency_research_and_probe_20260914_zh.md")

    add_heading(doc, "3.3 中置信100项人工审核：0.30–0.85", 2)
    add_body(doc, "从268个满足短边≥64 px、0.30≤C<0.85的候选中，按固定SHA顺序抽取100项，审核时隐藏YOLO类别、置信度、GT与VLM结果。97项定位有效、87项单目标、100项视觉充分，76项同时满足共同资格；YOLO在这76项上为48/76（63.16%）。但72项来自InstSeg mix05/mix08，且包含连续帧和重复实物，候选不是独立样本。")
    sheet = ROOT / "artifacts" / "medium_confidence_human_audit100_20260915" / "sheets" / "sheet_01.jpg"
    doc.add_picture(str(sheet), width=Cm(15.2))
    add_caption(doc, "图3  中置信人工审核表实例：左侧为整图与预测mask，右侧为目标裁剪。图中同时展示细长目标、边缘目标和裁剪混入问题。")
    add_source(doc, "artifacts/medium_confidence_human_audit100_20260915/sheets/sheet_01.jpg")

    add_heading(doc, "3.4 直接接受阈值Ta的100项分层实验", 2)
    add_table(doc, ["置信档", "审核/可分类", "YOLO正确", "可分类准确率", "关键问题"], [
        ("[0.80,0.85)", "25/21", 19, "90.48%", "样本少"),
        ("[0.85,0.90)", "25/22", 16, "72.73%", "重复软塑料实体影响大"),
        ("[0.90,0.95)", "25/22", 20, "90.91%", "非严格单调"),
        ("[0.95,1.00]", "25/22", 19, "86.36%", "覆盖骤降"),
    ], widths=[3.0, 3.0, 2.5, 3.2, 4.0])
    add_body(doc, "逐帧口径最初使Ta=0.90看似最好：0.90以上39/44正确（88.64%），覆盖高置信总体90.89%；Ta=0.95仅19/22正确且覆盖降至46.94%。但9个错误来自同一透明柔性塑料实体的重复帧。压缩该实体后，Ta=0.85与Ta=0.90的优势消失；沿用原始hard_plastic标签时，两者均为95.45%。结论是0.85与0.90都只能作为候选，不能由这100项唯一确定。")
    add_status_box(doc, "阶段工作点", "曾采用 Tp=0.05、Tr=0.45、Ta=0.90；随后因重复实体敏感性和更完整验证而废止。", ORANGE)
    add_source(doc, "paper_experiments/docs/high_confidence_ta_audit100_result_20260915_zh.md")

    add_heading(doc, "3.5 0.25 / 0.30 / 0.85 的工程冻结尝试", 2)
    add_body(doc, "随后协议以“候选召回损失不超过约1个百分点”和“接受精度目标95%”作工程取舍，曾记录Tp=0.25、Tr=0.30、Ta=0.85。现有文档后来被重写为0.10/0.20/0.80版本，README仍保留早期0.25/0.30/0.85条目，说明当时存在版本漂移。可核验的缓存扫描只覆盖0.30–0.85的176项审核观察：Tr=0.30与0.45均会接受部分人工不合格候选，因此该工程冻结没有形成可靠的全验证集证据。")
    add_status_box(doc, "证据等级", "保留为阈值演化史，不能作为论文主结果；它说明为什么后续改为逐阈值分别定义指标，而不是使用一个经验三元组。", RED)
    add_source(doc, "paper_experiments/docs/three_threshold_selection_protocol_zh.md；three_threshold_cache_scan_20260915_zh.md；paper_experiments/docs/README.md")

    add_heading(doc, "3.6 首次完整验证集选择：0.10 / 0.20 / 0.80", 2)
    add_body(doc, "在797张公开val、2,287个可操作GT、3,439个C≥0.01候选上，按mask IoU≥0.50进行类别无关一对一固定匹配；Qwen3.8-Max双图输入，509份响应完备。三个阈值分开确定。")
    add_table(doc, ["候选阈值", "候选数", "匹配GT", "候选召回"], [
        ("0.01", 3439, 2234, "97.683%"), ("0.03", 3219, 2233, "97.639%"),
        ("0.05", 3137, 2232, "97.595%"), ("0.075", 3079, 2231, "97.551%"),
        ("0.10", 3043, 2231, "97.551%"), ("0.15", 3010, 2229, "97.464%"),
        ("0.20", 2974, 2224, "97.245%"), ("0.25", 2940, 2218, "96.983%"),
        ("0.30", 2910, 2214, "96.808%"),
    ], widths=[3.0, 3.5, 3.5, 4.0])
    add_body(doc, "Tp=0.10：相对0.01减少396个候选，只损失3个GT匹配（0.131个百分点）；再提高阈值后，单位候选削减对应的召回损失开始增大。Tr=0.20：0.10–0.15的33个额外候选只贡献2个匹配，0.15–0.20的36个只贡献5个匹配；这些候选的主要问题是定位，不适合让VLM自动确认。Ta=0.80：在已有效定位候选中，条件类别准确率从0.70的99.073%升至0.80的99.435%，继续到0.85仅增至99.522%，收益明显递减。")
    add_table(doc, ["方案", "自动接受", "正确", "接受精度", "正确GT召回", "Qwen调用"], [
        ("纯YOLO C≥0.20", 2974, 2166, "72.831%", "94.709%", 0),
        ("纯YOLO C≥0.80", 2712, 2113, "77.913%", "92.392%", 0),
        ("同输出量YOLO Top-2842", 2842, 2148, "75.581%", "93.922%", 0),
        ("0.10/0.20/0.80+Qwen", 2842, 2152, "75.721%", "94.097%", 262),
    ], widths=[5.1, 2.4, 2.3, 2.8, 2.8, 2.3], font_size=8.4)
    add_body(doc, "相同输出量下只增加4个正确实例，接受精度增加0.140个百分点。130个Qwen确认项中按严格GT匹配仅39项正确，91项多为未匹配、重复或定位不合格候选。这一步第一次证明：阈值可以系统确定，但语义复核不能替代定位质量。")
    add_status_box(doc, "历史正式点", "Tp=0.10、Tr=0.20、Ta=0.80是旧11类模型C的验证集开发工作点；类别映射与模型更新后必须重算，不能直接迁移。", BLUE)
    add_source(doc, "paper_experiments/docs/three_threshold_final_selection_20260916_zh.md")
    doc.add_page_break()

    add_heading(doc, "3.7 262项人工审核：为何看起来VLM很有效", 2)
    add_body(doc, "对0.20≤C<0.80的全部262个候选进行人工审核，213个满足定位有效、单目标、视觉充分、类别可判定和尺寸预筛。这个子集相当于人工先完成了在线系统尚不具备的质量门控，因此结果是“适合VLM处理条件下的上限分析”。")
    add_table(doc, ["方法/口径", "正确数/总数", "指标", "相对YOLO"], [
        ("纯YOLO", "146/213", "68.54%", "基准"),
        ("Qwen独立Top-1", "158/213", "74.18%", "+12正确"),
        ("Qwen直接替换", "166/213", "77.93%", "修正36、破坏16、净+20"),
        ("Qwen只确认", "106/108", "98.15%接受精度", "覆盖50.70%"),
    ], widths=[4.2, 3.2, 4.0, 4.8])
    add_body(doc, "同数量比较更能隔离“少输出带来的高精度”：Qwen接受109项时，置信度最高的109个YOLO仅76项正确，而Qwen确认107项正确，净增31项。但这个结果依赖人工资格筛选；按原始GT固定mask匹配，同样的中置信262项为40对41，净差−1。两种真值口径方向相反，暴露出漏标、错标、重复候选和匹配口径的共同影响。")
    add_table(doc, ["评价口径", "各接受K", "YOLO正确", "VLM正确", "净差", "图像簇95%区间"], [
        ("人工审核262项", 131, 83, 107, "+24", "精度差[8.25,28.87]pp"),
        ("人工合格213项", 109, 76, 107, "+31", "[15.62,38.46]pp"),
        ("原始GT中置信262项", 131, 41, 40, "−1", "[−8.59,5.88]pp"),
        ("原始GT完整C≥0.10", 2843, 2163, 2162, "−1", "[−0.36,0.28]pp"),
    ], widths=[4.6, 2.3, 2.5, 2.5, 2.0, 4.2], font_size=8.3)
    add_source(doc, "paper_experiments/docs/full_medium262_human_review_result_20260916_zh.md；vlm_incremental_value_audit_20260922_zh.md")

    add_heading(doc, "3.8 76张新图盲审：开发收益没有复现", 2)
    add_body(doc, "从开发图像之外抽取76张图，每图一个0.30≤C<0.85且短边≥64的候选；66项可评价。纯YOLO为56/66（84.85%），Qwen Top-1为52/66（78.79%），保守替换规则仍为56/66，正确3项同时破坏3项，净增0。分档中仅[0.30,0.50)从8/10升至9/10，[0.50,0.70)反而从14/16降至13/16。该结果阻止了把开发100项或人工合格213项的提升外推为稳定收益。")
    add_source(doc, "paper_experiments/docs/medium_confidence_final_blind76_result_20260915_zh.md")
    doc.add_page_break()

    add_heading(doc, "4 类别合并：brick/concrete → mineral_aggregate", 1)
    add_heading(doc, "4.1 为什么必须合并", 2)
    add_body(doc, "CODD能区分brick与concrete；InstSeg的aggregate却混合了concrete、rock、stone和brick。旧映射把InstSeg aggregate全部写成concrete，造成同一种视觉材料在不同来源中采用不同分类边界。模型可能学到数据源而不是材料差异，阈值校准也会把标签冲突当成分类不确定性。")
    add_table(doc, ["旧来源标签", "旧11类映射", "新10类映射", "理由"], [
        ("CODD brick", "brick", "mineral_aggregate", "与混合骨料边界统一"),
        ("CODD concrete", "concrete", "mineral_aggregate", "保留矿物类总体语义"),
        ("InstSeg aggregate", "concrete", "mineral_aggregate", "不再强行细分不可追溯成分"),
    ], widths=[3.5, 3.5, 4.3, 4.7])
    add_heading(doc, "4.2 合并后的数据规模与影响", 2)
    add_table(doc, ["数据域", "train", "val", "test", "实例数"], [
        ("公开数据", "3,774图/89,316实例", "797图/20,615实例", "838图/17,689实例", "mineral_aggregate共50,182"),
        ("实验室数据", "167图/475实例", "36图/92实例", "36图/107实例", "同一10类语义"),
    ], widths=[2.6, 4.1, 4.1, 4.1, 3.0], font_size=8.5)
    add_body(doc, "类别合并改变了分类任务、模型输出头和GT语义。旧11类模型的阈值、候选缓存和VLM结果端折叠只能做历史敏感性分析，不能代替10类模型重新训练与重新校准。")
    add_status_box(doc, "重要", "砖与混凝土合并后，必须重新训练模型C并重新确定Tp/Tr/Ta；不能把旧0.10/0.20/0.80直接称为10类模型阈值。", RED)
    add_source(doc, "datasets/docs/waste10_mineral_migration_20260921_zh.md")

    add_heading(doc, "4.3 旧缓存折叠为10类的过渡复算", 2)
    add_body(doc, "在未训练新模型前，曾将旧11类预测和标签在结果端折叠为10类，仍使用0.10/0.20/0.80。完整验证中三阈值+Qwen为2,843项、2,152项正确、75.69%精度，仅比同数量YOLO增加4项；人工合格213项中YOLO147/213，Qwen确认107/109，较同数量YOLO的76/109多31项。该结果说明类别合并不是“人工审核口径正、原始GT口径无收益”的根本原因，但它仍不是新10类模型实验。")
    add_source(doc, "paper_experiments/docs/mineral10_three_threshold_replay_20260921_zh.md")
    doc.add_page_break()

    add_heading(doc, "5 10类新模型C：重校准、失败诊断与规则修正", 1)
    add_heading(doc, "5.1 初次分层校准：0.02 / 0.80 / 0.85（随后撤回）", 2)
    add_body(doc, "新10类完整标注模型C固定为640输入、NMS IoU 0.7、max_det=300、候选缓存下限0.01/0.02。初次公开VLM样本按置信度分层等量抽取，搜索Tr=0.20–0.90与Ta∈{0.80,0.85,0.90,0.95}，得到0.02/0.80/0.85。另从未重复使用的val图像中抽取120个0.80–0.85候选确认：YOLO90/120，Qwen接受73项，点估计相对同数量YOLO+5，但10,000次bootstrap区间[−3,+10]跨0。")
    doc.add_picture(str(old_curve_fig), width=Cm(16.0))
    add_caption(doc, "图4  新模型C初次校准时生成的曲线。图中文字“Frozen”后来被撤回，因为等量分层样本未按验证集自然候选分布加权。")
    add_body(doc, "撤回原因不是区间太窄，而是抽样设计与总体推断不一致：每档抽相同数量却直接汇总，会让稀少置信档与大量候选档拥有相同权重；同数量YOLO基线也不再代表自然候选分布。120项虽来自未重复图像，仍属于同一val，且区间跨0，因此不能当作独立test。")
    add_status_box(doc, "已撤回", "0.02/0.80/0.85在本阶段只是历史探索值。后文固定尺寸后得到同样数值，使用的是不同规则与重新匹配后的证据，不能把两次结论合并。", RED)
    add_source(doc, "paper_experiments/docs/model_c_three_threshold_calibration_20260923_zh.md；model_c_threshold_reassessment_20260923_zh.md")

    add_heading(doc, "5.2 700项概率样本：宽区间并不更科学", 2)
    add_body(doc, "随后对公开val按七个置信档各抽100项，共700项，并按各档总体候选数作分层扩展。旧最大基数匹配下，Tr=0.30、Ta=0.90估计自动接受精度84.68%，同覆盖量ΔN@K约−934，图像簇区间[−1,230,−645]；最有利的Tr=0.80、Ta=0.85仅约+50，区间[−64,+153]跨0。因此“0.30–0.90更宽所以更科学”没有数据支持。")
    add_table(doc, ["Tr/Ta", "估计Qwen调用", "自动精度", "ΔN@K", "图像簇95%区间", "当时判断"], [
        ("0.30/0.85", 9806, "85.14%", "−553", "[−795,−319]", "负"),
        ("0.30/0.90", 12892, "84.68%", "−934", "[−1230,−645]", "负"),
        ("0.70/0.85", 4060, "91.74%", "−78", "[−264,+90]", "不确定"),
        ("0.80/0.85", 1906, "93.72%", "+50", "[−64,+153]", "不确定"),
        ("0.80/0.90", 4992, "93.95%", "−86", "[−296,+108]", "不确定"),
    ], widths=[2.4, 3.0, 2.8, 2.5, 3.6, 2.8], font_size=8.4)
    add_source(doc, "paper_experiments/docs/model_c_probability_recalibration_results_20260923_zh.md")

    add_heading(doc, "5.3 候选—GT匹配诊断：同一结果会被匹配算法改写", 2)
    add_body(doc, "把最大基数匹配改为置信度优先后，35,424个候选中有1,761个正确性标签变化，700项样本中有68项变化；正确候选从17,139升至17,464。Tr=0.80、Ta=0.85的点估计从约+50变为+119，区间[+45,+179]，自动接受精度95.92%。但这仍只是敏感性分析，因为每种最终输出策略尚未独立重匹配。由此确定正式规则：每个策略在其最终接受集合内重新执行一对一匹配。")
    add_source(doc, "paper_experiments/docs/model_c_mask_roi_matching_diagnostic_20260923_zh.md")

    add_heading(doc, "5.4 裁剪与目标隔离70项：输入改造没有产生净收益", 2)
    add_body(doc, "在0.30–0.90七个置信区间各取10项，对普通裁剪与mask外弱化裁剪进行配对测试，共140个有效响应。两种裁剪分别接受20与21个可评价项，且都全部正确；但同数量最高YOLO置信候选也分别20/20和21/21正确，净增均为0。说明更干净的输入可修复个别实例，却未证明整体优于置信度排序。")
    add_source(doc, "paper_experiments/docs/model_c_target_isolation_pair70_results_20260923_zh.md")

    add_heading(doc, "5.5 形状感知门控的过渡验证：0.30 / 0.80", 2)
    add_body(doc, "为避免短边64 px排除细长金属、管材与木条，引入Gᵢ规则。700项旧缓存中，短边规则保留138项，形状感知规则保留180项，新增42个细长例外。中置信可评价61项中，Qwen接受精度89.66%、正确保留率66.67%、错误拦截率86.36%。最终接受集合重匹配后，形状感知+Qwen在122项中90项正确，同数量YOLO为78项，净+12；按来源×置信层控制后净+14。")
    add_body(doc, "但全部+14来自InstSeg-mix05连续帧；CODD、GlassDebris和mix08均无净增。随后70项新裁剪实验中，形状规则只得到12个中置信适用项，Qwen方案与同数量YOLO均为11项正确，净增0。因此Gᵢ作为机械臂导向的可见尺寸规则可保留，但0.30–0.80不是被验证的正式VLM区间。")
    add_source(doc, "paper_experiments/docs/shape_aware_confirmation_gate_results_20260923_zh.md")

    add_heading(doc, "6 固定尺寸后的最新阈值选择与VLM模型敏感性", 1)
    add_heading(doc, "6.1 固定候选池", 2)
    add_body(doc, "最新分析冻结模型C、10类映射、640输入、NMS IoU 0.7、max_det=300、双图输入、提示词、Qwen只确认规则和Gᵢ尺寸规则。在公开val的35,424个C≥0.02候选中，Gᵢ保留9,515个，其中7,523个满足短边≥64，1,992个由细长例外保留。Tₚ=0.02继续作为候选召回开发值，本轮只选择Tᵣ与Tₐ。")
    add_heading(doc, "6.2 Ta：精度—覆盖率折中", 2)
    add_table(doc, ["Ta", "直接接受", "正确", "正确比例", "占几何适用候选"], [
        ("0.70", 5344, 4728, "88.47%", "56.16%"),
        ("0.75", 5093, 4599, "90.30%", "53.53%"),
        ("0.80", 4779, 4398, "92.03%", "50.23%"),
        ("0.85", 4280, 4021, "93.95%", "44.98%"),
        ("0.90", 3533, 3404, "96.35%", "37.13%"),
        ("0.95", 1277, 1253, "98.12%", "13.42%"),
    ], widths=[2.3, 3.1, 2.6, 3.6, 4.2])
    add_body(doc, "Ta不存在理论唯一最优点。0.85→0.90将精度再提高2.40个百分点，却减少747个直接接受候选；联合网格又显示Qwen的稳定增量集中在0.80–0.85，因此0.85作为覆盖与精度的开发折中，而不是强制95%准确率阈值。")

    add_heading(doc, "6.3 Tr：同覆盖正确数增量", 2)
    add_table(doc, ["Tr（Ta=.85）", "样本调用", "估计调用", "Qwen接受精度", "系统自动精度", "ΔN@K", "图像簇95%区间"], [
        ("0.30", 149, 2400, "58.82%", "86.03%", "+1.3", "[−142.9,+140.3]"),
        ("0.40", 125, 2041, "66.20%", "88.52%", "+42.5", "[−76.8,+179.4]"),
        ("0.50", 96, 1662, "71.93%", "90.11%", "+56.0", "[−62.2,+178.0]"),
        ("0.60", 67, 1272, "79.49%", "91.78%", "+47.4", "[−46.3,+151.2]"),
        ("0.70", 50, 1000, "83.87%", "92.55%", "+47.5", "[−30.2,+132.0]"),
        ("0.80", 31, 591, "96.00%", "94.15%", "+99.4", "[+47.0,+151.9]"),
    ], widths=[2.1, 2.2, 2.4, 3.0, 3.0, 2.4, 3.5], font_size=7.8)
    add_body(doc, "随着Tr降低，调用量增大，但复核输入中定位竞争、局部目标和类别歧义上升。0.30–0.70均为正点估计但区间跨0；只有0.80–0.85的区间整体大于0。因此当前验证证据支持的开发点为Tₚ=0.02、Tᵣ=0.80、Tₐ=0.85。0.70–0.85可作为强调覆盖的敏感性方案，但不能宣称已证明优于YOLO。")
    current_fig = ROOT / "artifacts" / "model_c_fixed_geometry_threshold_selection_20260924" / "threshold_selection.png"
    doc.add_picture(str(current_fig), width=Cm(16.2))
    add_caption(doc, "图5  固定尺寸后的阈值证据。左：Ta提高带来精度上升与覆盖下降；右：不同Ta下，VLM相对同覆盖量YOLO的估计正确数增量。")
    add_source(doc, "artifacts/model_c_fixed_geometry_threshold_selection_20260924/threshold_selection.png")

    add_heading(doc, "6.4 Qwen与GLM：模型更保守不等于更有增量", 2)
    add_body(doc, "在0.80–0.85的31项相同候选上，Qwen接受25项、24项正确；GLM接受16项且全对。GLM接受集合完全是Qwen接受集合的子集：它额外拦截1项错误，也同时拦截8项正确。两个模型在更宽Tr下都没有产生稳定的跨区间增量，说明宽区间问题主要来自输入和候选，而不是单一VLM能力不足。")
    doc.add_picture(str(model_compare_fig), width=Cm(15.5))
    add_caption(doc, "图6  相同候选、相同提示词下的VLM模型敏感性。GLM更保守，Qwen保留更多正确候选。")
    add_table(doc, ["模型", "接受/正确", "接受精度", "正确保留率", "错误拦截率", "ΔN@K", "图像簇95%区间"], [
        ("Qwen3.8-Max", "25/24", "96.00%", "88.89%", "75.00%", "+99.4", "[+49.2,+132.7]"),
        ("GLM-4.5V", "16/16", "100.00%", "59.26%", "100.00%", "+75.0", "[+55.7,+97.3]"),
    ], widths=[3.0, 2.4, 2.8, 3.0, 3.0, 2.3, 3.5], font_size=8.2)
    add_status_box(doc, "最新开发点", "Tp=0.02、Tr=0.80、Ta=0.85，Qwen为主模型；只绑定当前10类模型C、固定几何规则和固定双图提示词。31项样本来源集中，必须在test上一次性确认。", GREEN)
    add_source(doc, "paper_experiments/docs/fixed_geometry_vlm_threshold_selection_20260924_zh.md；fixed_geometry_glm_qwen_comparison_20260924_zh.md")

    add_heading(doc, "7 全部尝试的统一时间线与状态判定", 1)
    timeline_rows = [
        ("2026-09-08/10", "11类", "0.05/0.30/0.85", "旧默认，含类别例外及内部融合参数", "仅跑通流程", "归档"),
        ("09-14", "11类", "预试0.30–0.85", "6图、144候选；尺寸与分差诊断", "分差冗余；小目标明显困难", "诊断"),
        ("09-15", "11类", "0.30–0.85", "100项盲审，短边≥64", "76项共同合格；重复帧严重", "诊断"),
        ("09-15", "11类", "0.05/0.45/0.90", "Ta四档人工实验", "重复实体后0.85/0.90无明确优劣", "废止"),
        ("09-15/16", "11类", "0.25/0.30/0.85", "工程冻结协议", "版本漂移、全量证据不足", "归档"),
        ("09-16", "11类", "0.10/0.20/0.80", "797图完整val，509份Qwen", "相同输出量仅+4正确", "历史正式点"),
        ("09-15/16", "11类", "0.30–0.85/0.20–0.80", "76图盲审与262项人工审核", "盲审净0；人工合格子集强正", "证据冲突"),
        ("09-21/22", "折叠10类", "沿用0.10/0.20/0.80", "旧缓存结果端合并", "完整原始GT仍约−1", "仅敏感性"),
        ("09-23", "新10类C", "0.02/0.80/0.85", "等量分层+120确认", "+5，CI[−3,+10]；未按总体权重", "撤回"),
        ("09-23", "新10类C", "0.30/0.90等", "700项概率分层扩展", "宽区间ΔN@K显著为负", "诊断"),
        ("09-23", "新10类C", "0.80/0.85", "匹配口径敏感性", "+119，[+45,+179]；尚未策略重匹配", "诊断"),
        ("09-23", "新10类C", "0.30/0.80", "形状感知门控", "旧缓存+12但集中mix05；新70净0", "诊断"),
        ("09-24", "新10类C", "0.02/0.80/0.85", "固定Gᵢ、策略重匹配、图像簇bootstrap", "+99.4，[+47.0,+151.9]", "最新开发点"),
    ]
    add_table(doc, ["日期", "模型/类别", "阈值/区间", "设计", "核心结果", "状态"], timeline_rows,
              widths=[2.0, 2.2, 2.8, 4.3, 5.1, 2.3], font_size=7.6)
    add_body(doc, "时间线显示，阈值变化不是简单的“不断调参”：每次改变都对应一个被发现的新混杂——类别语义冲突、连续帧重复、原始GT质量、抽样权重、候选—GT匹配、裁剪隔离与细长目标排除。最新点与早期同名数值的统计含义并不相同。")

    add_heading(doc, "8 当前可用于论文的表述、不可主张事项与下一步", 1)
    add_heading(doc, "8.1 可用于论文的方法表述", 2)
    add_body(doc, "本文将YOLO置信度路由与VLM语义确认分离。Tₚ由候选召回—冗余曲线确定；Tₐ由固定几何适用候选的直接接受精度—覆盖率前沿确定；Tᵣ在固定Tₐ后，以VLM策略相对同覆盖量YOLO Top-K的正确输出增量ΔN@K选择。候选的统计不确定性通过图像簇bootstrap估计，避免将同图多个候选误当作独立观测。")
    add_heading(doc, "8.2 当前能够主张", 2)
    add_bullet(doc, "三阈值具有不同职责，未使用人为加权总分把召回、精度和调用成本混成一个数字。")
    add_bullet(doc, "在固定尺寸、固定匹配和固定Qwen只确认规则后，0.80–0.85是当前验证样本中唯一ΔN@K区间整体大于0的复核带。")
    add_bullet(doc, "Qwen相对GLM保留更多正确候选；GLM提高接受精度的主要方式是更保守地拒绝。")
    add_bullet(doc, "VLM的贡献是筛选可靠类别结果，不改善YOLO mask，也不增加未被YOLO发现的实例。")
    add_heading(doc, "8.3 当前不能主张", 2)
    add_bullet(doc, "不能说0.02/0.80/0.85已经是独立测试最优阈值。")
    add_bullet(doc, "不能把图像簇bootstrap区间写成跨背景、跨相机或跨施工现场的泛化保证。")
    add_bullet(doc, "不能用人工合格213项的98.17%接受精度替代完整流水线精度；人工资格筛选是额外oracle信息。")
    add_bullet(doc, "不能声称VLM提升mask mAP、mask recall或实例发现召回；它只在YOLO候选已经存在且裁剪可辨时复核类别。")
    add_heading(doc, "8.4 下一步一次性独立测试", 2)
    add_numbered(doc, "冻结模型C权重哈希、10类映射、640输入、NMS=0.7、max_det=300、Gᵢ、Qwen提示词与只确认规则。")
    add_numbered(doc, "在test上仅运行一次Tp=0.02、Tr=0.80、Ta=0.85，不再根据test修改阈值。")
    add_numbered(doc, "同时报告候选召回、自动接受精度、自动覆盖率、Qwen调用率、正确保留率、错误拦截率与ΔN@K。")
    add_numbered(doc, "若可获得序列ID，补充序列簇bootstrap；若不能，明确说明图像簇区间仍受连续帧依赖影响。")
    add_numbered(doc, "把Qwen与GLM比较放入敏感性分析，不据此重新选择阈值。")
    add_status_box(doc, "执行建议", "在独立test完成前，不再扩大阈值网格、不再修改尺寸常数，也不因结果好看而切换真值口径。", GREEN)
    doc.add_page_break()

    add_heading(doc, "附录A 关键阈值表", 1)
    add_heading(doc, "A.1 旧11类Tp候选召回", 2)
    add_table(doc, ["Tp", ".01", ".03", ".05", ".075", ".10", ".15", ".20", ".25", ".30"], [
        ("候选", 3439, 3219, 3137, 3079, 3043, 3010, 2974, 2940, 2910),
        ("匹配GT", 2234, 2233, 2232, 2231, 2231, 2229, 2224, 2218, 2214),
        ("召回%", 97.683, 97.639, 97.595, 97.551, 97.551, 97.464, 97.245, 96.983, 96.808),
    ], widths=[2.4] + [1.7]*9, font_size=7.3)
    add_heading(doc, "A.2 旧11类已定位候选的Ta条件类别准确率", 2)
    add_table(doc, ["Ta", ".30", ".50", ".70", ".80", ".85", ".90", ".95"], [
        ("有效定位", 2185, 2175, 2157, 2125, 2094, 1967, 1073),
        ("类别正确", 2158, 2149, 2137, 2113, 2084, 1958, 1068),
        ("准确率%", 98.764, 98.805, 99.073, 99.435, 99.522, 99.542, 99.534),
    ], widths=[3.0] + [2.0]*7, font_size=7.8)
    add_heading(doc, "A.3 新10类固定尺寸Ta直接接受曲线", 2)
    add_table(doc, ["Ta", ".70", ".75", ".80", ".85", ".90", ".95"], [
        ("接受", 5344, 5093, 4779, 4280, 3533, 1277),
        ("正确", 4728, 4599, 4398, 4021, 3404, 1253),
        ("正确%", 88.47, 90.30, 92.03, 93.95, 96.35, 98.12),
        ("覆盖%", 56.16, 53.53, 50.23, 44.98, 37.13, 13.42),
    ], widths=[3.0] + [2.2]*6, font_size=8)
    add_heading(doc, "A.4 最新Tr网格（Ta=0.85）", 2)
    add_table(doc, ["Tr", ".30", ".40", ".50", ".60", ".70", ".80"], [
        ("估计调用", 2400, 2041, 1662, 1272, 1000, 591),
        ("Qwen接受精度%", 58.82, 66.20, 71.93, 79.49, 83.87, 96.00),
        ("系统自动精度%", 86.03, 88.52, 90.11, 91.78, 92.55, 94.15),
        ("ΔN@K", "+1.3", "+42.5", "+56.0", "+47.4", "+47.5", "+99.4"),
    ], widths=[3.4] + [2.1]*6, font_size=7.8)

    add_heading(doc, "附录B 图像及文件证据索引", 1)
    evidence_rows = [
        ("早期冻结草案", "paper_experiments/docs/three_threshold_freeze_draft_20260908_zh.md", "11类固定项与未定阈值"),
        ("视觉充分性预试", "paper_experiments/docs/visual_sufficiency_research_and_probe_20260914_zh.md", "尺寸、分差、长宽比"),
        ("中置信100项", "paper_experiments/docs/medium_confidence_human_audit100_guide_20260915_zh.md", "盲审设计"),
        ("Ta分层实验", "paper_experiments/docs/high_confidence_ta_audit100_result_20260915_zh.md", "0.85/0.90/0.95比较"),
        ("旧11类正式选择", "paper_experiments/docs/three_threshold_final_selection_20260916_zh.md", "0.10/0.20/0.80"),
        ("人工全量262", "paper_experiments/docs/full_medium262_human_review_result_20260916_zh.md", "213项合格与确认精度"),
        ("盲审76", "paper_experiments/docs/medium_confidence_final_blind76_result_20260915_zh.md", "开发收益未复现"),
        ("同覆盖审计", "paper_experiments/docs/vlm_incremental_value_audit_20260922_zh.md", "图像簇bootstrap"),
        ("类别合并", "datasets/docs/waste10_mineral_migration_20260921_zh.md", "11类→10类"),
        ("新C初次校准", "paper_experiments/docs/model_c_three_threshold_calibration_20260923_zh.md", "历史0.02/0.80/0.85"),
        ("撤回复核", "paper_experiments/docs/model_c_threshold_reassessment_20260923_zh.md", "抽样权重问题"),
        ("概率重算", "paper_experiments/docs/model_c_probability_recalibration_results_20260923_zh.md", "700项分层扩展"),
        ("匹配诊断", "paper_experiments/docs/model_c_mask_roi_matching_diagnostic_20260923_zh.md", "匹配口径敏感性"),
        ("裁剪70项", "paper_experiments/docs/model_c_target_isolation_pair70_results_20260923_zh.md", "裁剪改造净0"),
        ("形状门控", "paper_experiments/docs/shape_aware_confirmation_gate_results_20260923_zh.md", "细长例外与来源集中"),
        ("最新阈值", "paper_experiments/docs/fixed_geometry_vlm_threshold_selection_20260924_zh.md", "固定尺寸后重算"),
        ("模型敏感性", "paper_experiments/docs/fixed_geometry_glm_qwen_comparison_20260924_zh.md", "Qwen/GLM配对"),
    ]
    add_table(doc, ["证据主题", "文件", "用途"], evidence_rows, widths=[3.2, 9.5, 4.3], font_size=7.5)
    add_body(doc, "最终判断：三阈值研究已经从经验配置，经历人工审核、原始GT冲突、类别合并、概率加权、匹配诊断和固定尺寸重算，收敛为可复现的验证集开发流程。当前最需要的是一次性独立test，而不是继续在val上寻找更漂亮的区间。", indent=False)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT)
    return OUT


if __name__ == "__main__":
    print(build_doc())
