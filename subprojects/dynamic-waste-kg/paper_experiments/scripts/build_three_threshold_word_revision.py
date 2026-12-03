"""Build the revised Word report for the YOLO-VLM three-threshold study."""

from __future__ import annotations

from pathlib import Path
from copy import deepcopy

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "paper_experiments" / "docs" / "YOLO_VLM三阈值确定全过程与证据汇编_20260924.docx"
OUTPUT = ROOT / "paper_experiments" / "docs" / "YOLO_VLM三阈值确定全过程与证据汇编_20260924_修订版.docx"
FIGURE = ROOT / "paper_experiments" / "figures" / "three_threshold_selection_20260924.png"
EFFICIENCY_FIGURE = ROOT / "paper_experiments" / "figures" / "vlm_efficiency_20260924.png"

BLUE = "1F4E79"
LIGHT_BLUE = "DCE6F1"
PALE_BLUE = "F3F7FB"
LIGHT_GRAY = "F2F2F2"
BORDER = "D9D9D9"
BLACK = RGBColor(0, 0, 0)


def set_run_font(run, name="Arial", size=None, bold=None, color=BLACK):
    run.font.name = name
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), name)
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color is not None:
        run.font.color.rgb = color


def clear_body(doc: Document) -> None:
    body = doc._element.body
    for child in list(body):
        if child.tag != qn("w:sectPr"):
            body.remove(child)


def clear_paragraph_content(paragraph) -> None:
    """Remove inherited runs and fields while retaining paragraph properties."""
    p = paragraph._p
    for child in list(p):
        if child.tag != qn("w:pPr"):
            p.remove(child)


def remove_paragraph_border(paragraph_or_style) -> None:
    p_pr = paragraph_or_style._element.get_or_add_pPr()
    border = p_pr.find(qn("w:pBdr"))
    if border is not None:
        p_pr.remove(border)


def configure_document(doc: Document) -> None:
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.0)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Arial"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = BLACK
    normal.paragraph_format.line_spacing = 1.35
    normal.paragraph_format.space_after = Pt(4)
    normal.paragraph_format.widow_control = True

    title = styles["Title"]
    title.font.name = "Arial"
    title._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    title.font.size = Pt(22)
    title.font.bold = True
    title.font.color.rgb = BLACK
    title.paragraph_format.space_after = Pt(12)
    remove_paragraph_border(title)

    for name, size, before, after in (
        ("Heading 1", 15, 16, 7),
        ("Heading 2", 12.5, 11, 5),
        ("Heading 3", 11, 8, 3),
    ):
        style = styles[name]
        style.font.name = "Arial"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = BLACK
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True

    caption = styles["Caption"]
    caption.font.name = "Arial"
    caption._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    caption.font.size = Pt(9)
    caption.font.bold = False
    caption.font.color.rgb = BLACK
    caption.paragraph_format.line_spacing = 1.15
    caption.paragraph_format.space_before = Pt(3)
    caption.paragraph_format.space_after = Pt(8)

    doc.core_properties.title = "YOLO VLM三阈值确定全过程与证据汇编修订版"
    doc.core_properties.subject = "模型C的候选阈值 复核下界与自动接受阈值"
    doc.core_properties.author = "dynamic-waste-kg project"
    doc.core_properties.keywords = "YOLO VLM threshold selective prediction construction waste"


def configure_header_and_page_number(section) -> None:
    section.different_first_page_header_footer = True

    # Keep a restrained running header, but leave the cover clean.
    first_header = section.first_page_header
    clear_paragraph_content(first_header.paragraphs[0])
    first_footer = section.first_page_footer
    clear_paragraph_content(first_footer.paragraphs[0])

    header = section.header
    hp = header.paragraphs[0]
    clear_paragraph_content(hp)
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hr = hp.add_run("YOLO VLM三阈值确定全过程与证据汇编  |  2026-09-24")
    set_run_font(hr, size=8, color=RGBColor(89, 89, 89))

    footer = section.footer
    p = footer.paragraphs[0]
    clear_paragraph_content(p)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    prefix = p.add_run("第 ")
    set_run_font(prefix, size=8, color=RGBColor(89, 89, 89))
    run = p.add_run()
    fld_char1 = OxmlElement("w:fldChar")
    fld_char1.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_char2 = OxmlElement("w:fldChar")
    fld_char2.set(qn("w:fldCharType"), "end")
    run._r.extend([fld_char1, instr, fld_char2])
    set_run_font(run, size=8, color=RGBColor(89, 89, 89))
    suffix = p.add_run(" 页")
    set_run_font(suffix, size=8, color=RGBColor(89, 89, 89))


def add_para(doc, text="", style=None, bold_lead=None, align=None, keep=False):
    p = doc.add_paragraph(style=style)
    if bold_lead and text.startswith(bold_lead):
        lead = p.add_run(bold_lead)
        set_run_font(lead, bold=True)
        rest = p.add_run(text[len(bold_lead):])
        set_run_font(rest)
    else:
        run = p.add_run(text)
        set_run_font(run)
    if align is not None:
        p.alignment = align
    p.paragraph_format.keep_together = keep
    return p


def add_bullet(doc, text):
    return add_para(doc, text, style="List Bullet")


def add_number(doc, text):
    return add_para(doc, text, style="List Number")


def add_equation(doc, text, number=None):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(5)
    p.paragraph_format.space_after = Pt(7)
    omath_para = OxmlElement("m:oMathPara")
    omath = OxmlElement("m:oMath")
    mr = OxmlElement("m:r")
    mt = OxmlElement("m:t")
    mt.text = text + (f"    ({number})" if number else "")
    mr.append(mt)
    omath.append(mr)
    omath_para.append(omath)
    p._p.append(omath_para)
    return p


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=90, start=100, bottom=90, end=100):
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


