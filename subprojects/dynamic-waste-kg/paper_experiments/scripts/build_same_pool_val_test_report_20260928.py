"""Build the formal Word report for same-pool YOLO-VLM validation/test analysis."""

from __future__ import annotations

from pathlib import Path
import sys

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "paper_experiments" / "scripts"))

from build_three_threshold_word_revision import (  # noqa: E402
    TEMPLATE,
    add_bullet,
    add_equation,
    add_heading,
    add_para,
    add_table,
    clear_body,
    configure_document,
    configure_header_and_page_number,
)


OUT = ROOT / "paper_experiments" / "docs" / "YOLO_VLM同候选复核实验方案与结果_20260928.docx"


def page(doc: Document, title: str) -> None:
    # Keep the cover separate. Later sections flow naturally so a table or its
    # final explanatory paragraph cannot be stranded on an almost-empty page.
    if title.startswith("1 "):
        doc.add_page_break()
    add_heading(doc, title, level=1)


def note(doc: Document, lead: str, body: str) -> None:
    p = add_para(doc, f"{lead}{body}", bold_lead=lead)
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(7)


def main() -> None:
    doc = Document(TEMPLATE)
    clear_body(doc)
    configure_document(doc)
    configure_header_and_page_number(doc.sections[0])
    doc.sections[0].header.paragraphs[0].text = "YOLO–VLM同候选复核实验方案与结果  |  2026-09-28"
    doc.core_properties.title = "YOLO–VLM同候选复核实验方案与结果"
    doc.core_properties.subject = "validation阈值选择、test冻结评价与同候选比较"
    doc.core_properties.author = "dynamic-waste-kg project"

    title = doc.add_paragraph(style="Title")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.add_run("YOLO–VLM同候选复核\n实验方案与结果")
    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.add_run("定位适用性、语义确认和三阈值选择的统一口径\n2026年9月28日")
    add_para(doc, "本报告统一validation与test的候选定义、抽样方法和评价公式。它固定一个关键边界：VLM只对已经送入的候选做类别确认，不能判断掩膜是否达到GT定位标准，也不能修复错误或缺失掩膜。", keep=True)
    add_para(doc, "当前冻结比较工作点为Tp=0.02、Tr=0.40、Ta=0.80。Tp已有两域候选预算依据，运行时适用性E v1已在validation冻结为类别无关mask NMS 0.50；Tr和Ta仍是连接历史实验的开发工作点，必须在固定V3提示词下仅使用validation重新标定。", keep=True)
    add_table(doc, ["结论层级", "当前能支持的表述", "当前不能支持的表述"], [
        ["定位有效条件", "VLM能从同一批已定位候选中筛出更可靠的类别结果。", "VLM能够检查或修复掩膜。"],
        ["完整候选流程", "错误、重复和低IoU候选会显著削弱语义复核收益。", "只凭95%左右的确认精度即可证明完整pipeline提升。"],
        ["三阈值", "Tp=0.02可复现；Tr=0.40、Ta=0.80可作为冻结比较点。", "0.40和0.80已经是V3与最终前端下的唯一最优值。"],
    ], widths=[3.0, 6.8, 6.8], font_size=9)

    page(doc, "1 研究问题与固定职责")
    add_para(doc, "研究问题不是让VLM重新检测整幅图像，而是：在YOLO已生成候选位置和初始类别之后，能否用较少的VLM调用筛出更值得自动采用的类别结果。")
    add_table(doc, ["模块", "固定职责", "明确不承担的职责"], [
        ["YOLO11-seg模型C", "候选发现、实例掩膜、初始类别和置信度。", "不利用VLM或GT决定是否正确。"],
        ["前端适用性规则E", "依据运行时可见的框、掩膜、尺度、边界与候选关系判断是否适合语义复核。", "不读取GT、人工类别或VLM答案。"],
        ["VLM", "读取带标记原图与扩展裁剪图，输出预定义10类中的Top-1。", "不判断GT IoU，不生成掩膜，不自动改类。"],
        ["离线评价L", "用GT执行类别无关的一对一掩膜IoU50配对。", "不进入真实运行时路由。"],
        ["KG", "保存候选、来源、确认状态和后续场景状态。", "不替代视觉模型做分类或掩膜修复。"],
    ], widths=[3.0, 7.1, 6.5], font_size=8.8)
    note(doc, "固定原则：", "纯YOLO与YOLO+VLM必须在相同图像、相同候选实例、相同前端筛选和相同GT配对口径上比较。")

    add_heading(doc, "1.1 候选表示", level=2)
    add_equation(doc, "D_i = {B_i, M_i, c_i^Y, C_i}", number="1")
    add_para(doc, "i表示第i个YOLO候选；B_i为边界框，M_i为预测掩膜，c_i^Y为YOLO Top-1类别，C_i为YOLO置信度。C_i用于路由，但不能直接解释成已经校准的正确概率。")
    add_heading(doc, "1.2 三阈值路由", level=2)
    add_table(doc, ["置信度条件", "处理", "VLM调用"], [
        ["C_i < Tp", "丢弃极弱候选", "否"],
        ["Tp ≤ C_i < Tr", "保留为review_required", "否"],
        ["Tr ≤ C_i < Ta", "VLM语义确认；Top-1与YOLO同类才自动确认", "是"],
        ["C_i ≥ Ta", "直接接受YOLO类别", "否"],
    ], widths=[4.0, 9.2, 3.4], font_size=9.2)
    add_equation(doc, "Z_i = 1(C_i ≥ T_a) + 1(T_r ≤ C_i < T_a) A_i", number="2")
    add_para(doc, "A_i=1表示VLM响应合法且VLM Top-1与YOLO类别相同，否则为0。Z_i=1表示系统自动接受该候选类别。VLM类别不一致只会进入review_required，不会把VLM类别自动写成最终类别。")

    page(doc, "2 运行时适用性E与离线定位L")
    add_heading(doc, "2.1 为什么必须分开", level=2)
    add_para(doc, "一张裁剪图可能足够大，却仍然包含重复候选、边界截断、错误掩膜或多个物体。VLM可以看见裁剪中的材料，却不知道预测掩膜是否与数据集GT正确对应。因此，不能用VLM输出反推定位成功。")
    add_table(doc, ["标记", "定义", "可用信息", "用途"], [
        ["E_i", "运行时输入适用性", "预测框、预测掩膜、图像边界、候选关系与双图裁剪", "决定是否适合送入VLM"],
        ["L_i", "离线GT定位有效性", "预测掩膜与GT的一对一类别无关匹配", "评价和误差分解"],
    ], widths=[2.0, 4.0, 6.4, 4.2], font_size=9)
    add_equation(doc, "L_i = 1, if IoU(M_i, M_g(i)) ≥ 0.50; otherwise 0", number="3")
    add_para(doc, "每个预测和每个GT最多匹配一次。L_i=1只表示达到本研究的IoU50评价标准，不表示掩膜完美、裁剪绝对只有一个物体或具备真实抓取条件。")

    add_heading(doc, "2.2 历史尺寸规则为何不能直接作为最终E", level=2)
    add_para(doc, "历史规则在640输入尺度下要求短边至少64像素；细长目标例外要求长宽比至少3、长边至少128像素且预测掩膜面积至少1024像素。该规则保留金属杆、管材等细长目标，但只回答“是否具有一定可见尺度”。")
    add_table(doc, ["样本", "尺寸规则保留", "其中L=1", "定位有效比例"], [
        ["validation历史700项中的0.40–0.80", "94", "45", "45/94 = 47.87%"],
        ["test历史400项", "58", "32", "32/58 = 55.17%"],
    ], widths=[6.5, 3.2, 3.2, 3.7], font_size=9.2)
    note(doc, "结论：", "尺寸规则不能单独声称定位成功，且validation诊断显示它会删除大量L=1候选，所以没有并入E v1。E v1采用类别无关mask NMS 0.50；尺寸与边界只保留为后续可操作性和敏感性分层。")

    page(doc, "3 同候选四格评价与数学指标")
    add_para(doc, "候选池、E、L和置信区间必须在查看VLM答案之前固定。对同一批候选构造下列四格表，API失败、非法JSON和unknown都计入VLM不确认，不能从分母删除。")
    add_table(doc, ["GT确认的YOLO类别状态", "VLM确认", "VLM不确认"], [
        ["YOLO类别正确", "a", "c"],
        ["YOLO类别错误", "b", "d"],
    ], widths=[8.0, 4.3, 4.3], font_size=10)
    add_table(doc, ["指标", "公式", "分子与分母含义"], [
        ["纯YOLO类别精度", "P_Y=(a+c)/N", "分子为YOLO正确数；分母N=a+b+c+d"],
        ["VLM确认精度", "P_V=a/(a+b)", "分子为确认且正确；分母为全部被确认"],
        ["自动确认覆盖率", "Coverage=(a+b)/N", "被VLM确认数/同一候选池总数"],
        ["正确保留率", "Retention=a/(a+c)", "确认的正确项/YOLO原本正确项"],
        ["错类拦截率", "Rejection=d/(b+d)", "未确认的错类/YOLO原本错类"],
    ], widths=[3.8, 4.1, 8.7], font_size=9)
    add_heading(doc, "3.1 为什么需要同输出量对照", level=2)
    add_para(doc, "确认模式可以通过大量拒绝提高确认精度。因此，不能只比较95%左右的确认精度。令K=a+b为VLM自动确认数量，再从同一候选池按YOLO置信度降序取K项，记其中正确数为T_Y(K)。")
    add_equation(doc, "DeltaT@K = a - T_Y(K)", number="4")
    add_para(doc, "DeltaT@K>0表示：在自动输出数量相同的前提下，VLM选择比单纯按YOLO置信度选择保留了更多正确项。该指标不意味着VLM创造了新候选；确认模式的理论上限仍受YOLO候选召回、掩膜质量和原类别假设限制。")

    page(doc, "4 validation：抽样设计、结果与阈值用途")
    add_heading(doc, "4.1 已有历史抽样是怎样取得的", level=2)
    add_para(doc, "公开validation历史概率样本以YOLO候选为抽样单位。先划分七个置信层，再在每层按固定SHA256排序抽100项，共700项。抽样不读取GT定位、类别正误、尺寸、数据来源或VLM结果。")
    add_table(doc, ["置信层", "每层样本数"], [
        ["0.30–0.40", "100"], ["0.40–0.50", "100"], ["0.50–0.60", "100"],
        ["0.60–0.70", "100"], ["0.70–0.80", "100"], ["0.80–0.85", "100"],
        ["0.85–0.90", "100"],
    ], widths=[8.3, 8.3], font_size=9.2)
    add_para(doc, "700项来自327张不同图像，同一图像可贡献多个候选，因此700项不是700个独立场景。各层总体数不同；估计自然候选总体时应使用层内纳入概率或扩展权重，不能把七层百分比直接平均。该样本使用历史V1提示词，当前V3只完成了部分版本桥接。")

    add_heading(doc, "4.2 0.40≤C<0.80且L=1的同候选结果", level=2)
    add_para(doc, "203项不是从700项中任意挑出，也不是人工根据图像观感筛出的数量。它由下列固定计算链得到：700项validation历史概率样本包含七个置信层，每层100项；本节只研究历史VLM复核区间0.40≤C<0.80，因此保留其中四层，共400项。随后，对每张validation图像先汇总模型C中全部C≥Tp=0.02的候选，再计算预测掩膜与GT掩膜的IoU，并执行类别无关的最大基数一对一匹配。每个预测和每个GT最多使用一次，IoU≥0.50才记为L=1。该配对在读取VLM结果之前固定。")
    add_table(doc, ["validation置信层", "分层抽样候选", "L=1", "L=0"], [
        ["0.40–0.50", "100", "45", "55"],
        ["0.50–0.60", "100", "40", "60"],
        ["0.60–0.70", "100", "51", "49"],
        ["0.70–0.80", "100", "67", "33"],
        ["合计", "400", "203", "197"],
    ], widths=[4.7, 4.3, 3.7, 3.7], font_size=9.2)
    add_para(doc, "因此，203=45+40+51+67，是400项冻结分层样本中的离线定位有效子集。旧validation manifest曾记录199项，因为旧过程让低于Tp=0.02的预测也参与GT竞争；这些低分预测会占用一对一GT配对。统一到C≥0.02的正式候选总体后，有4个样本由未匹配改为匹配，所以本文统一采用203，旧199仅保留为历史审计记录。")
    doc.add_page_break()
    add_table(doc, ["YOLO类别状态", "VLM确认", "VLM不确认", "合计"], [
        ["正确", "105", "61", "166"],
        ["错误", "5", "32", "37"],
        ["合计", "110", "93", "203"],
    ], widths=[5.2, 3.8, 3.8, 3.8], font_size=9.5)
    add_table(doc, ["指标", "计算", "结果"], [
        ["纯YOLO类别精度", "166/203", "81.77%"],
        ["VLM确认精度", "105/110", "95.45%"],
        ["自动确认覆盖率", "110/203", "54.19%"],
        ["正确保留率", "105/166", "63.25%"],
        ["错类拦截率", "32/37", "86.49%"],
        ["同输出量增量", "105−92", "DeltaT@K=+13"],
    ], widths=[5.0, 5.4, 6.2], font_size=9.2)
    add_para(doc, "解释：同一203项中，VLM确认110项并保留105个正确项；如果不用VLM，只按YOLO置信度选110项，则92项正确。VLM在同输出量下多保留13项正确结果，但同时拒绝了61个原本正确的候选。因此必须同时报告确认精度和正确保留率。")

    page(doc, "5 test：冻结抽样与两层结果")
    add_heading(doc, "5.1 test抽样过程", level=2)
    add_para(doc, "历史test在Tp=0.02、Tr=0.40、Ta=0.80冻结后建立。候选总体来自838张公开test图像；0.40–0.80内有4108个候选，分四个0.10宽置信层，每层按固定SHA256排序抽100项，共400项。")
    add_table(doc, ["置信层", "总体候选", "抽样", "纳入概率"], [
        ["0.40–0.50", "845", "100", "100/845"],
        ["0.50–0.60", "860", "100", "100/860"],
        ["0.60–0.70", "971", "100", "100/971"],
        ["0.70–0.80", "1432", "100", "100/1432"],
    ], widths=[4.0, 4.2, 3.3, 5.1], font_size=9.3)
    add_para(doc, "400项来自247张不同图像。抽样时没有用GT、定位质量、类别正误、目标尺寸或来源筛选，并保留定位失败候选。由于同图候选相关，置信区间应以图像或连续序列簇为重采样单位。")

    add_heading(doc, "5.2 定位有效条件结果：L=1", level=2)
    add_para(doc, "237项同样由预先固定的样本与GT配对产生。公开test共有838张图像，在0.40≤C<0.80内有4108个候选；四个0.10宽置信层分别按固定SHA256顺序抽100项，得到400项。抽样不读取GT。然后对每张test图像的全部C≥Tp=0.02候选执行类别无关、最大基数、一对一的预测掩膜—GT掩膜匹配，只有mask IoU≥0.50的抽样候选记为L=1。")
    add_table(doc, ["test置信层", "分层抽样候选", "L=1", "L=0"], [
        ["0.40–0.50", "100", "35", "65"],
        ["0.50–0.60", "100", "55", "45"],
        ["0.60–0.70", "100", "66", "34"],
        ["0.70–0.80", "100", "81", "19"],
        ["合计", "400", "237", "163"],
    ], widths=[4.7, 4.3, 3.7, 3.7], font_size=9.2)
    add_para(doc, "因此，237=35+55+66+81，是400项冻结概率样本中的离线定位有效子集。它不是完整test中全部定位有效目标的总数，也不是实际运行时在调用VLM之前能够知道的数量；L只能在有GT的离线评价阶段计算。")
    add_table(doc, ["YOLO类别状态", "VLM确认", "VLM不确认", "合计"], [
        ["正确", "129", "59", "188"],
        ["错误", "8", "41", "49"],
        ["合计", "137", "100", "237"],
    ], widths=[5.2, 3.8, 3.8, 3.8], font_size=9.5)
    add_table(doc, ["指标", "计算", "结果"], [
        ["纯YOLO类别精度", "188/237", "79.32%"],
        ["VLM确认精度", "129/137", "94.16%"],
        ["自动确认覆盖率", "137/237", "57.81%"],
        ["正确保留率", "129/188", "68.62%"],
        ["错类拦截率", "41/49", "83.67%"],
        ["同输出量增量", "129−119", "DeltaT@K=+10"],
    ], widths=[5.0, 5.4, 6.2], font_size=9.2)
    note(doc, "条件机制结论：", "在同一批定位有效候选、同一输出数量下，VLM筛选比按YOLO置信度排序多保留10个正确候选。该结果最直接支持VLM的语义确认价值。")

    add_heading(doc, "5.3 完整400项结果：不按GT预筛", level=2)
    add_table(doc, ["候选状态", "VLM确认", "VLM不确认", "合计"], [
        ["定位且类别正确", "129", "59", "188"],
        ["错类或未匹配", "78", "134", "212"],
        ["合计", "207", "193", "400"],
    ], widths=[5.2, 3.8, 3.8, 3.8], font_size=9.5)
    add_para(doc, "VLM确认207项，其中129项同时定位和分类正确，完整自动输出正确比例为129/207=62.32%。同一400项按YOLO置信度取207项有131项正确，因此DeltaT@K=129−131=−2。")
    note(doc, "为什么与上一节不同：", "VLM擅长语义判断，但不能识别候选是否重复、是否低IoU或掩膜是否错误。完整候选把这些前端失败一起计入后，语义筛选收益被抵消。")

    page(doc, "6 三阈值的当前证据边界")
    add_heading(doc, "6.1 Tp=0.02：可复现的候选预算", level=2)
    add_para(doc, "公开validation从0.01提高到0.02时，候选由40245降至35424，一对一匹配GT由19272降至19133，少匹配139个。预设预算为公开域全部20608个GT的1个百分点，即最多206个；0.03少匹配220个，超过预算。实验室validation在0.01至0.05均保持90/92个GT匹配。")
    add_table(doc, ["候选下限", "公开候选", "公开匹配GT", "比0.01少匹配"], [
        ["0.01", "40245", "19272", "0"],
        ["0.02", "35424", "19133", "139"],
        ["0.03", "—", "19052", "220"],
    ], widths=[3.5, 4.3, 4.3, 4.5], font_size=9.3)
    note(doc, "结论：", "在已测试网格和预设1个百分点预算下，Tp=0.02是可解释选择。该预算是研究设计约束，不是自然常数。")

    add_heading(doc, "6.2 Tr=0.40与Ta=0.80：冻结比较点，而非最终最优", level=2)
    add_para(doc, "现有历史结果能说明0.40–0.80是可运行、可比较的区间，但使用的是旧提示词。运行时输入适用性E的第一版现已在validation冻结为类别无关的预测掩膜NMS；Tr和Ta仍需在该E规则与当前V3提示词下重新标定。因此，不能把0.40和0.80写成V3与完整pipeline的唯一最优值。")
    add_para(doc, "最终Tr和Ta只在validation上选择，顺序如下：")
    add_bullet(doc, "第一，要求同候选、同输出量的DeltaT@K>0，避免靠少输出制造高精度。")
    add_bullet(doc, "第二，在满足第一条的区间中，优先保留更多正确自动输出，即提高对GT正确实例的覆盖。")
    add_bullet(doc, "第三，若覆盖接近，再选择VLM调用更少的区间，并同时报告确认精度、正确保留率、错类拦截率、失败率、延迟和token。")
    add_para(doc, "这是一组有顺序的可解释约束，不把互相冲突的指标人为加权成一个综合分数。test只做一次冻结评价，不参与重新调阈值。")

    page(doc, "7 validation前端冻结与V3正式样本")
    add_heading(doc, "7.1 E的标定与V3 validation样本", level=2)
    add_para(doc, "E用于回答候选是否适合送入语义复核，但不能声称候选已经与GT正确定位。第一版E只使用运行时可观察的预测信息：在同一图像的C≥Tp=0.02候选中，按置信度从高到低执行类别无关的预测掩膜NMS；候选未被mask IoU≥0.50的更高置信候选抑制时，记E=1。该规则不读取GT、类别正误、人工判断或VLM答案。")
    add_table(doc, ["validation诊断策略", "保留候选", "L=1", "L=1比例", "L=1保留率"], [
        ["不筛选，0.30≤C<0.90", "12892", "8345", "64.73%", "100.00%"],
        ["仅mask NMS 0.50", "11376", "7859", "69.08%", "94.18%"],
        ["仅历史尺寸规则", "3281", "1930", "58.82%", "23.13%"],
        ["尺寸+mask NMS 0.50", "2720", "1733", "63.71%", "20.77%"],
        ["尺寸+NMS+边界2 px", "1856", "1212", "65.30%", "14.52%"],
    ], widths=[5.0, 2.9, 2.5, 3.1, 3.1], font_size=8.6)
    add_para(doc, "选择mask NMS 0.50的依据不是它能验证定位，而是它在运行时可计算，并在validation中明显删除重复候选而较少损失真实匹配。对全部C≥0.02候选，它把一对一匹配比例由19133/35424=54.01%提高到18986/26917=70.54%；匹配GT召回仅由92.84%降至92.13%，损失0.71个百分点，低于预设1个百分点预算。尺寸与边界规则删除了约四分之三以上的L=1候选，而且没有比单独NMS得到更高的定位有效比例，因此不并入E，只保留为后续可操作性或敏感性分层。")
    add_para(doc, "E冻结后，已从公开validation的0.30≤C<0.90、E=1候选中建立当前V3正式样本。七个置信层各按固定SHA256顺序抽100项，共700项；抽样不使用GT、类别正误、尺寸诊断或VLM结果。各层可选候选数依次为922、920、1075、1419、2069、1896和3075，均足以取得100项。")
    add_para(doc, "为降低InstSeg连续帧中同一物体反复出现造成的伪样本量，先按同一mix序列、帧差≤12且归一化框IoU≥0.60建立重复代理簇，并禁止同一代理簇重复入样。最终700项对应700个不同代理簇和597张不同图像。为保持每层100项，有103项是在图像唯一候选不足时从已出现图像中的另一个目标代理簇补入；它们不是同一目标的连续帧重复。后续区间估计仍应按图像或序列簇重采样。")
    add_para(doc, "双图输入已经生成并固定：图1为带洋红色目标轮廓的完整场景，图2为向外扩展30%的未标记目标裁剪。提供给VLM的manifest不含GT、L或YOLO正误；离线evaluation_key单独保存这些标签。样本生成后核对得到427项L=1、373项同时定位且YOLO分类正确，这两个数字只用于后续评价，未参与E或抽样。")
    note(doc, "7.1完成状态：", "E v1、700项V3 validation清单、1400张双图输入及独立evaluation key已经生成。尚未执行的工作是对700项调用固定V3提示词，并仅用validation结果选择Tr与Ta。")

    add_heading(doc, "7.2 test只做冻结验证", level=2)
    add_para(doc, "模型C、E、Tp、Tr、Ta、V3提示词、30%裁剪扩展、响应校验和Top-1同类确认规则全部冻结后，才进入test。若API成本允许，对复核区间内全部E=1候选调用VLM；若成本受限，每个0.10置信层抽100项，并沿用validation的图像/序列簇规则。")
    add_table(doc, ["test必报内容", "目的"], [
        ["E=1全部候选四格表", "回答完整可运行流程是否受益"],
        ["E=1且L=1四格表", "隔离VLM的条件语义价值"],
        ["DeltaT@K", "控制自动输出数量后与YOLO比较"],
        ["正确GT覆盖与VLM调用率", "衡量收益与成本"],
        ["API失败率、平均/P95延迟、输入/输出token", "说明效率和部署负担"],
        ["按来源、类别、尺寸和边界状态分层", "发现数据源与长尾风险"],
    ], widths=[7.1, 9.5], font_size=9)

    page(doc, "8 还需要补充什么实验")
    add_heading(doc, "8.1 最低限度需要完成的实验", level=2)
    add_table(doc, ["顺序", "实验", "完成标准"], [
        ["已完成", "在validation冻结E并建立V3样本", "mask NMS 0.50；700项、700个重复代理簇、597张图像；GT键与VLM输入分离"],
        ["下一步", "对E=1 validation概率样本运行V3", "按同候选四格表与DeltaT@K选择Tr、Ta，并报告调用成本"],
        ["最后", "冻结后在test运行一次V3", "完整流程与定位有效条件结果并列；不得用test返调阈值"],
    ], widths=[1.8, 6.3, 8.5], font_size=9)
    add_para(doc, "上述剩余工作不需要重新训练YOLO，也不需要立即重新拍摄实验室图像。当前主要缺口是完成V3调用、在validation标定Tr与Ta，以及冻结后进行一次test评价。")

    add_heading(doc, "8.2 是否必须扩大样本", level=2)
    add_para(doc, "现有test有400个分层候选和237个L=1候选，足以描述历史V1的机制现象；但当前test已被多次查看，且不是V3结果。若论文要把V3作为最终方法，仍应增加一次冻结验证。优先从未用于prompt和阈值开发的现有图片或序列中建立gold subset，不必重拍。")
    add_para(doc, "若找不到真正未使用的数据，可以把现有test明确写为“回顾性冻结评价”，不把它称为全新的独立确认。新增样本的价值主要在独立性、来源覆盖和图像簇独立性，而不只是把候选数做大。")

    add_heading(doc, "8.3 论文中可采用的严谨结论", level=2)
    add_para(doc, "在公开test的237个IoU50定位有效候选上，VLM确认子集精度为94.16%，在相同137个输出数量下比按YOLO置信度排序多保留10个正确结果，说明VLM对已定位实例具有条件语义筛选价值。完整400项候选上的DeltaT@K为−2，表明该收益依赖前端候选质量，不能由VLM弥补定位失败。由此，本研究的核心不是把VLM当作第二个检测器，而是构建可审计的“候选适用性—选择性语义确认—知识状态写入”流程。验证范围仍限于受控二维实例分割与语义确认，未证明真实机械臂抓取或完整ROS2闭环。")

    page(doc, "附录A 符号、口径和复现文件")
    add_table(doc, ["符号", "含义"], [
        ["Tp", "候选下限；低于它的极弱候选不进入后续流程"],
        ["Tr", "VLM复核下界；Tp至Tr为低置信review_required"],
        ["Ta", "自动接受阈值；达到它时直接采用YOLO类别"],
        ["E_i", "运行时输入适用性；不得读取GT或VLM结果"],
        ["L_i", "离线GT定位有效性；一对一mask IoU≥0.50"],
        ["A_i", "VLM合法Top-1与YOLO类别一致"],
        ["Z_i", "最终是否自动接受候选类别"],
        ["K", "VLM自动输出数量，用于建立同输出量YOLO对照"],
        ["DeltaT@K", "同输出量下VLM选择与YOLO置信度选择的正确数差"],
    ], widths=[4.0, 12.6], font_size=9.2)
    add_heading(doc, "复现文件", level=2)
    for item in [
        "artifacts/same_pool_val_test_20260928/result.json",
        "artifacts/same_pool_confirmation_20260928/result.json",
        "artifacts/count_derivation_203_237_20260928/result.json",
        "artifacts/vlm_input_eligibility_calibration_20260928/result.json",
        "artifacts/v3_eligibility_validation_sample_20260928/manifest.json",
        "artifacts/v3_eligibility_validation_sample_20260928/evaluation_key.json",
        "artifacts/waste10_full_C_vlm_probability_recalibration_20260923/manifest.json",
        "artifacts/waste10_full_C_selective_qwen_independent_test_20260924/frozen_qwen_sample/manifest.json",
        "paper_experiments/scripts/audit_same_pool_val_test_20260928.py",
        "paper_experiments/scripts/derive_203_237_counts_20260928.py",
        "paper_experiments/scripts/calibrate_vlm_input_eligibility_20260928.py",
        "paper_experiments/scripts/prepare_v3_eligibility_validation_sample_20260928.py",
    ]:
        add_bullet(doc, item)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT)
    print(OUT)


if __name__ == "__main__":
    main()
