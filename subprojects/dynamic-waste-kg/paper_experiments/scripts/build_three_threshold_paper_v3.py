"""Build a paper-ready, fully worked three-threshold report using V3 prompt."""

from __future__ import annotations

import json
from pathlib import Path
import sys

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.shared import Cm, Pt

from build_three_threshold_word_revision import (
    TEMPLATE,
    add_bullet,
    add_caption,
    add_code_paragraph,
    add_equation,
    add_heading,
    add_number,
    add_para,
    add_table,
    clear_body,
    configure_document,
    configure_header_and_page_number,
    remove_paragraph_border,
    set_run_font,
)


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.llm.pure_qwen_prompt import (  # noqa: E402
    CATEGORY_REFERENCE as FROZEN_CATEGORY_REFERENCE,
    SYSTEM_PROMPT_V3 as FROZEN_SYSTEM_V3,
)

OUTPUT = ROOT / "paper_experiments" / "docs" / "YOLO_VLM三阈值确定与独立测试证据_20260925_V3论文版.docx"
FIGURE = ROOT / "paper_experiments" / "figures" / "three_threshold_selection_20260924.png"
EFFICIENCY_FIGURE = ROOT / "paper_experiments" / "figures" / "vlm_efficiency_20260924.png"


SYSTEM_V3 = (
    "You are a construction-waste visual verifier. Classify only the magenta-marked "
    "target. Image 1 shows its location in the whole scene; Image 2 is an expanded "
    "unmarked crop of the same target. Use visible evidence from the target, not nearby "
    "objects. Select one category from the supplied category set or unknown. Category "
    "descriptions show possible appearances, not mandatory features. Do not infer "
    "invisible composition, density, stiffness, or mechanical properties. If visible "
    "evidence is insufficient, use unknown. Return JSON only with exactly: top_1_class, "
    "top_2_class, evidence_for_top_1, evidence_against_top_1. Do not output confidence. "
    "Evidence lists contain at most three short visible observations."
)

CATEGORY_REFERENCE = {
    "mineral_aggregate": ["concrete-, mortar-, brick-, masonry-, or stone-like construction fragment; may show a dense granular/cement-like body, embedded aggregate, or a fairly uniform fired-masonry body"],
    "tile": ["thin flat manufactured fragment; may show a smooth face and sharp angular fracture edges"],
    "wood": ["may show directional grain, elongated fibres, splinters, or a manufactured board form"],
    "gypsum_board": ["support when a pale powdery core, broken gypsum-like cross-section, or visible paper-facing/core layers are present; flatness or pale colour alone is insufficient"],
    "foam": ["cellular, porous, or bead-like structure visible on a surface or fracture"],
    "metal": ["may show sheet folds, manufactured edges, concentrated reflections, coating, or oxidation"],
    "soft_plastic": ["thin film, bag, wrap, or flexible packaging with visible folds, wrinkles, or overlapping film layers; curvature alone is insufficient"],
    "hard_plastic": ["shape-retaining plastic object such as a rigid fragment, container, pipe, or conduit; a curved pipe remains hard plastic unless visibly a thin film or bag"],
    "paperboard": ["paper-based sheet or board with fibres, layered edges, corrugation, printing, folds, or torn paper edges"],
    "glass": ["may transmit background, show concentrated reflections, and have sharp fracture-like edges"],
}


def pct(num: float, den: float, digits: int = 2) -> str:
    return f"{100 * num / den:.{digits}f}%" if den else "未定义"


def add_figure(doc, path: Path, caption: str, alt: str, width_cm: float = 16.0) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    run.add_picture(str(path), width=Cm(width_cm))
    nodes = run._r.xpath(".//wp:docPr")
    if nodes:
        nodes[0].set("descr", alt)
    add_caption(doc, caption)


def add_term(doc, term: str, definition: str) -> None:
    add_para(doc, f"{term}：{definition}", bold_lead=f"{term}：")