def set_repeat_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def prevent_row_split(row):
    tr_pr = row._tr.get_or_add_trPr()
    cant_split = OxmlElement("w:cantSplit")
    tr_pr.append(cant_split)


def add_table(doc, headers, rows, widths=None, font_size=8.6, header_fill=BLUE):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    table.style = "Table Grid"
    header = table.rows[0]
    set_repeat_header(header)
    for i, value in enumerate(headers):
        cell = header.cells[i]
        cell.text = str(value)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_shading(cell, header_fill)
        set_cell_margins(cell)
        if widths:
            cell.width = Cm(widths[i])
        for p in cell.paragraphs:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.05
            for run in p.runs:
                set_run_font(run, size=font_size, bold=True, color=RGBColor(255, 255, 255))
    for r_idx, values in enumerate(rows):
        row = table.add_row()
        prevent_row_split(row)
        for i, value in enumerate(values):
            cell = row.cells[i]
            cell.text = str(value)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_margins(cell)
            if widths:
                cell.width = Cm(widths[i])
            if r_idx % 2 == 1:
                set_cell_shading(cell, PALE_BLUE)
            for p in cell.paragraphs:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER if i == 0 or len(str(value)) < 24 else WD_ALIGN_PARAGRAPH.LEFT
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.08
                for run in p.runs:
                    set_run_font(run, size=font_size)
    # Explicit light gray borders.
    borders = parse_xml(
        r'<w:tblBorders %s>'
        r'<w:top w:val="single" w:sz="4" w:color="D9D9D9"/>'
        r'<w:left w:val="single" w:sz="4" w:color="D9D9D9"/>'
        r'<w:bottom w:val="single" w:sz="4" w:color="D9D9D9"/>'
        r'<w:right w:val="single" w:sz="4" w:color="D9D9D9"/>'
        r'<w:insideH w:val="single" w:sz="4" w:color="D9D9D9"/>'
        r'<w:insideV w:val="single" w:sz="4" w:color="D9D9D9"/>'
        r'</w:tblBorders>' % nsdecls("w")
    )
    table._tbl.tblPr.append(borders)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return table


def add_caption(doc, text):
    p = doc.add_paragraph(style="Caption")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(text)
    set_run_font(run, size=9)
    return p


def add_code_paragraph(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.7)
    p.paragraph_format.right_indent = Cm(0.4)
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.line_spacing = 1.0
    for line in text.splitlines():
        run = p.add_run(line)
        set_run_font(run, name="Consolas", size=8.2)
        run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        run.add_break()
    return p


def add_heading(doc, text, level=1):
    return doc.add_heading(text, level=level)


def build() -> None:
    doc = Document(TEMPLATE)
    clear_body(doc)
    configure_document(doc)
    configure_header_and_page_number(doc.sections[0])

    # Cover
    p = doc.add_paragraph(style="Title")
    remove_paragraph_border(p)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(80)
    run = p.add_run("YOLO VLM三阈值确定全过程与证据汇编")
    set_run_font(run, size=22, bold=True)
    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p2.add_run("基于10类模型C和Top 1一致性确认规则的修订版")
    set_run_font(run, size=13, bold=True)
    p3 = doc.add_paragraph()
    p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p3.paragraph_format.space_before = Pt(16)
    run = p3.add_run("动态建筑废弃物视觉感知研究\n版本 2026-09-24")
    set_run_font(run, size=10)
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    add_heading(doc, "摘要与当前结论", 1)
    add_para(doc, "本报告说明YOLO候选阈值、VLM复核下界和YOLO自动接受阈值如何提出、验证、撤回并最终收敛。当前方法绑定完整标注的10类模型C、640输入、NMS IoU 0.70、max det 300、冻结的双图Qwen提示词，以及VLM Top 1与YOLO类别一致才确认原YOLO类别的规则。VLM不改类别，不改变边界框和掩膜。")
    add_equation(doc, "T_p = 0.02,    T_r = 0.40,    T_a = 0.80")
    add_para(doc, "三个阈值按定位召回、直接分支可靠性和VLM一致确认可靠性顺序确定，不使用人为加权总分。定位有效的分层验证样本中，最终工作点调用VLM 199次，自动接受279项，其中266项正确，总自动接受精度为95.34%，自动覆盖率为75.41%；相同接受数量下，纯YOLO置信度排序正确253项，联合机制净增加13项正确输出。与对370个合格候选全部调用VLM相比，选择性路由减少46.22%的调用、46.69%的累计请求时间和47.15%的已记录Token。该结论仍属于验证集开发结果，必须在独立test上一次性确认。")
    add_table(doc, ["项目", "当前结论"], [
        ["最终开发工作点", "Tp=0.02，Tr=0.40，Ta=0.80"],
        ["VLM采用规则", "只比较VLM Top 1与YOLO类别；一致则确认，不一致则人工复核"],
        ["主评价指标", "总自动接受精度，并同时报告覆盖率、正确保留率、错误拦截率、同覆盖增量和调用次数"],
        ["效率结果", "Qwen平均4.92秒/次；选择性路由较全量VLM减少46.22%调用和47.15%已记录Token"],
        ["关键边界", "结果不提高mask mAP，不纠正漏检或错误掩膜；95%是开发目标，不是机器人安全保证"],
    ], widths=[4.0, 12.2], font_size=9.2)

    add_heading(doc, "内容结构", 1)
    for item in [
        "1 研究对象与冻结条件",
        "2 三阈值路由和Top 1一致性裁决",
        "3 指标体系与数学依据",
        "4 阈值演化及历史方案撤回",
        "5 候选阈值Tp的两域定位召回选择",
        "6 自动接受阈值Ta的可靠性选择",
        "7 VLM复核下界Tr的条件精度选择",
        "8 最终工作点的准确性 效率与替代方案比较",
        "9 最终提示词与真实输出示例",
        "10 论文表述 科学边界与独立测试",
        "附录A 完整分置信段结果",
        "附录B 证据文件与复现入口",
    ]:
        index_p = add_para(doc, item)
        index_p.paragraph_format.space_after = Pt(0)
        index_p.paragraph_format.line_spacing = 1.05
        for index_run in index_p.runs:
            set_run_font(index_run, size=9.5)

    add_heading(doc, "1 研究对象与冻结条件", 1)
    add_heading(doc, "1.1 模型 数据与类别体系", 2)
    add_para(doc, "当前前端为完整标注的10类YOLO11n seg模型C。类别包括mineral aggregate、tile、wood、gypsum board、foam、metal、soft plastic、hard plastic、paperboard和glass。历史brick、concrete及来源数据中的宽口径矿物骨料统一映射为mineral aggregate；unknown不是YOLO训练类别。")
    add_table(doc, ["冻结项目", "取值"], [
        ["模型权重", "model_c_full_mineral10_seed0 weights best.pt"],
        ["权重SHA 256", "76511f0d3644726d0431428c1c7948791b24c847a4c2a823c7176c349faddd79"],
        ["输入与后处理", "imgsz=640；NMS IoU=0.70；max det=300"],
        ["候选类别", "10个明确视觉类别；unknown只作为复核状态"],
        ["VLM", "Qwen3.8 Max；temperature=0；关闭thinking"],
        ["VLM输入", "图1为整图洋红色目标标记；图2为同一实例的适当扩边无标记裁剪"],
        ["采用规则", "Top 1与YOLO同类才确认；不自动改类"],
    ], widths=[4.0, 12.2], font_size=8.6)

    add_heading(doc, "1.2 阈值开发使用的数据", 2)
    add_table(doc, ["用途", "数据", "规模", "说明"], [
        ["Tp定位曲线", "公开val", "797图 20608个GT", "conf 0.01产生40245个候选；无尺寸和边缘过滤"],
        ["Tp定位曲线", "实验室val", "36图 92个GT", "conf 0.01产生96个候选；无尺寸和边缘过滤"],
        ["Tr和Ta语义复核", "公开val分层样本", "7层各100项 共700项", "0.30至0.90分层；402项满足离线localization valid"],
        ["VLM模型敏感性", "同图配对小样本", "6项诊断和30项跨区间", "GPT5.6与Qwen同图比较；不用于主阈值估计"],
    ], widths=[3.0, 4.0, 3.0, 6.2], font_size=8.4)
    add_para(doc, "重要口径：localization valid只用于离线分离定位错误和语义错误，不是运行时新增的掩膜质量阈值。当前Tr和Ta的95%左右结果是定位有效条件下的选择性分类结果，不能替代端到端实例分割指标。", bold_lead="重要口径：")

    add_heading(doc, "2 三阈值路由和Top 1一致性裁决", 1)
    add_heading(doc, "2.1 三个阈值的职责", 2)
    add_table(doc, ["阈值", "回答的问题", "路由作用", "不承担的任务"], [
        ["Tp", "候选是否仍值得保留", "低于Tp丢弃最弱候选", "不判断类别语义是否正确"],
        ["Tr", "候选是否进入VLM自动复核区间", "Tp至Tr保留为人工复核；Tr至Ta调用VLM", "不代表掩膜质量或物理可抓取性"],
        ["Ta", "YOLO是否足够可靠可直接接受", "高于Ta不调用VLM", "不等于机器人安全阈值"],
    ], widths=[1.5, 4.5, 5.2, 5.0], font_size=8.5)
    add_equation(doc, "route(C_i) = D, R, V, A  for  C_i in [0,T_p), [T_p,T_r), [T_r,T_a), [T_a,1]", 1)

    add_heading(doc, "2.2 VLM独立Top 1与程序裁决", 2)
    add_para(doc, "VLM只看到整图目标标记和扩边裁剪，不接收YOLO类别、YOLO置信度或GT标签。VLM输出独立Top 1类别、Top 2类别、审计状态和可见证据。程序随后比较VLM Top 1与YOLO类别。")
    add_equation(doc, "g_i = 1(ĉ_i^V = c_i^Y)", 2)
    add_equation(doc, "z_i = 1(C_i≥T_a) + 1(T_r≤C_i<T_a) g_i", 3)
    add_para(doc, "其中g_i表示类别一致性，z_i表示是否自动接受。两个接受分支互斥。decision字段中的supported、ambiguous或unknown保留用于审计，但不进入g_i或z_i；VLM不同意YOLO时只触发review required，不把VLM类别写为最终类别。")

    add_heading(doc, "3 指标体系与数学依据", 1)
    add_heading(doc, "3.1 定位召回", 2)
    add_equation(doc, "R_d(t) = N_matched,d(t) / N_GT,d", 4)
    add_para(doc, "预测与GT先进行类别无关的一对一最大基数匹配，要求Mask IoU不低于0.50。该指标用于确定Tp，因为候选下限首先应保留可定位实例，而不是追求候选分类精度。")

    add_heading(doc, "3.2 高置信直接分支精度", 2)
    add_equation(doc, "P_high(t) = N(C_i≥t and c_i^Y=c_i^GT) / N(C_i≥t)", 5)
    add_para(doc, "该指标用于确定Ta，直接对应不调用VLM的自动输出风险。")

    add_heading(doc, "3.3 VLM一致确认精度", 2)
    add_equation(doc, "P_agree(r,T_a) = Σ 1(r≤C_i<T_a) g_i 1(c_i^Y=c_i^GT) / Σ 1(r≤C_i<T_a) g_i", 6)
    add_para(doc, "该指标用于确定Tr，回答VLM同意YOLO时这种同意有多可信。由于VLM不改类，普通Top 1准确率不能单独表示复核收益。")

    add_heading(doc, "3.4 选择性预测的结果指标", 2)
    add_equation(doc, "P_accept = N_accepted,correct / N_accepted", 7)
    add_equation(doc, "C_auto = N_accepted / N_eligible", 8)
    add_equation(doc, "R_correct = N_accepted,correct / N_eligible,correct", 9)
    add_equation(doc, "R_block = N_wrong,blocked / N_wrong", 10)
    add_equation(doc, "ΔN@K = N_correct^(YOLO+VLM)(K) - N_correct^(YOLO Top K)(K)", 11)
    add_para(doc, "总自动接受精度是主指标，因为后续知识状态和任务规划只消费自动接受结果。自动覆盖率与正确保留率用于防止通过大量拒绝候选得到虚假的高精度；错误拦截率反映VLM阻止错类进入自动分支的能力；同覆盖增量在相同输出数量下比较YOLO加VLM和纯YOLO置信度排序，用于证明收益是否来自VLM而非少输出。VLM调用次数单独报告成本，不混入加权总分。")

    add_heading(doc, "4 阈值演化及历史方案撤回", 1)
    add_para(doc, "阈值变化不是对同一模型反复寻找更漂亮的数值。模型、类别边界、GT质量、候选匹配、目标过滤和VLM采用规则先后发生变化，因此不同阶段的数值具有不同统计含义。")
    add_table(doc, ["阶段", "阈值或区间", "当时依据", "最终状态"], [
        ["概念路由初稿", "0.05 0.30 0.85", "用于跑通弱候选 语义复核 高置信直通流程", "没有数据依据 从未作为论文结论"],
        ["早期可操作目标", "0.10 0.20 0.80", "旧11类模型和任务尺度过滤下的召回拐点与高置信收益递减", "类别体系和模型更新后失效"],
        ["完整模型C结构点", "0.02 0.30 0.95", "两域完整缓存中的定位召回和YOLO候选质量代理", "只保留Tp 结构代理不能证明VLM收益"],
        ["旧Qwen支持式确认", "0.02 0.80 0.85", "仅supported且Top 1同类才确认 窄区间点估计为正", "bootstrap区间跨0且样本代表性不足 撤回"],
        ["概率校正诊断", "Tp 0.02 Tr未冻结 Ta临时0.90", "旧确认规则下宽区间Qwen未优于同覆盖YOLO", "记录为失败诊断"],
        ["固定尺寸预试验", "0.02 0.80 0.85", "增加短边与细长例外后窄区间出现正增量", "不进入当前运行主线 几何门控与现规则不同"],
        ["当前Top 1一致规则", "0.02 0.40 0.80", "两个自动分支分别达到95%开发精度 同覆盖增量加13", "当前开发工作点 待独立test"],
    ], widths=[3.0, 2.8, 6.0, 4.2], font_size=7.9)
    add_para(doc, "图像簇bootstrap仍可用于独立test后的敏感性分析，但不再作为当前阈值主选择条件。它按图像而不是候选重采样，可减少同图多候选造成的伪独立；若存在连续帧，同图聚类仍不能消除跨帧重复实物依赖。")

    add_heading(doc, "5 候选阈值Tp的两域定位召回选择", 1)
    add_heading(doc, "5.1 选择约束", 2)
    add_equation(doc, "T_p = max{t : for every domain d, R_d(t) ≥ R_d(0.01)-0.01}", 12)
    add_para(doc, "该约束把0.01作为低阈值候选基准，并要求公开域和实验室域各自的绝对定位召回损失不超过1个百分点。取满足约束的最大阈值，以在保召回的同时尽量减少最弱候选。")
    add_table(doc, ["阈值", "公开域定位召回", "公开域损失", "实验室定位召回", "是否满足两域约束"], [
        ["0.01", "93.517%", "0", "97.826%", "基准"],
        ["0.02", "92.843%", "0.675 pp", "97.826%", "是"],
        ["0.03", "92.450%", "1.068 pp", "97.826%", "否"],
        ["0.05", "91.790%", "1.728 pp", "97.826%", "否"],
        ["0.10", "90.601%", "2.916 pp", "97.826%", "否"],
    ], widths=[2.0, 3.6, 3.0, 3.6, 4.0], font_size=8.5)
    add_para(doc, "因此Tp取0.02。公开域候选从40,245减少至35,424，减少4,821项或11.98%；公开域定位召回损失0.675个百分点，实验室域召回保持不变。0.03已超过1个百分点损失约束。")

    add_heading(doc, "6 自动接受阈值Ta的可靠性选择", 1)
    add_equation(doc, "T_a = min{t : P_high(t) ≥ 0.95}", 13)
    add_para(doc, "95%是预先声明的开发可靠性目标，不是由结果反向挑出的最优点，也不是机器人安全保证。在当前0.30至0.90分层语义样本的定位有效候选中：")
    add_table(doc, ["候选Ta", "直接接受", "正确", "P high", "达到95%"], [
        ["0.70", "236", "218", "92.37%", "否"],
        ["0.80", "171", "163", "95.32%", "是"],
        ["0.85", "87", "84", "96.55%", "是"],
    ], widths=[2.4, 3.2, 3.0, 3.4, 3.4], font_size=9)
    add_para(doc, "0.80是首次达到95%的最低测试点，因此Ta取0.80。提高到0.85只增加1.23个百分点直接分支精度，却把更多候选送入VLM并降低直接覆盖。")

    add_heading(doc, "7 VLM复核下界Tr的条件精度选择", 1)
    add_equation(doc, "T_r = min{r : P_agree(r,T_a=0.80) ≥ 0.95}", 14)
    add_para(doc, "必须先固定Ta再选择Tr，否则VLM样本构成、直接接受数量和调用次数会一起变化，无法解释边界改变的原因。")
    add_table(doc, ["候选Tr", "VLM调用", "一致确认", "确认正确", "P agree", "达到95%"], [
        ["0.30", "231", "124", "116", "93.55%", "否"],
        ["0.40", "199", "108", "103", "95.37%", "是"],
        ["0.50", "154", "83", "78", "93.98%", "否"],
        ["0.60", "115", "68", "63", "92.65%", "否"],
        ["0.70", "65", "40", "36", "90.00%", "否"],
    ], widths=[2.2, 2.8, 3.0, 3.0, 3.0, 2.8], font_size=8.6)
    add_para(doc, "0.40是最低合格下界，因此Tr取0.40。结果并不随Tr升高而单调改善：0.70至0.80段中，VLM与错误YOLO形成同类一致的情况增加，使确认精度下降到90%。所以不能假设更高YOLO置信度必然带来更可靠的VLM确认。")

    add_heading(doc, "8 最终工作点的准确性 效率与替代方案比较", 1)
    add_heading(doc, "8.1 三阈值顺序证据", 2)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    run.add_picture(str(FIGURE), width=Cm(16.0))
    # Add alt text.
    doc_pr = run._r.xpath(".//wp:docPr")
    if doc_pr:
        doc_pr[0].set("descr", "Tp Ta Tr sequential threshold selection curves and precision coverage tradeoff")
    add_caption(doc, "图1 三阈值的顺序确定。a为两域定位召回约束；b为高置信YOLO直接分支精度；c为固定Ta后VLM一致确认精度；d为自动精度 覆盖率 调用量和同覆盖增量的联合比较。")

    add_heading(doc, "8.2 代表性组合", 2)
    add_table(doc, ["Tr", "Ta", "VLM调用", "复核精度", "高置信精度", "接受 正确", "总精度", "正确保留", "同覆盖增量"], [
        ["0.30", "0.70", "166", "95.24%", "92.37%", "320 298", "93.13%", "86.38%", "+13"],
        ["0.30", "0.80", "231", "93.55%", "95.32%", "295 279", "94.58%", "80.87%", "+14"],
        ["0.40", "0.70", "134", "98.53%", "92.37%", "304 285", "93.75%", "87.69%", "+14"],
        ["0.40", "0.80", "199", "95.37%", "95.32%", "279 266", "95.34%", "81.85%", "+13"],
        ["0.40", "0.85", "283", "96.07%", "96.55%", "265 255", "96.23%", "78.46%", "+14"],
        ["0.50", "0.80", "154", "93.98%", "95.32%", "254 241", "94.88%", "83.68%", "+10"],
        ["0.80", "0.85", "84", "97.14%", "96.55%", "157 152", "96.82%", "93.25%", "+2"],
    ], widths=[1.1, 1.1, 1.8, 2.0, 2.1, 2.0, 1.8, 2.0, 2.1], font_size=7.2)
    add_para(doc, "选择0.40和0.80并非因为其单一指标最高，而是因为两个自动接受分支分别达到95%开发目标，并保留较宽的VLM研究区间。将Ta提高到0.85需多调用84次，总精度只提高0.89个百分点，少保留11个正确结果，同覆盖增量只增加1；旧0.80至0.85窄区间同覆盖增量仅加2，不能承担主要VLM实验。")

    add_heading(doc, "8.3 当前工作点的指标分解", 2)
    add_table(doc, ["指标", "结果", "解释"], [
        ["VLM调用", "199", "0.40至0.80区间"],
        ["VLM一致确认", "108项 103项正确", "确认精度95.37%"],
        ["高置信直接接受", "171项 163项正确", "直接分支精度95.32%"],
        ["总自动接受", "279项 266项正确", "总精度95.34%"],
        ["自动覆盖率", "279除以370 等于75.41%", "防止通过大量拒绝换取高精度"],
        ["正确保留率", "81.85%", "仍有约18%的正确候选进入人工复核"],
        ["VLM区间错误拦截", "32除以37 等于86.49%", "5个错类仍被错误确认"],
        ["同覆盖增量", "266减253 等于加13", "证明VLM提供了置信度排序以外的筛选信息"],
    ], widths=[3.4, 4.0, 8.6], font_size=8.4)

    add_heading(doc, "8.4 响应时间 Token消耗与准确率成本权衡", 2)
    add_heading(doc, "8.4.1 指标选择及文献依据", 3)
    add_para(doc, "选择性分类研究通常同时报告选择风险和覆盖率，而不是只报告被接受样本的精度；模型级联系统进一步联合报告路由比例、任务质量与推理成本；高效VLM研究则常报告端到端延迟、视觉Token数量和生成吞吐。基于这一惯例，本文不构造难以解释的加权效率总分，而是报告准确率 覆盖率 VLM调用率 延迟和Token五元组。该做法分别对应SelectiveNet的risk coverage分析、FrugalGPT与RouteLLM的quality cost路由思想，以及FastVLM对延迟和视觉Token的联合评估。")
    add_equation(doc, "Risk_sel = 1 - P_accept,    Coverage = N_accept / N_eligible", 15)
    add_equation(doc, "rho_VLM = N_VLM / N_eligible", 16)
    add_equation(doc, "L_VLM_mean = (1/N_VLM) sum(i in VLM) L_i,    L_VLM_p95 = Q_0.95({L_i})", 17)
    add_equation(doc, "Tok_total = sum(i in VLM) (Tok_prompt_i + Tok_completion_i)", 18)
    add_para(doc, "若需要按服务商当期价格换算费用，可使用下式。由于价格会变化，本文保留Token原始量，不把某一天的价格写成固定实验结论。")
    add_equation(doc, "Cost = (p_in Tok_prompt + p_out Tok_completion) / 10^6", 19)

    add_heading(doc, "8.4.2 YOLO本地前端耗时", 3)
    add_table(doc, ["测试域", "预处理 ms/图", "网络推理 ms/图", "后处理 ms/图", "合计 ms/图"], [
        ["公开test 838图", "0.772", "3.719", "1.456", "5.947"],
        ["实验室test 36图", "1.194", "6.120", "1.744", "9.058"],
    ], widths=[3.4, 3.1, 3.2, 3.1, 3.1], font_size=8.6)
    add_para(doc, "以上为Ultralytics在RTX 5060 Laptop GPU、640输入、batch 4条件下的profile结果。它说明YOLO实例分割前端处于毫秒级，但不包含图像解码、磁盘IO、网络通信和VLM调用，因此不能直接当作机械臂系统端到端周期。")

    add_heading(doc, "8.4.3 Qwen实测响应时间和Token", 3)
    add_table(doc, ["项目", "最终选择性路由", "全量VLM参考", "解释"], [
        ["合格候选", "370", "370", "定位有效且置信度0.40至0.90的分层验证候选"],
        ["VLM调用", "199", "370", "选择性路由只调用0.40至0.80区间"],
        ["成功返回usage", "195 97.99%", "365 98.65%", "失败请求没有Token usage"],
        ["平均响应时间", "4.919秒", "4.962秒", "客户端完整请求墙钟时间"],
        ["中位响应时间", "4.802秒", "4.889秒", "比均值更不受长尾影响"],
        ["P95响应时间", "6.626秒", "6.646秒", "95%的请求不超过该值"],
        ["累计请求时间", "978.82秒", "1836.11秒", "串行等价求和 不是并发批处理完成时间"],
        ["平均输入Token", "1532.30", "1552.05", "选择性分支195个成功请求"],
        ["其中图像Token", "1056.30", "1076.05", "双图输入的主要Token来源"],
        ["其中文本Token", "476.00", "476.00", "冻结提示词使文本Token保持一致"],
        ["平均输出Token", "147.61", "146.12", "结构化JSON响应"],
        ["平均总Token", "1679.91", "1698.16", "输入与输出Token之和"],
        ["已记录总Token", "327582", "619830", "不包含失败请求的未知消耗"],
    ], widths=[3.0, 3.4, 3.4, 6.1], font_size=7.5)
    add_para(doc, "这里的199次调用是700项分层开发样本中定位有效候选的条件统计，不是完整公开验证集的总调用量。完整公开val在自然候选分布下，0.40至0.80区间共有6405个YOLO候选；若全部实际请求Qwen，调用总量会显著增加。因此图表证明的是选择性路由相对全量语义复核的资源比例优势，不代表整套数据已完成端到端云端复核。")

    add_heading(doc, "8.4.4 三种策略的准确率与成本比较", 3)
    add_table(doc, ["策略", "VLM调用", "自动接受 正确", "接受精度", "自动覆盖率", "累计VLM时间", "已记录Token"], [
        ["纯YOLO全部接受", "0", "370 325", "87.84%", "100.00%", "0", "0"],
        ["三阈值选择性YOLO加VLM", "199", "279 266", "95.34%", "75.41%", "978.82秒", "327582"],
        ["所有合格候选均经VLM确认", "370", "253 244", "96.44%", "68.38%", "1836.11秒", "619830"],
    ], widths=[4.1, 2.0, 2.7, 2.2, 2.3, 2.7, 2.5], font_size=7.6)
    add_para(doc, "纯YOLO的87.84%不是公开test的整体分类指标，而是同一批370个定位有效分层候选上的条件正确率。全量VLM确认精度最高，但会拒绝一部分高置信且正确的YOLO结果，导致自动覆盖率和正确输出数量均低于选择性策略。三阈值策略以1.10个百分点的接受精度差异，换取少171次VLM调用、多26个自动接受和多22个正确自动输出。")
    add_equation(doc, "Saving_x = 1 - Resource_selective_x / Resource_allVLM_x", 20)
    add_para(doc, "据此，选择性策略减少46.22%的VLM调用、46.69%的累计请求时间和47.15%的已记录Token。折算到370个合格候选，VLM开销为2.646秒和885.36 Token/候选；折算到279个自动接受结果，为3.508秒和1174.13 Token/结果。后一指标包含了为拦截错误而花在最终拒绝候选上的成本。")
    add_para(doc, "在同覆盖比较中，联合机制比YOLO置信度排序多得到13个正确结果，相当于每100次VLM调用净增加6.53个同覆盖正确输出，或每10万已记录Token增加3.97个同覆盖正确输出。该资源归一化增量只用于解释当前工作点，不应跨数据集或跨服务商直接比较。")

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    run.add_picture(str(EFFICIENCY_FIGURE), width=Cm(16.0))
    doc_pr = run._r.xpath(".//wp:docPr")
    if doc_pr:
        doc_pr[0].set("descr", "Accuracy coverage latency token composition and resource savings of selective YOLO Qwen routing")
    add_caption(doc, "图2 最终三阈值工作点的条件效率。统计范围为定位有效且按置信区间分层的公开val开发样本，不是整图独立test结果。a比较纯YOLO 选择性复核和全量VLM确认的精度覆盖率；b为199次Qwen请求的响应时间经验分布；c为成功请求的Token构成；d以全量VLM为100%比较调用 累计请求时间和Token。")
    add_para(doc, "效率结论：当前系统的本地YOLO前端为毫秒级；语义复核仍为秒级云端调用，因此不能称为实时视觉系统。其效率优势来自只把不确定实例送入VLM：相对全量VLM，在保持95.34%自动接受精度的同时减少约一半语义模型资源。这一节支持的是准确性 成本折中，而不是绝对实时性。对于当前一次只移除一个物体的低频抓取规划，该延迟可以作为动作前语义确认阶段评估；真机阶段仍需重新测量端到端控制周期。")

    add_heading(doc, "9 最终提示词与真实输出示例", 1)
    add_heading(doc, "9.1 提示词设计原则", 2)
    for text in [
        "双图定位：整图标记用于明确目标，扩边裁剪保留局部语义细节。",
        "类别独立：不告诉VLM YOLO类别和置信度，防止确认偏差。",
        "类别参考简短：描述可能外观而非必须属性，避免将知识描述误当硬规则。",
        "只允许固定10类或unknown，不允许自由扩展类别。",
        "不让VLM自报0至1置信度，避免未经校准的数值进入融合。",
        "decision和证据保留用于审计，自动裁决只使用Top 1一致性。",
    ]:
        add_bullet(doc, text)

    add_heading(doc, "9.2 最终System Prompt", 2)
    add_code_paragraph(doc, "You are a construction-waste visual verifier. Classify only the magenta-marked target. Image 1 shows its location in the whole scene; Image 2 is an expanded unmarked crop of the same target. Use visible target evidence, not nearby objects. Select one of the supplied categories or unknown. Descriptions are possible appearances, not mandatory features. Do not infer invisible composition, density, stiffness, or mechanical properties. If visible evidence is insufficient or alternatives remain plausible, return ambiguous rather than forcing a class. Return JSON only with exactly: top_1_class, top_2_class, decision, evidence_for_top_1, evidence_against_top_1. decision is supported, ambiguous, or unknown. Do not output confidence. Evidence lists contain at most three short visible observations.")
    add_heading(doc, "9.3 User Prompt结构", 2)
    add_para(doc, "User Prompt要求模型识别两张图中的同一标记目标，并提供10类视觉参考。类别参考包含矿物骨料的水泥质或烧结砌体外观、瓷砖的薄平制造面、木材的纹理与纤维、石膏板的粉状芯材或纸面层、泡沫的孔隙结构、金属的反射与制造边缘、软塑料的薄膜褶皱、硬塑料的形状保持结构、纸板的纤维与层状边缘、玻璃的透射反射和锐利断口。完整冻结文本保存在700项manifest中。")

    add_heading(doc, "9.4 真实输出及裁决", 2)
    add_para(doc, "样本PRB0108中，YOLO类别为soft plastic，置信度0.4963，GT同为soft plastic。VLM输出如下：")
    add_code_paragraph(doc, '{\n  "top_1_class": "soft_plastic",\n  "top_2_class": "paperboard",\n  "decision": "ambiguous",\n  "evidence_for_top_1": [\n    "Visible crumpled folds and wrinkles",\n    "Thin flexible appearance",\n    "Printed pattern typical of plastic packaging"\n  ],\n  "evidence_against_top_1": [\n    "Could be coated paper given the opacity",\n    "No clear transparency or overlapping film layers"\n  ]\n}')
    add_para(doc, "虽然decision为ambiguous，但VLM Top 1与YOLO同为soft plastic，因此g_i等于1，程序接受原YOLO类别，reason记录为top1 agreement。该例体现了当前规则中“不考虑ambiguous”的准确含义：不是删除审计字段，而是不让它改变自动采用判断。")

    add_heading(doc, "10 论文表述 科学边界与独立测试", 1)
    add_heading(doc, "10.1 可用于论文的方法表述", 2)
    add_para(doc, "本文构建了一个顺序校准的选择性感知流程。候选下限Tp由公开域和实验室域Mask IoU50定位召回约束确定；高置信自动接受阈值Ta由YOLO直接分支达到预设类别可靠性目标的最低置信度确定；在固定Ta后，VLM复核下界Tr由Top 1一致确认精度确定。最终通过总自动接受精度、覆盖率、正确保留率、错误拦截率、调用次数和同覆盖YOLO对照评估语义复核的增量价值。")

    add_heading(doc, "10.2 当前可以主张", 2)
    for text in [
        "三个阈值各有独立职责，未用人为权重把召回、精度和成本混成一个总分。",
        "在定位有效的分层验证样本上，0.40至0.80区间的Top 1一致确认精度为95.37%。",
        "联合方法在279项同覆盖下得到266个正确结果，比纯YOLO置信度Top K多13项。",
        "VLM的作用是提高自动接受子集的类别可靠性，而不是提高mask mAP或实例发现召回。",
        "相对所有合格候选都调用VLM，当前路由减少46.22%调用 46.69%累计请求时间和47.15%已记录Token。",
    ]:
        add_bullet(doc, text)

    add_heading(doc, "10.3 当前不能主张", 2)
    for text in [
        "不能把0.02 0.40 0.80称为独立测试最优阈值。",
        "不能把定位有效条件下95.34%的选择性分类精度写成完整流水线端到端精度。",
        "不能声称VLM纠正了YOLO漏检、重复候选或错误掩膜。",
        "不能把95%开发目标写成机械臂安全阈值或跨场景泛化保证。",
        "不能因YOLO为毫秒级就称整个流水线实时，VLM分支平均响应仍约4.92秒。",
        "不能回到val继续寻找更漂亮的阈值，再把test当作第二个开发集。",
    ]:
        add_bullet(doc, text)

    add_heading(doc, "10.4 独立test一次性验证协议", 2)
    for text in [
        "冻结模型权重哈希、10类映射、640输入、NMS 0.70、max det 300和候选生成方式。",
        "冻结双图生成、提示词、Qwen版本、temperature和Top 1一致性采用规则。",
        "只运行Tp 0.02、Tr 0.40、Ta 0.80，不根据test结果重新调参。",
        "同时报告全候选端到端结果和定位有效条件下的语义复核结果。",
        "报告接受精度、覆盖率、正确保留率、错误拦截率、VLM调用次数和同覆盖增量。",
        "记录每次VLM客户端墙钟时间和prompt completion image Token；同时报告均值 中位数 P95 总量和失败率。",
        "若结果未复现，应如实报告失败，不返回验证集重新选择。",
    ]:
        add_number(doc, text)

    add_heading(doc, "10.5 效率评价参考文献", 2)
    add_table(doc, ["编号", "文献", "本文采用的评价思想"], [
        ["1", "Geifman Y, El Yaniv R. SelectiveNet. ICML 2019. https://proceedings.mlr.press/v97/geifman19a.html", "选择风险与覆盖率必须联合报告"],
        ["2", "Chen L, Zaharia M, Zou J. FrugalGPT. arXiv 2305.05176, 2023. https://arxiv.org/abs/2305.05176", "级联系统联合比较性能与调用成本"],
        ["3", "Ong I et al. RouteLLM. arXiv 2406.18665, 2024. https://arxiv.org/abs/2406.18665", "以路由比例和质量成本权衡评价动态模型选择"],
        ["4", "Vasu P K A et al. FastVLM. CVPR 2025. https://openaccess.thecvf.com/content/CVPR2025/html/Vasu_FastVLM_Efficient_Vision_Encoding_for_Vision_Language_Models_CVPR_2025_paper.html", "联合报告输入分辨率 视觉Token和VLM延迟"],
        ["5", "Wu Y C et al. Confidence aware Contrastive Learning for Selective Classification. ICML 2024. https://proceedings.mlr.press/v235/wu24s.html", "在不同覆盖度下比较选择风险"],
    ], widths=[1.0, 10.2, 5.0], font_size=7.0)

    add_para(doc, "最终判断：当前三阈值已经从经验路由示例收敛为可复现的顺序验证流程。Tp由两域完整定位曲线确定，Ta和Tr由冻结Top 1一致规则下的局部条件精度确定，覆盖率和同覆盖对照用于限制拒绝策略带来的表面高精度；响应时间 Token和调用率则刻画实现该精度所需的资源。当前优势是相对全量VLM减少约一半语义调用，而非达到实时推理。下一步应执行一次性独立test并同步记录准确率 覆盖率 延迟和Token，而不是继续在验证集上扩展阈值网格。", bold_lead="最终判断：")

    doc.add_page_break()
    add_heading(doc, "附录A 完整分置信段结果", 1)
    add_table(doc, ["置信区间", "定位有效候选", "YOLO正确", "Top 1一致接受", "接受正确", "接受精度", "正确保留", "错误拦截"], [
        ["0.30至0.40", "32", "20", "16", "13", "81.25%", "65.00%", "9除以12"],
        ["0.40至0.50", "45", "37", "25", "25", "100.00%", "67.57%", "8除以8"],
        ["0.50至0.60", "39", "30", "15", "15", "100.00%", "50.00%", "9除以9"],
        ["0.60至0.70", "50", "40", "28", "27", "96.43%", "67.50%", "9除以10"],
        ["0.70至0.80", "65", "55", "40", "36", "90.00%", "65.45%", "6除以10"],
        ["0.80至0.85", "84", "79", "70", "68", "97.14%", "86.08%", "3除以5"],
        ["0.85至0.90", "87", "84", "75", "73", "97.33%", "86.90%", "1除以3"],
    ], widths=[2.4, 2.3, 2.0, 2.3, 2.0, 2.0, 2.0, 2.0], font_size=7.3)
    add_para(doc, "0.30至0.40区间的一致接受精度仅81.25%，是Tr不能保持0.30的直接证据。0.70至0.80区间降至90%，说明确认性能不是YOLO置信度的简单单调函数。")

    add_heading(doc, "附录B 证据文件与复现入口", 1)
    add_table(doc, ["证据主题", "文件", "用途"], [
        ["两域Tp曲线", "artifacts/waste10_full_C_validation_thresholds_20260923", "公开和实验室完整val候选 召回和候选数"],
        ["700项分层清单", "artifacts/waste10_full_C_vlm_probability_recalibration_20260923/manifest.json", "冻结双图 提示词 样本与纳入概率"],
        ["Qwen缓存结果", "artifacts/waste10_full_C_vlm_probability_recalibration_20260923/qwen_replay_final/result.json", "Top 1和可见证据"],
        ["Top 1阈值复算", "artifacts/top1_agreement_threshold_reassessment_20260924", "置信段表 阈值网格和最终工作点"],
        ["VLM效率汇总", "artifacts/top1_agreement_threshold_reassessment_20260924/vlm_efficiency_summary.json", "响应时间 Token 调用节省和测量边界"],
        ["正式运行入口", "scripts/llm/run_pure_qwen_verifier.py", "纯三阈值Qwen复核"],
        ["裁决实现", "wastekg/perception/pure_qwen_verifier.py", "Top 1一致采用且不改类"],
        ["分析脚本", "paper_experiments/scripts/analyze_top1_agreement_thresholds.py", "自动复算Tr和Ta"],
        ["绘图脚本", "paper_experiments/scripts/plot_three_threshold_selection.py", "生成三阈值四面板图"],
        ["效率脚本", "paper_experiments/scripts/summarize_vlm_efficiency.py", "复算VLM耗时 Token和效率图 不调用API"],
    ], widths=[3.4, 8.4, 4.2], font_size=7.6)

    doc.save(OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    build()