def build() -> None:
    if SYSTEM_V3 != FROZEN_SYSTEM_V3 or CATEGORY_REFERENCE != FROZEN_CATEGORY_REFERENCE:
        raise RuntimeError("Word prompt text differs from the production V3 prompt module")
    doc = Document(TEMPLATE)
    clear_body(doc)
    configure_document(doc)
    configure_header_and_page_number(doc.sections[0])
    header = doc.sections[0].header.paragraphs[0]
    header.clear()
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    set_run_font(header.add_run("YOLO VLM三阈值确定与独立测试证据  |  2026-09-25"), size=8)
    doc.core_properties.title = "YOLO VLM三阈值确定与独立测试证据"
    doc.core_properties.subject = "模型C选择性Qwen复核的方法 计算过程与独立测试"

    # Cover
    p = doc.add_paragraph(style="Title")
    remove_paragraph_border(p)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(72)
    set_run_font(p.add_run("YOLO VLM三阈值确定与独立测试证据"), size=22, bold=True)
    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_run_font(p2.add_run("包含原始计数 逐步计算 表头释义与精简运行版V3提示词"), size=12.5, bold=True)
    p3 = doc.add_paragraph()
    p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p3.paragraph_format.space_before = Pt(18)
    set_run_font(p3.add_run("动态建筑废弃物视觉感知研究\n论文方法与结果支撑稿\n版本 2026-09-25"), size=10)
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    add_heading(doc, "摘要", 1)
    add_para(doc, "本报告给出候选保留阈值Tp、VLM复核下界Tr和YOLO直接接受阈值Ta的完整确定过程。三个阈值不通过加权总分共同搜索，而是按照定位召回、直接分支类别可靠性和VLM一致确认可靠性依次确定。验证集开发得到Tp=0.02、Tr=0.40、Ta=0.80。独立公开测试集包含838幅图像和17684个标注实例。模型C的mask mAP50为87.71%，mask mAP50–95为68.52%。在自然分布的中置信区间共有4108个候选，分层抽取400个候选调用Qwen，其中399次成功返回。后分层估计表明，VLM确认后的条件语义精度为94.37%，但包含定位无效候选时的端到端接受精度仅为66.05%。三阈值端到端候选选择的估计精度为90.50%，比相同输出数量的纯YOLO置信度排序高0.53个百分点；bootstrap 95%区间跨越零，因此该增量尚不能解释为统计上稳定的性能提升。本文据此将VLM的作用限定为对定位有效候选进行类别确认，而不声称其提高实例发现或掩膜质量。")
    add_equation(doc, "Tp = 0.02,    Tr = 0.40,    Ta = 0.80")
    add_para(doc, "本版同时冻结精简运行版V3提示词。V3删除了不参与程序裁决的decision字段，仅保留Top 1、Top 2和可见证据。已有阈值开发与独立测试响应由V2提示词产生；V3只改变输出接口，尚未重新调用同一批400个样本，因此论文中不得把既有数值写成V3重跑结果。", bold_lead="版本边界：")

    add_heading(doc, "1 研究问题与冻结实验条件", 1)
    add_heading(doc, "1.1 研究问题", 2)
    add_para(doc, "该视觉流水线先由YOLO11n seg发现实例并给出类别，再仅对不确定候选调用视觉语言模型。研究问题不是VLM能否取代实例分割，而是：在保持YOLO几何输出不变的条件下，能否用较少的VLM调用提高自动接受结果的类别可靠性。")
    add_table(doc, ["问题", "对应阈值或指标", "判定依据"], [
        ["多低的YOLO候选仍值得保留", "Tp", "Mask IoU≥0.50的一对一定位召回"],
        ["多高的YOLO置信度可直接接受", "Ta", "高置信直接分支的类别正确率"],
        ["从何处开始调用VLM有意义", "Tr", "VLM Top 1与YOLO一致时的确认精度"],
        ["VLM是否提供增量信息", "同覆盖正确数增量", "与输出数量相同的纯YOLO Top K比较"],
        ["代价是否可接受", "调用率 延迟 Token", "选择性复核与全量复核比较"],
    ], widths=[5.2, 4.0, 7.0], font_size=8.8)

    add_heading(doc, "1.2 模型 类别与后处理冻结", 2)
    add_table(doc, ["冻结项", "取值", "为何必须冻结"], [
        ["模型", "10类模型C best.pt", "阈值只对该权重成立"],
        ["权重SHA 256", "76511f0d…faddd79", "防止同名权重被替换"],
        ["类别", "mineral aggregate tile wood gypsum board foam metal soft plastic hard plastic paperboard glass", "brick与concrete已并入mineral aggregate"],
        ["输入", "640×640", "置信度和小目标表现随分辨率变化"],
        ["NMS", "IoU=0.70", "改变NMS会改变重复候选数量"],
        ["候选上限", "max det=300", "限制单图候选数"],
        ["VLM", "Qwen3.8 Max temperature=0 thinking关闭", "减少生成随机性"],
        ["VLM输入", "整图洋红标记加30%扩边无标记裁剪", "整图定位目标 裁剪图提供局部细节"],
        ["最终类别", "VLM只确认YOLO 不改类", "避免把VLM新类别直接写入实例结果"],
    ], widths=[3.2, 6.2, 6.8], font_size=8.0)

    add_heading(doc, "1.3 数据角色必须分开", 2)
    add_table(doc, ["数据层", "规模", "用途", "能否调阈值"], [
        ["公开验证集", "797图 20608 GT", "计算Tp完整曲线 构造Tr和Ta开发样本", "可以"],
        ["实验室验证集", "36图 92 GT", "检查Tp在实验室域是否损失召回", "可以"],
        ["公开测试集", "838图 17684 GT", "冻结阈值后一次性检验", "不可以"],
        ["公开测试中置信候选样本", "4层各100项 共400项 来自247图", "估计4108个中置信候选的Qwen结果", "不可以"],
    ], widths=[4.0, 3.5, 6.0, 2.7], font_size=8.4)
    add_para(doc, "阈值由验证集确定，测试集只回答该工作点是否能迁移。若根据测试结果重新移动阈值，测试集就会变成第二个验证集，后续必须另找新的独立测试集。")

    add_heading(doc, "2 三阈值路由与V3裁决规则", 1)
    add_heading(doc, "2.1 四个置信度区间", 2)
    add_equation(doc, "C < Tp: discard;   Tp ≤ C < Tr: manual review;   Tr ≤ C < Ta: VLM review;   C ≥ Ta: accept")
    add_table(doc, ["区间", "当前范围", "处理", "自动输出类别"], [
        ["极弱候选", "C<0.02", "丢弃", "无"],
        ["低置信候选", "0.02≤C<0.40", "保留并进入人工复核", "无"],
        ["中置信候选", "0.40≤C<0.80", "调用VLM", "仅当VLM Top 1等于YOLO类别时输出原YOLO类别"],
        ["高置信候选", "C≥0.80", "不调用VLM", "直接输出YOLO类别"],
    ], widths=[3.0, 3.2, 4.5, 5.5], font_size=8.3)

    add_heading(doc, "2.2 V3的唯一自动裁决变量", 2)
    add_para(doc, "设第i个候选的YOLO类别为cY,i，VLM独立Top 1为cV,i。程序只计算两者是否一致：")
    add_equation(doc, "gi = 1  if cV,i = cY,i; otherwise gi = 0", 1)
    add_para(doc, "这里的1和0不是概率。gi=1表示两个模型给出同一类别名；gi=0表示不同、unknown、响应失败或格式非法。中置信候选仅在gi=1时接受。VLM给出的Top 2和证据只用于审计错误，不进入阈值或加权融合。")
    add_equation(doc, "zi = 1(Ci ≥ Ta) + 1(Tr ≤ Ci < Ta) × gi", 2)
    add_para(doc, "zi=1表示该候选进入自动输出；zi=0表示不自动输出。两个加号分支不会同时成立，因此式中不会出现zi=2。")

    add_heading(doc, "3 表头与统计口径释义", 1)
    add_para(doc, "下列定义应置于论文方法或补充材料中。它们决定同一个百分比的分子和分母，不能只在表格中写缩写。")
    add_table(doc, ["表头", "定义", "计算方式或注意事项"], [
        ["图像数 Images", "参与统计的独立图像文件数", "连续帧仍按图像文件计数 不等于独立实物数"],
        ["GT", "数据集中标注的实例总数", "本研究使用实例分割多边形标签"],
        ["候选 Candidates", "YOLO置信度达到给定下限的预测实例数", "包括正确实例 重复预测 错误掩膜和背景误检"],
        ["匹配 Matched", "与某个GT完成类别无关一对一匹配的候选数", "要求Mask IoU≥0.50；同一GT最多归给一个候选"],
        ["未匹配 Unmatched", "未取得一对一GT匹配的候选数", "候选数减匹配数；可能是重复预测 弱重叠或无重叠"],
        ["类别正确 Class correct", "匹配后YOLO类别与对应GT类别一致的候选数", "必须先定位有效再判断类别"],
        ["定位召回 Mask recall@0.50", "GT中至少被一个预测匹配的比例", "Matched除以GT"],
        ["候选匹配率", "候选中定位有效的比例", "Matched除以Candidates；不是YOLO官方precision"],
        ["匹配后分类准确率", "定位有效候选中类别正确比例", "Class correct除以Matched"],
        ["VLM调用 VLM calls", "落入Tr至Ta且实际需要复核的候选数", "不等于成功响应数"],
        ["一致确认 Accepted", "VLM Top 1与YOLO类别相同的候选数", "VLM不更改类别"],
        ["确认正确 Accepted correct", "一致确认且YOLO类别等于GT的候选数", "仅在有GT的离线评价中可计算"],
        ["确认精度", "VLM一致确认中真正类别正确的比例", "Accepted correct除以Accepted"],
        ["自动覆盖率", "合格候选中被系统自动输出的比例", "Accepted total除以Eligible"],
        ["正确保留率", "原本正确的候选中仍被系统自动接受的比例", "Accepted correct除以Eligible correct"],
        ["错误拦截率", "原本错误的候选中被阻止自动输出的比例", "Wrong blocked除以Eligible wrong"],
        ["同覆盖YOLO正确数", "纯YOLO按置信度从高到低取与联合方法相同数量时的正确数", "用于排除少输出带来的表面高精度"],
        ["扩展权重", "某置信层总体候选数除以该层样本数", "用于把分层样本还原到自然总体 不用于加权挑阈值"],
        ["pp", "百分点 percentage points", "95%减90%等于5 pp 不是相对提高5%"],
    ], widths=[3.4, 6.2, 6.6], font_size=7.4)

    add_heading(doc, "4 Tp的确定 候选保留阈值", 1)
    add_heading(doc, "4.1 为什么先确定Tp", 2)
    add_para(doc, "Tp决定哪些预测实例还有机会进入后续流程。如果Tp过高，真实物体在进入VLM前已经丢失；如果Tp过低，重复候选和背景误检会迅速增加。VLM只能判断传入目标的类别，不能恢复被YOLO漏掉的实例，因此Tp首先按定位召回选择。")
    add_heading(doc, "4.2 计算规则", 2)
    add_para(doc, "以0.01作为候选缓存的低阈值参考。对公开域和实验室域分别计算Mask IoU≥0.50的一对一定位召回，并限定相对于0.01的绝对召回损失不超过1个百分点。最后取满足两域约束的最大阈值。")
    add_equation(doc, "Rd(t) = Nd,matched(t) / Nd,GT", 3)
    add_equation(doc, "Lossd(t) = Rd(0.01) - Rd(t)", 4)
    add_equation(doc, "Tp = max { t : Lossd(t) ≤ 0.01 for every domain d }", 5)
    add_table(doc, ["t", "公开候选", "公开匹配", "公开计算", "公开损失 pp", "实验室候选", "实验室匹配", "实验室计算", "两域合格"], [
        ["0.01", "40245", "19272", "19272/20608=93.517%", "0", "96", "90", "90/92=97.826%", "基准"],
        ["0.02", "35424", "19133", "19133/20608=92.843%", "0.675", "96", "90", "90/92=97.826%", "是"],
        ["0.03", "32982", "19052", "19052/20608=92.450%", "1.068", "92", "90", "90/92=97.826%", "否"],
        ["0.05", "30303", "18916", "18916/20608=91.790%", "1.728", "91", "90", "90/92=97.826%", "否"],
        ["0.10", "26963", "18671", "18671/20608=90.601%", "2.916", "91", "90", "90/92=97.826%", "否"],
    ], widths=[1.0, 1.7, 1.6, 3.0, 1.6, 1.7, 1.7, 2.5, 1.4], font_size=6.8)
    add_heading(doc, "4.3 逐步代入", 2)
    add_number(doc, "公开域基准召回为19272÷20608=0.93517，即93.517%。")
    add_number(doc, "当t=0.02时，公开域召回为19133÷20608=0.92843，即92.843%。绝对损失为93.517%−92.843%=0.675个百分点，小于1个百分点。")
    add_number(doc, "实验室域在0.01和0.02下均匹配90个GT，因此召回都为90÷92=97.826%，损失为0。")
    add_number(doc, "当t=0.03时，公开域损失扩大为93.517%−92.450%=1.068个百分点，首次超过预设上限。")
    add_number(doc, "因此满足两域约束的最大测试阈值是0.02，确定Tp=0.02。")
    add_para(doc, "从0.01提高到0.02，公开域候选减少40245−35424=4821个，占4821÷40245=11.98%；同时只减少139个已匹配实例。该结果说明0.02能去除一批极弱候选，而定位召回损失仍在预设范围内。")

    add_heading(doc, "5 Ta的确定 YOLO直接接受阈值", 1)
    add_heading(doc, "5.1 为什么先于Tr确定Ta", 2)
    add_para(doc, "Ta决定哪些候选完全不调用VLM。若Ta变化，VLM复核区间的上界和样本构成都随之变化。因此先用YOLO自身可靠性固定Ta，再在固定Ta下寻找Tr。")
    add_heading(doc, "5.2 计算规则与原始数", 2)
    add_equation(doc, "Phigh(t) = N(C ≥ t and YOLO class correct) / N(C ≥ t)", 6)
    add_para(doc, "开发阶段预先采用95%的点估计可靠性目标，并在测试过的Ta网格中选择首次达到该目标的最低阈值。该95%是开发准则，不是机械臂安全概率，也不表示95%置信区间的下限超过95%。")
    add_table(doc, ["候选Ta", "直接接受数 n", "其中正确 x", "代入 x/n", "点估计", "是否达到95%"], [
        ["0.70", "236", "218", "218/236", "92.37%", "否"],
        ["0.80", "171", "163", "163/171", "95.32%", "是"],
        ["0.85", "87", "84", "84/87", "96.55%", "是"],
    ], widths=[2.2, 2.8, 2.7, 2.5, 2.7, 3.2], font_size=8.5)
    add_number(doc, "Ta=0.70时，直接分支正确率为218÷236=92.37%，低于95%，因此不能选0.70。")
    add_number(doc, "Ta=0.80时，直接分支正确率为163÷171=95.32%，首次达到95%，因此Ta=0.80。")
    add_number(doc, "Ta=0.85虽达到96.55%，但会把0.80至0.85之间的84个候选转交VLM，只换取1.23个百分点的开发样本精度提升，增加了调用负担。")
    add_para(doc, "这些数值来自按置信区间分层且定位有效的验证样本，描述的是条件类别可靠性。独立测试中必须单独检查其是否复现，不能把验证集95.32%直接当作测试结论。")

    add_heading(doc, "6 Tr的确定 VLM复核下界", 1)
    add_heading(doc, "6.1 VLM确认精度", 2)
    add_para(doc, "固定Ta=0.80后，候选若位于Tr≤C<0.80则调用VLM。VLM只在Top 1等于YOLO类别时确认。确认精度的分母不是VLM调用数，而是VLM与YOLO一致的数量，因为不一致候选不会自动输出。")
    add_equation(doc, "Pagree(r,0.80) = N(VLM Top1=YOLO and YOLO correct) / N(VLM Top1=YOLO)", 7)
    add_table(doc, ["候选Tr", "VLM调用", "一致确认 n", "确认正确 x", "代入 x/n", "确认精度", "达到95%"], [
        ["0.30", "231", "124", "116", "116/124", "93.55%", "否"],
        ["0.40", "199", "108", "103", "103/108", "95.37%", "是"],
        ["0.50", "154", "83", "78", "78/83", "93.98%", "否"],
        ["0.60", "115", "68", "63", "63/68", "92.65%", "否"],
        ["0.70", "65", "40", "36", "36/40", "90.00%", "否"],
    ], widths=[2.0, 2.3, 2.5, 2.5, 2.3, 2.6, 2.3], font_size=7.8)
    add_heading(doc, "6.2 逐步代入与非单调性", 2)
    add_number(doc, "Tr=0.30时，231个候选调用VLM，124个得到Top 1一致，其中116个类别正确，确认精度116÷124=93.55%，未达到目标。")
    add_number(doc, "Tr=0.40时，199个候选调用VLM，108个一致，其中103个正确，确认精度103÷108=95.37%，首次达到目标。")
    add_number(doc, "因此在预先测试的0.10步长网格上，0.30失败而0.40通过，选择Tr=0.40。")
    add_number(doc, "Tr继续升高后精度没有单调增加。0.70至0.80置信段中，VLM确认40项但仅36项正确，导致90.00%。这说明错误YOLO与VLM可能产生相同的语义偏差，不能假设更高置信度必然带来更可靠的双模型一致。")
    add_para(doc, "Tr=0.40是验证集工作点，不是数学意义上的连续全局最优。当前只比较预设网格；在0.30和0.40之间继续细搜会增加对验证集的适配风险，且独立测试已用于检验这一固定点。", bold_lead="解释边界：")

    add_heading(doc, "7 三阈值组合后的验证集计算", 1)
    add_heading(doc, "7.1 两个自动接受分支", 2)
    add_table(doc, ["分支", "候选或确认", "正确", "错误", "精度"], [
        ["高置信YOLO直接接受 C≥0.80", "171", "163", "8", "163/171=95.32%"],
        ["VLM一致确认 0.40≤C<0.80", "108", "103", "5", "103/108=95.37%"],
        ["合计自动接受", "171+108=279", "163+103=266", "8+5=13", "266/279=95.34%"],
    ], widths=[5.2, 3.4, 2.5, 2.3, 3.0], font_size=8.5)
    add_heading(doc, "7.2 为什么还要报告覆盖率", 2)
    add_para(doc, "只报告95.34%会隐藏系统拒绝了多少候选。开发样本中，Tr以上共有370个定位有效候选，系统自动接受279个：")
    add_equation(doc, "Automatic coverage = 279 / 370 = 75.41%", 8)
    add_para(doc, "370个候选中原本有325个类别正确，联合流程保留266个：")
    add_equation(doc, "Correct retention = 266 / 325 = 81.85%", 9)
    add_para(doc, "在0.40至0.80复核区间内共有37个YOLO错类，VLM阻止其中32个进入自动输出：")
    add_equation(doc, "Wrong blocking = 32 / 37 = 86.49%", 10)

    add_heading(doc, "7.3 为什么要与同覆盖纯YOLO比较", 2)
    add_para(doc, "如果联合方法只输出279项，而纯YOLO输出370项，二者精度不能直接归因于VLM，因为少输出本身就会提高精度。公平做法是让纯YOLO也只输出279项，即按置信度取前279项。该对照正确253项，联合方法正确266项：")
    add_equation(doc, "Delta N at K=279 = 266 - 253 = +13 correct outputs", 11)
    add_para(doc, "该结果说明在验证样本上，VLM一致性提供了YOLO置信度排序之外的信息。不过这是开发样本结果，必须由测试集确认。")

    add_heading(doc, "8 阈值选择图及阅读方法", 1)
    add_figure(doc, FIGURE, "图1 三阈值的顺序确定。a用于Tp；b用于Ta；c在固定Ta后用于Tr；d展示组合工作点的精度 覆盖率 调用量和同覆盖增量。", "Sequential selection of Tp Ta and Tr from localization recall direct branch precision and VLM agreement precision")
    add_para(doc, "图1a中，Tp不是根据候选精度最高点选择，而是找召回损失约束最后一个合格点；0.02合格而0.03首次越界。图1b中，Ta取直接分支首次达到95%点估计的0.80。图1c中，在Ta固定为0.80后，Tr=0.30未达到95%，0.40首次达到。图1d不是用于计算一个加权总分，而是检查所选工作点是否通过减少覆盖率换取表面高精度，以及VLM调用量是否合理。")

    add_heading(doc, "9 独立公开测试结果", 1)
    add_heading(doc, "9.1 YOLO实例分割基线", 2)
    add_table(doc, ["输出", "Precision", "Recall", "mAP50", "mAP50–95"], [
        ["Bounding box", "87.92%", "83.61%", "88.58%", "78.12%"],
        ["Instance mask", "87.67%", "83.16%", "87.71%", "68.52%"],
    ], widths=[4.2, 3.0, 3.0, 3.0, 3.0], font_size=8.8)
    add_para(doc, "这些是Ultralytics官方实例分割评价结果，评价838幅测试图像。VLM不生成也不修改框和掩膜，因此任何YOLO加VLM实验都不能宣称提高上述mask mAP或mask recall。")

    add_heading(doc, "9.2 自然候选总体", 2)
    add_table(doc, ["置信区间", "候选数", "处理"], [
        ["0.01≤C<0.02", "3339", "低于Tp 丢弃"],
        ["0.02≤C<0.40", "10273", "人工复核"],
        ["0.40≤C<0.80", "4108", "Qwen总体"],
        ["C≥0.80", "13080", "YOLO直接接受"],
    ], widths=[4.0, 3.0, 9.2], font_size=8.8)
    add_para(doc, "测试集共有17684个GT。候选数可以大于GT数，因为低阈值会产生重复预测和背景误检。候选与GT的关系必须通过一对一Mask IoU匹配确定，不能把每个候选都当作一个真实物体。")

    add_heading(doc, "9.3 中置信区间的分层抽样", 2)
    add_table(doc, ["置信层", "总体Nh", "样本nh", "扩展权重 wh=Nh/nh", "样本唯一图像", "成功响应"], [
        ["0.40–0.50", "845", "100", "8.45", "82", "100"],
        ["0.50–0.60", "860", "100", "8.60", "83", "100"],
        ["0.60–0.70", "971", "100", "9.71", "85", "100"],
        ["0.70–0.80", "1432", "100", "14.32", "93", "99"],
        ["合计", "4108", "400", "不适用", "247 去重", "399"],
    ], widths=[2.6, 2.2, 2.0, 3.6, 2.8, 2.5], font_size=8.0)
    add_para(doc, "每层固定抽取100项，因此样本不是按自然比例抽取。总体估计时必须把每层样本计数乘以扩展权重。例如0.40至0.50层样本中Qwen接受43项，则估计该层总体接受数为43×8.45=363.35项。四层估计相加得到整个0.40至0.80总体的估计值。")

    doc.add_page_break()
    add_heading(doc, "9.4 400项原始样本结果", 2)
    add_table(doc, ["量", "计数", "计算", "结果"], [
        ["定位有效", "237", "237/400", "59.25%"],
        ["YOLO类别正确", "188", "188/400", "47.00% 候选端到端"],
        ["Qwen一致确认", "207", "207/400", "51.75% 接受率"],
        ["确认且定位有效", "137", "137/207", "66.18% 接受掩膜纯度"],
        ["确认且类别正确", "129", "129/207", "62.32% 端到端接受精度"],
        ["确认后错类", "8", "129/137", "94.16% 定位有效条件语义精度"],
        ["确认但定位无效", "70", "70/207", "33.82%"],
    ], widths=[4.2, 2.2, 3.6, 6.2], font_size=8.2)
    add_para(doc, "同一组数据可以得到62.32%和94.16%两个精度，原因是分母不同。62.32%=129÷207，把定位无效的70项也视为自动输出错误；94.16%=129÷137，只在定位有效的确认候选中评价类别。前者衡量完整候选流水线，后者隔离VLM的语义确认能力。论文必须同时报告并明确分母。")

    add_heading(doc, "9.5 后分层总体估计", 2)
    add_table(doc, ["估计量", "估计计数", "分母", "估计比例"], [
        ["Qwen一致确认", "2201.05", "4108", "53.58%"],
        ["确认且类别正确", "1453.77", "2201.05", "66.05% 端到端接受精度"],
        ["确认且定位有效", "1540.54", "2201.05", "69.99% 接受定位纯度"],
        ["定位有效确认中的类别正确", "1453.77", "1540.54", "94.37% 条件语义精度"],
    ], widths=[4.7, 3.0, 3.0, 5.5], font_size=8.4)
    add_para(doc, "后分层权重只用于还原四个置信层在测试总体中的不同占比，没有参与阈值选择，也不是人为加权性能分数。")

    add_heading(doc, "9.6 三阈值端到端候选选择", 2)
    add_table(doc, ["组成", "自动输出", "正确输出", "说明"], [
        ["C≥0.80直接分支", "13080", "12376", "按Tp总体的一对一固定匹配计数"],
        ["0.40≤C<0.80 Qwen估计", "2201.05", "1453.77", "由400项分层样本外推"],
        ["联合总计", "15281.05", "13829.77", "估计精度13829.77/15281.05=90.50%"],
        ["相同数量纯YOLO Top K", "15281", "13748", "精度89.97%"],
        ["联合减纯YOLO", "约0", "+81.77", "+0.53个百分点"],
    ], widths=[4.5, 3.0, 3.0, 5.7], font_size=8.3)
    add_equation(doc, "Estimated pipeline precision = 13829.77 / 15281.05 = 90.50%", 12)
    add_equation(doc, "Equal-output gain = 13829.77 - 13748 = 81.77 correct outputs", 13)
    add_para(doc, "分层candidate bootstrap的95%区间为−64.81至+219.32个正确输出，包含零；联合精度区间为89.53%至91.44%。因此独立测试只支持“点估计略高”，不支持“已证明稳定提高”。这也是最终论文中必须保留的证据边界。")

    add_heading(doc, "10 离线掩膜纯度与完整度诊断", 1)
    add_para(doc, "该诊断不新增在线掩膜阈值，仅解释为何VLM条件语义精度较高而端到端接受精度较低。设P为预测掩膜，G为参考GT：")
    add_equation(doc, "Purity = area(P intersect G) / area(P)", 14)
    add_equation(doc, "Completeness = area(P intersect G) / area(G)", 15)
    add_table(doc, ["中置信总体4108项", "计数或中位数", "解释"], [
        ["一对一匹配", "2402", "定位有效"],
        ["未匹配", "1706", "742重复可匹配 721弱重叠 243无重叠"],
        ["匹配候选纯度中位数", "85.71%", "预测区域中属于参考GT的比例"],
        ["匹配候选完整度中位数", "94.39%", "参考GT被预测覆盖的比例"],
        ["匹配候选IoU中位数", "78.56%", "同时受多余区域和缺失区域影响"],
        ["与其他GT重叠中位数", "1.13%", "P95为30.30% 表明少量候选混入邻近目标"],
    ], widths=[5.0, 3.7, 7.5], font_size=8.4)
    add_para(doc, "400项样本中Qwen接受207项，其中70项在固定一对一匹配下无效；这70项又包括40个重复可匹配、24个弱重叠和6个无重叠。重复可匹配中35项的YOLO类别仍与最佳GT一致，说明一部分端到端惩罚来自检测重复与匹配所有权，而不是VLM语义判断完全错误。尽管如此，部署时没有GT，不能用上述纯度和完整度作为在线门控。")

    add_heading(doc, "11 响应时间与Token成本", 1)
    add_heading(doc, "11.1 独立测试实测", 2)
    add_table(doc, ["指标", "400次试验结果", "4108项中置信总体估算"], [
        ["API请求", "400", "4108"],
        ["成功返回", "399", "按实测均值外推"],
        ["平均响应", "3.951秒", "串行约4.51小时"],
        ["中位响应", "3.930秒", "不直接外推"],
        ["P95响应", "5.090秒", "不直接外推"],
        ["总Token", "691662", "约7121172"],
        ["每个成功请求平均Token", "1733.49", "相同均值假设"],
        ["3 worker理想墙钟", "不适用", "约1.50小时"],
    ], widths=[4.5, 5.0, 6.7], font_size=8.5)
    add_para(doc, "响应时间为客户端完整请求墙钟时间，不是首Token时间。4108项估计假设并发和服务端排队条件与样本一致，只用于规模估算，不能当作真机周期。")
    add_figure(doc, EFFICIENCY_FIGURE, "图2 验证集开发样本上的准确率 覆盖率 VLM延迟 Token构成和选择性路由节省。该图用于解释选择性调用的成本，不替代独立测试结果。", "Validation development efficiency of selective YOLO and Qwen routing")

    add_heading(doc, "12 精简运行版V3提示词", 1)
    add_heading(doc, "12.1 设计原则", 2)
    for item in [
        "VLM不知道YOLO类别和置信度，避免被待验证假设锚定。",
        "整图只用于目标定位，扩边裁剪用于观察局部纹理和形状。",
        "类别描述是可能外观而不是必要条件，避免把文字描述硬编码为规则。",
        "只允许10类或unknown，不允许自由生成新类别。",
        "不要求VLM输出未经校准的0至1置信度。",
        "删除decision字段，因为程序从未使用它；证据字段仍保留用于审计。",
    ]:
        add_bullet(doc, item)

    add_heading(doc, "12.2 System Prompt V3", 2)
    add_code_paragraph(doc, SYSTEM_V3)
    add_heading(doc, "12.3 User Prompt V3", 2)
    add_code_paragraph(doc, "Identify the same marked target in both images. Category reference:\n" + json.dumps(CATEGORY_REFERENCE, ensure_ascii=False, indent=2))
    add_heading(doc, "12.4 V3输出示例", 2)
    add_code_paragraph(doc, json.dumps({
        "top_1_class": "soft_plastic",
        "top_2_class": "paperboard",
        "evidence_for_top_1": ["visible folds and wrinkles", "thin packaging-like sheet"],
        "evidence_against_top_1": ["surface is opaque"],
    }, ensure_ascii=False, indent=2))
    add_para(doc, "若YOLO类别也是soft plastic，则程序接受原YOLO类别；若YOLO类别为paperboard或其他类别，则进入人工复核；若Top 1为unknown、响应失败或JSON字段非法，也进入人工复核。证据文本不参与自动计算。")
    add_para(doc, "V2至V3的关系：V2曾额外输出decision=supported ambiguous或unknown，但当前自动裁决始终只看Top 1是否等于YOLO类别。删除decision使程序接口与真实决策变量一致。不过输出格式改变可能改变模型生成，因此既有400项独立测试仍应标注为V2实验；若正文正式宣称V3性能，应在同一冻结样本上重新调用V3并报告配对结果。", bold_lead="V2至V3的关系：")

    add_heading(doc, "13 可直接用于论文的方法部分", 1)
    add_heading(doc, "13.1 选择性感知路由", 2)
    add_para(doc, "对于第i个实例，YOLO11n seg输出预测掩膜、类别cY,i及置信度Ci。本文采用三个顺序校准的阈值对候选进行路由。置信度低于Tp的候选被丢弃；Tp≤Ci<Tr的候选保留并进入人工复核；Tr≤Ci<Ta的候选调用VLM；Ci≥Ta的候选直接接受。VLM接收带目标标记的整图和30%扩边裁剪，不接收YOLO类别及置信度。VLM在固定10类和unknown中生成独立Top 1。仅当VLM Top 1与YOLO类别一致时，程序确认原YOLO类别；VLM不修改类别、边界框或掩膜。")

    add_heading(doc, "13.2 阈值校准", 2)
    add_para(doc, "Tp由公开验证域和实验室验证域的类别无关一对一Mask IoU50定位召回确定。以置信度0.01为参考，要求每个域的绝对召回损失不超过1个百分点，并选择满足约束的最大阈值。公开域在0.01和0.02时分别匹配19272和19133个GT，对应召回93.517%和92.843%；实验室域在两阈值下均匹配90/92个GT。因此0.02的最大召回损失为0.675个百分点，而0.03在公开域的损失增至1.068个百分点，最终取Tp=0.02。")
    add_para(doc, "Ta和Tr在定位有效的置信分层验证样本上顺序确定。首先，以直接接受分支点估计类别正确率达到95%为开发准则。Ta=0.70时正确率为218/236=92.37%，Ta=0.80时为163/171=95.32%，故取首次达标的Ta=0.80。随后固定Ta，在候选Tr网格上计算VLM与YOLO Top 1一致确认精度。Tr=0.30时确认精度为116/124=93.55%，Tr=0.40时为103/108=95.37%，故取Tr=0.40。该选择不使用准确率、覆盖率和成本的加权总分。")

    add_heading(doc, "14 可直接用于论文的结果部分", 1)
    add_para(doc, "在验证集开发样本上，最终工作点对199个中置信候选调用VLM，其中108个得到Top 1一致确认，103个类别正确，确认精度为95.37%。高置信YOLO分支直接接受171项，其中163项正确，精度为95.32%。两个分支合计自动接受279项，正确266项，总自动接受精度为95.34%，覆盖370个合格候选中的75.41%。在相同279项输出数量下，纯YOLO置信度排序得到253项正确结果，联合方法增加13项正确输出。")
    add_para(doc, "在冻结阈值后的公开测试集上，模型C的mask precision、mask recall、mask mAP50和mask mAP50–95分别为87.67%、83.16%、87.71%和68.52%。0.40≤C<0.80区间包含4108个候选。对四个置信层各抽取100项并执行Qwen复核后，后分层估计的一致确认数为2201.05，其中类别正确1453.77项。包含定位无效候选时，端到端接受精度为66.05%；限定定位有效确认候选时，条件语义精度为94.37%。将该估计与C≥0.80的直接分支组合后，自动输出精度估计为90.50%，而相同输出数量的纯YOLO为89.97%，差异为0.53个百分点。candidate bootstrap得到的正确输出增量95%区间为−64.81至+219.32，表明点估计优势尚未达到稳定证据。")

    add_heading(doc, "15 讨论与结论", 1)
    add_para(doc, "三个阈值的科学性来自职责分离：Tp控制实例保留，Ta控制无需VLM的YOLO可靠区间，Tr控制VLM确认开始发挥作用的位置。该设计避免了把召回、类别精度和云端成本压缩成无法解释的加权分数。验证集结果表明，Top 1一致确认能够筛出高精度自动子集；独立测试进一步表明，其语义确认能力在定位有效候选上保持较高水平，但端到端收益受到重复候选、弱重叠和错误掩膜限制。")
    add_para(doc, "因此，现阶段可以主张选择性VLM复核提高了自动接受子集的语义可信度，并减少了相对于全量VLM的调用需求；不能主张VLM提高了实例分割mAP，也不能把0.53个百分点的测试点估计写成已证实的总体提升。对于后续机械臂实验，YOLO仍负责发现和分割可操作实例，VLM只提供类别确认，KG再保存被确认对象及其任务知识。掩膜几何质量和抓取可行性应由后续几何模块另行验证。")

    add_heading(doc, "附录A 复现实验文件", 1)
    add_table(doc, ["内容", "相对路径"], [
        ["Tp两域完整曲线", "artifacts/waste10_full_C_validation_thresholds_20260923"],
        ["Tr和Ta验证重算", "artifacts/top1_agreement_threshold_reassessment_20260924/result.json"],
        ["验证集效率", "artifacts/top1_agreement_threshold_reassessment_20260924/vlm_efficiency_summary.json"],
        ["独立测试总分析", "artifacts/waste10_full_C_selective_qwen_independent_test_20260924/independent_test_analysis.json"],
        ["掩膜纯度完整度诊断", "artifacts/waste10_full_C_selective_qwen_independent_test_20260924/mask_purity_completeness_diagnostic.json"],
        ["V3提示词源文件", "wastekg/llm/pure_qwen_prompt.py"],
        ["三阈值裁决实现", "wastekg/perception/pure_qwen_verifier.py"],
        ["Qwen运行入口", "scripts/llm/run_pure_qwen_verifier.py"],
    ], widths=[5.0, 11.2], font_size=8.0)

    doc.save(OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    build()
