"""Evidence-grounded revision of threshold logic, counts and uncertainty."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import sys

from docx import Document
from docx.oxml import OxmlElement
from docx.shared import Cm, Pt

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.llm.pure_qwen_prompt import SYSTEM_PROMPT_V3, USER_PROMPT_V3
from build_three_threshold_word_revision import (
    TEMPLATE, clear_body, configure_document, configure_header_and_page_number,
    add_para, add_heading, add_table, add_caption, add_code_paragraph,
)

OUT = ROOT / 'paper_experiments/docs/YOLO_VLM三阈值确定过程校核版_20260927.docx'
MD = OUT.with_suffix('.md')
AUDIT = ROOT / 'artifacts/threshold_logic_audit_20260927'
VAL = ROOT / 'artifacts/waste10_full_C_validation_thresholds_20260923'
TEST = ROOT / 'artifacts/waste10_full_C_selective_qwen_independent_test_20260924'
TRACE = []


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def pct(x, n):
    return f'{100*x/n:.2f}%' if n else '未定义'


def text(doc, value):
    TRACE.append(value + '\n')
    return add_para(doc, value)


def heading(doc, value, level=1):
    TRACE.append('#' * level + ' ' + value + '\n')
    return add_heading(doc, value, level)


def table(doc, headers, rows, widths=None):
    TRACE.append('| ' + ' | '.join(headers) + ' |')
    TRACE.append('|' + '|'.join('---' for _ in headers) + '|')
    TRACE.extend('| ' + ' | '.join(map(str, row)) + ' |' for row in rows)
    TRACE.append('')
    return add_table(doc, headers, rows, widths=widths, font_size=9.5)


def equation(doc, left, numerator, denominator=None, tail=''):
    """Native Word fraction with an adjacent plain-language derivation."""
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(7)
    mp = OxmlElement('m:oMathPara')
    math = OxmlElement('m:oMath')
    def run(parent, value):
        r = OxmlElement('m:r'); t = OxmlElement('m:t'); t.text = value
        r.append(t); parent.append(r)
    run(math, left + ' = ')
    if denominator is None:
        run(math, numerator)
    else:
        frac = OxmlElement('m:f')
        for tag, value in [('m:num', numerator), ('m:den', denominator)]:
            node = OxmlElement(tag); run(node, value); frac.append(node)
        math.append(frac)
    if tail:
        run(math, ' = ' + tail)
    mp.append(math); p._p.append(mp)
    TRACE.append(f'{left} = {numerator}' + (f' / ({denominator})' if denominator else '') + (f' = {tail}' if tail else '') + '\n')


def page(doc, title):
    if len(doc.paragraphs) > 1:
        doc.add_page_break()
    heading(doc, title)


def main():
    AUDIT.mkdir(exist_ok=True, parents=True)
    pub = load(VAL/'public_summary.json')
    lab = load(VAL/'lab_summary.json')
    old = load(ROOT/'artifacts/top1_agreement_threshold_reassessment_20260924/result.json')
    test = load(TEST/'independent_test_analysis.json')
    s = test['level_2_conditional_semantic_verification']['raw_400_candidate_sample']
    end = test['level_3_end_to_end_candidate_selection']
    spec = importlib.util.spec_from_file_location('audit_inventory',ROOT/'paper_experiments/scripts/prepare_frozen_public_test_qwen_sample.py')
    helper = importlib.util.module_from_spec(spec); spec.loader.exec_module(helper)
    val_inventory = helper.inventory(load(VAL/'public_cache.json'))
    fixed_high = []
    for t in [.7,.8,.85,.9,.95]:
        rows = [x for x in val_inventory if x['confidence'] >= t]
        fixed_high.append({'threshold':t,'outputs':len(rows),'matched':sum(x['localization_valid'] for x in rows),'correct':sum(x['yolo_correct'] for x in rows)})
    assert (s['qwen_accepted_correct'],s['qwen_accepted_localization_valid'],s['qwen_accepted']) == (129,137,207)
    assert old['selected_workpoint']['accepted_correct'] == 266
    assert fixed_high[1]['correct'] == 12836
    files = [VAL/'public_summary.json',VAL/'lab_summary.json',TEST/'independent_test_analysis.json',ROOT/'artifacts/top1_agreement_threshold_reassessment_20260924/result.json']
    audit={'fixed_tp_validation_high_branches':fixed_high,'source_sha256':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}}
    (AUDIT/'verified_counts.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
    d=Document(TEMPLATE); clear_body(d); configure_document(d); configure_header_and_page_number(d.sections[0])
    d.styles['Normal'].font.size=Pt(11)
    d.styles['Normal'].paragraph_format.line_spacing=1.2
    d.sections[0].header.paragraphs[0].text='YOLO VLM 三阈值确定过程校核版  2026年9月27日'
    d.core_properties.title='YOLO VLM三阈值确定过程校核版'
    d.add_paragraph('YOLO VLM三阈值确定过程校核版',style='Title')
    text(d,'本版重新核对原始候选缓存、历史Qwen响应、阈值分析代码和独立测试结果，重点解释阈值为什么这样取、每一个高精度比例如何计算，以及哪些结论只能用于离线诊断。保留历史Word文件，新版用于替代其中不严谨的解释。当前执行工作点仍为Tp=0.02、Tr=0.40、Ta=0.80。它是可复现的开发工作点，尚不能称为唯一最优或总体精度保证。')
    text(d,'本次在项目内找到的对应主稿为2026年9月25日V3论文版，同时参照9月24日修订版；未找到名称完全相同的旧“校核版”。本文件按照用户提出的五项问题重排说明，所有历史数据均保留版本和分母。')
    table(d,['需要纠正的表述','本版明确的含义'],[
        ['Tp只用百分比说明','先列候选数、匹配GT数与少匹配个数，再解释容忍预算。'],
        ['Ta=0.80保证95%精度','95.32%来自截断的定位有效开发样本；完整候选的端到端精度并非该值。'],
        ['先判断定位有效再调用VLM','GT匹配用于离线评价。当前运行程序不读取GT，不增加掩膜质量阈值。'],
        ['尺寸筛选属于当前系统','当前完整模型和正式test不筛尺寸。短边64像素与细长例外只属于早期实验。'],
        ['V3只是删一个字段','V3同时精简了提示词和类别描述，必须真实复测。V1缓存不能改名为V3。'],
        ['95%增量区间代表提升95%','它是抽样不确定性区间，单位是正确输出个数；跨0表示当前抽样不能明确增益方向。'],
    ],[5,11.5])
    text(d,'阅读顺序：先理解第1节运行流程和第2节符号；第3至5节说明阈值来源；第6至8节给出可逐项核算的实验结果；第9节解释抽样区间；第10节区分历史尺寸规则与当前流程；第11节报告V3实测，第12节规定后续全量测试。')

    page(d,'1 运行流程与评价流程分开')
    text(d,'研究目标是利用YOLO提供实例位置和类别假设，选择性调用VLM确认不够确定的类别，并将可自动采用的结果写入知识图谱。VLM只确认原类别，不替换类别、不增添物体，也不改变边界框或掩膜。未被确认不等于该物体不存在，而是系统暂不自动使用其类别。')
    table(d,['YOLO置信度','在线处理','是否调用VLM'],[
        ['小于0.02','丢弃弱候选','否'],
        ['0.02至小于0.40','记录候选，标记review_required','否'],
        ['0.40至小于0.80','双图输入VLM；合法Top-1同类才确认','是'],
        ['大于或等于0.80','直接接受YOLO类别','否'],
    ],[4,9.5,3])
    text(d,'review_required表示待人工复核或后续感知。它不是已执行了人工校核，不能把这些项算成系统已经正确识别。对于中置信分支，非法JSON、服务失败、Top-1为unknown或类别不一致均进入review_required。')
    text(d,'在线流程只有图像、YOLO预测及VLM输出。GT是数据集参考标注，真实运行时并不存在，所以不能将“先用GT确认掩膜有效”画在VLM调用之前。本次400项历史test样本确实包括定位无效的候选，VLM仍然接收并判断了它们。')
    text(d,'离线评价另做两件事：一是用完整GT核对全部自动输出是否同时定位与分类正确；二是取定位有效子集，单独诊断类别确认能力。第二项能解释VLM擅长什么，但它不能替代第一项。两者必须同时报告。')
    text(d,'IoU大于或等于0.50只表示与一个GT有足够重叠，不证明裁剪内绝对只有一个物体，也不证明完整、纯净或适合抓取。IoU匹配的语义必须收窄为“达到本研究离线定位评价标准”。')
    text(d,'阈值只决定是否调用和自动采用；KG保存原YOLO类别、置信度、VLM Top-1、确认状态、提示词版本和事件来源。KG不会把未确认候选变成已确认物体。')

    page(d,'2 统一符号和三个不同的正确性概念')
    table(d,['符号','逐字解释','运行时是否可得'],[
        ['i','第i个YOLO候选实例，一张图可有多个i','是'],
        ['Cᵢ','该候选的YOLO置信度，取值0至1；不是已校准正确概率','是'],
        ['cᵢY 和 cᵢV','YOLO类别与VLM返回的Top-1类别','是'],
        ['Lᵢ','定位评价标记：有一对一GT掩膜匹配为1，否则为0','否，需要GT'],
        ['Yᵢ','定位有效且YOLO类别与所匹配GT相同为1，否则为0','否，需要GT'],
        ['Aᵢ','中置信候选有合法VLM响应且Top-1与YOLO同类为1，否则为0','是'],
        ['Zᵢ','最终自动接受标记：高置信直通或中置信Aᵢ=1时为1','是'],
        ['N 和 K','N是明确指定集合的候选数；K是最终自动输出数','是'],
        ['G 和 M','G是GT总数；M是满足一对一掩膜IoU标准的匹配数','否，需要GT'],
    ],[3,10.5,3])
    text(d,'本版不再让同一个z同时表示定位和接受。所有“正确输出”均指Yᵢ=1，包含定位要求。只有明确写出“定位有效条件下的类别精度”时，才以Lᵢ=1限定分母。')
    equation(d,'IoU','预测掩膜与GT交集面积','预测掩膜与GT并集面积')
    text(d,'例如预测掩膜100像素、GT为120像素、重叠80像素：IoU=80÷(100+120−80)=0.571，达到0.50。面积均在同一评价栅格中计算。每个预测和每个GT最多配对一次，以避免重复候选全部算对。')
    equation(d,'Aᵢ','1，当响应合法且 cᵢV = cᵢY；否则为0')
    equation(d,'Zᵢ','1，当 Cᵢ ≥ Ta；或 Tr ≤ Cᵢ < Ta 且 Aᵢ = 1')
    text(d,'“VLM同意”与“GT判断正确”是两个含义不同的标记，并不假定统计独立。例如YOLO与VLM都把木板说成纸板，Aᵢ=1但Yᵢ=0，系统仍然放行错误。因此两模型一致不能视为正确性的证明。')

    page(d,'3 候选下限Tp的个数预算')
    text(d,'Tp的目标是在尽量保留可定位目标的前提下，减少极弱候选。公开val共有797张图、20,608个GT；实验室val有36张图、92个GT。先用conf=0.01生成缓存，再对各阈值分别匹配剩余候选。每个阈值的GT分母固定不变。')
    rows=[]
    for t in ['0.01','0.02','0.03','0.05','0.1']:
        x=pub['threshold_totals'][t]
        rows.append([t,f"{x['candidates']:,}",f"{x['matched']:,}",f"{19272-x['matched']:,}",f"{40245-x['candidates']:,}"])
    table(d,['Tp','保留候选','匹配GT','比0.01少匹配','比0.01少候选'],rows,[2,3.4,3.4,4,3.7])
    equation(d,'公开域允许少匹配数','向下取整（20608 × 0.01）',tail='206个')
    text(d,'原规则“每个域最多损失1个百分点定位召回”，换成个数就是：公开域最多少匹配206个GT；实验室域向下取整(92×0.01)=0个，即不允许额外少匹配。1个百分点是以全部GT为分母，不是以基准已匹配数为分母的1%。')
    equation(d,'Tp为0.02时的定位召回','19133','20608',tail='92.843%')
    equation(d,'相对0.01的召回损失','19272 − 19133','20608',tail='0.006745，即0.675个百分点')
    text(d,'0.02少匹配139个GT，低于206个预算，同时减少4,821个候选；0.03少匹配220个，超过预算。在已测试离散网格上，0.02是同时满足两域约束的最大值。实验室两个阈值都匹配90/92个GT，没有变化。')
    text(d,'减少的4,821个候选不应全部称作背景；其中可能有重复、局部以及少量原本能匹配GT的目标。若Tr仍为0.40，将Tp从0.01改为0.02并不会减少VLM调用，因为这些候选原本也不在复核区间；主要减少弱候选存储和待处理量。')
    text(d,'1个百分点是研究者设定的开发容忍度。它让选择过程透明，但不能写成数据证明的唯一最佳预算。公开域若允许少匹配0个、103个、206个、309个，且实验室不允许额外漏匹配，在当前网格中分别得到0.01、0.01、0.02、0.04。这里是预算敏感性说明，没有凭测试集重新选择Tp。')

    page(d,'4 自动接受阈值Ta的依据和限制')
    text(d,'历史选择程序先在700项分层开发样本中保留定位有效的402项，且所有样本置信度小于0.90，再找直接分支类别精度首次达到95%的网格点。各置信层等量抽样，未按自然候选数量还原。下表重现历史规则，不把它解释成完整验证集统计。')
    table(d,['候选Ta','直接接受数','正确数','历史样本内精度'],[
        ['0.70','236','218','218/236 = 92.37%'],
        ['0.80','171','163','163/171 = 95.32%'],
        ['0.85','87','84','84/87 = 96.55%'],
    ],[3,4,3,6.5])
    text(d,'历史171项只覆盖0.80至小于0.90内的定位有效样本，没有包含C≥0.90，也没有包含定位失败。将163/171写成“所有C≥0.80直接输出的精度”是错误的。此外95%为开发目标而非统计置信下限；现有记录不足以将整个搜索称为在查看结果前完成了预注册。')
    text(d,'下表改用公开val全部候选，并固定在Tp=0.02时一次性确定的GT配对。该口径与90.50%对89.97%的旧测试增量一致，可用于追溯候选筛选价值。')
    table(d,['Ta','直接候选总数','定位且分类正确','端到端比例'],[[f"{x['threshold']:.2f}",str(x['outputs']),str(x['correct']),f"{x['correct']}/{x['outputs']} = {pct(x['correct'],x['outputs'])}"] for x in fixed_high],[2,4,4.5,6])
    text(d,'判断：0.80可以保留为已运行、待全量复测的固定工作点，但不能说它在完整候选上满足95%端到端精度。在固定配对口径中，0.80为92.31%、0.85为94.70%、0.90为97.07%。如果目标改为完整候选精度至少95%，则在这组网格上应讨论0.90，并重新完成validation选择，而不能用旧test结果悄悄改Ta。')
    text(d,'提高Ta会增加VLM调用区间，并可能把原本正确的高置信结果转入复核后拒绝，因此不是越高越好。当前可先保持0.80完成V3同工作点验证，完整报告精度、覆盖与调用量，再决定是否另设新实验。')

    page(d,'5 匹配口径为什么会改变精度以及Tr如何得到')
    text(d,'本项目同时存在两种离线匹配口径。固定配对：在C≥Tp的全集上匹配一次，之后即使筛掉候选也不改变GT归属，便于跟踪同一个候选的正误。重新配对：在每个最终保留集合上重新执行一对一匹配，适合评价最后输出集合。两者不能混在同一张比较表。')
    table(d,['公开val阈值','固定Tp配对 正确/候选','该阈值重新配对 正确/候选'],[
        ['0.80','12836/13905 = 92.31%','13113/13905 = 94.30%'],
        ['0.85','11363/11999 = 94.70%','11519/11999 = 96.00%'],
        ['0.90','8652/8913 = 97.07%','8715/8913 = 97.78%'],
    ],[2.5,7,7])
    text(d,'原因举例：两个候选都对应同一物体，全集匹配把GT分给低置信候选，后续低置信项被拒绝而高置信项被保留。固定配对仍把后者记成重复；对最终集合重新匹配则可能将它计为有效。正式报告应保留固定配对作为历史可追溯诊断，同时对两个方法的最终输出使用相同的重新匹配规则。两种自定义IoU50评价均不是官方COCO分割mAP。')
    text(d,'Tr的历史计算固定Ta=0.80，仍只用定位有效开发子集。表中“区间项数”是该分析子集的数量，不是所有真实API请求数；700项历史响应早已缓存，不能写成只调用199次就得出整套结果。')
    table(d,['Tr','区间项数','同类确认','确认正确','确认精度'],[
        [f"{r['tr']:.2f}",r['vlm_calls'],r['review_accepted'],r['review_accepted_correct'],pct(r['review_accepted_correct'],r['review_accepted'])]
        for r in old['threshold_grid'] if r['ta']==.8 and r['tr']<.8
    ],[2,3,3,3,5.5])
    text(d,'Tr=0.40对应103/108=95.37%，0.30对应116/124=93.55%，因此在历史95%条件语义目标下选0.40。后续区间并不单调：0.50为78/83=93.98%，0.70为36/40=90.00%。这表明样本构成与错误共识会影响结果，不能把0.40解释成稳定、唯一的性能拐点。')

    page(d,'6 开发样本所有主要指标的分子和分母')
    text(d,'本节限定在历史402项定位有效的分层验证候选中。取C≥0.40后留下370项，其中325项YOLO类别正确、45项错误。这是开发样本的条件分析，不是全部797张公开val图像的总体结果。')
    table(d,['分支','候选总数','YOLO原本正确','接受','接受且正确'],[
        ['0.40≤C<0.80','199','162','108','103'],
        ['0.80≤C<0.90','171','163','171','163'],
        ['合计','370','325','279','266'],
    ],[5,2.8,3.2,2.5,3])
    table(d,['指标','分子是谁','分母是谁','逐步计算'],[
        ['VLM确认精度','中置信被确认且正确','中置信被确认','103/108 = 95.37%'],
        ['直接分支精度','高置信正确','高置信直接接受','163/171 = 95.32%'],
        ['总接受精度','两分支接受且正确','两分支所有接受','(103+163)/(108+171) = 95.34%'],
        ['样本自动覆盖率','自动接受279项','该分析池370项','279/370 = 75.41%'],
        ['总正确保留率','自动接受且正确266项','原本正确325项','266/325 = 81.85%'],
        ['VLM正确保留率','中置信正确且接受103项','中置信原本正确162项','103/162 = 63.58%'],
        ['VLM错类拦截率','中置信错类且未接受32项','中置信原本错类37项','(37−5)/37 = 86.49%'],
    ],[3.1,4.2,4.2,5])
    text(d,'这里的“覆盖率”分母是370个候选，不能解释为GT召回或整个场景里75.41%的物体已经正确识别。需要表达GT覆盖时，分子应为自动输出正确匹配到的不同GT数，分母为全部GT数。')
    equation(d,'同输出数正确增量','266 − 253',tail='13个')
    text(d,'纯YOLO对照在同一个370项池中按置信度降序取前279项，253项正确，即253/279=90.68%。联合方法同样输出279项，其中266项正确，即95.34%，增加13项、4.66个百分点。由于未改类，联合方法并未创造新正确类别，而是在相同输出数量下更好地选择了原本正确的候选。')

    page(d,'7 历史独立测试的原始计数与高精度解释')
    text(d,'以下为历史V1真实调用后按Top-1一致规则回放的test结果。838张图、17,684个GT；无尺寸或边缘筛选。全部中置信候选为4,108项，其中抽样400项实际调用，来自247张图；399项响应合法，1项被服务商拒绝并转review_required。调用失败保留在系统评价分母中。')
    table(d,['400项候选分解','VLM接受','VLM未接受','合计'],[
        ['定位有效且YOLO类别正确','129','59','188'],
        ['定位有效但YOLO错类','8','41','49'],
        ['定位无效 包括重复和低IoU','70','93','163'],
        ['合计','207','193','400'],
    ],[8,2.8,2.9,2.8])
    equation(d,'条件语义确认精度','129','129 + 8',tail='129/137 = 94.16%')
    text(d,'分子129是接受、定位有效且类别正确的候选；分母137是全部接受且定位有效的候选。排除了接受但定位无效的70项，因此94.16%不能叫系统总体准确率。')
    equation(d,'中置信端到端接受精度','129','129 + 8 + 70',tail='129/207 = 62.32%')
    table(d,['其他必报指标','分子 / 分母','结果'],[
        ['全部候选YOLO正确比例','188 / 400','47.00%'],
        ['定位有效时YOLO类别精度','188 / (188+49)','79.32%'],
        ['VLM接受率','207 / 400','51.75%'],
        ['原正确结果保留率','129 / 188','68.62%'],
        ['全部错误候选拦截率','(41+93) / (49+163)','63.21%'],
        ['仅定位有效错类拦截率','41 / 49','83.67%'],
        ['接受项的有效定位比例','137 / 207','66.18%'],
    ],[6.8,6.5,3.2])
    text(d,'“接受项的有效定位比例”不要命名为掩膜纯度。掩膜纯度是逐像素交集面积除以预测掩膜面积，两者单位和问题都不同。GT缺标或类别错误也会影响这些指标；本表按现有GT计算，不能自动认定所有定位无效项都是背景。')

    page(d,'8 抽样总体估计和90%以上指标的计算')
    text(d,'400项不是按自然频率抽取，而是四个置信层各100项。各层总体分别为845、860、971、1,432，因此每个样本代表8.45、8.60、9.71、14.32个总体候选。权重只恢复抽样比例，不是人为加权性能分数。估计出现小数是正常的，表示期望规模而非真实存在半个物体。')
    table(d,['置信层','总体/抽样','接受','接受且有效','接受且正确'],[
        ['0.40–0.50','845/100','43','17','15'],
        ['0.50–0.60','860/100','49','28','26'],
        ['0.60–0.70','971/100','50','35','34'],
        ['0.70–0.80','1432/100','65','57','54'],
    ],[3.3,3.3,3,3.5,3.4])
    text(d,'中置信接受数估计：43×8.45 + 49×8.60 + 50×9.71 + 65×14.32 = 2,201.05。接受且有效数：17×8.45 + 28×8.60 + 35×9.71 + 57×14.32 = 1,540.54。接受且正确数：15×8.45 + 26×8.60 + 34×9.71 + 54×14.32 = 1,453.77。')
    equation(d,'总体条件语义确认精度估计','1453.77','1540.54',tail='94.37%')
    equation(d,'总体中置信端到端精度估计','1453.77','2201.05',tail='66.05%')
    text(d,'各层条件语义精度分别是15/17=88.24%、26/28=92.86%、34/35=97.14%、54/57=94.74%。不要直接平均四个百分比来得到总体精度，应先恢复各层的正确和接受计数再相除。')
    text(d,'固定Tp配对下，高置信直接接受13,080项，其中12,376项正确，精度为12,376/13,080=94.62%。与中置信估计合并后计算如下。')
    equation(d,'总自动输出精度估计','12376 + 1453.77','13080 + 2201.05',tail='13829.77/15281.05 = 90.50%')
    text(d,'相同输出数纯YOLO取前15,281项，13,748项正确：13,748/15,281=89.97%。正确数增量=13,829.77−13,748=81.77；精度差=90.5027%−89.9679%=0.5348个百分点。K的0.05项差异来自估计数取整。')
    text(d,'正确GT自动覆盖估计为13,829.77/17,684=78.20%；候选自动接受比例为15,281.05/27,461=55.65%；VLM调用比例为4,108/27,461=14.96%。三项分母分别是全部GT、Tp以上候选、Tp以上候选，不能互换。')

    page(d,'9 增量的95%抽样区间究竟是什么')
    text(d,'需要区分三种不同的95%：开发精度目标95%是一条人为选定的筛选标准；某个精度的95%置信区间描述抽样不确定性；增量的95%区间则描述“比同输出数YOLO多或少多少正确结果”的不确定性。后两者都不意味着精度达到95%，更不意味着提升95%。')
    text(d,'旧测试只调用了4,108项中的400项，尚不知道其余候选的Qwen响应。因此81.77个额外正确输出是外推估计。代码在四个固定置信层内部各有放回抽100项，保持每层100项，合起来仍是400项；用相同扩展权重重新计算总接受数、总正确数和同输出数量YOLO。重复10,000次。')
    table(d,['计算步骤','每次重采样实际做什么'],[
        ['第一步','四层分别有放回抽取100项；每项同时携带原来的接受和正确标签。'],
        ['第二步','计算该次中置信接受总数估计和正确总数估计，加上固定高置信分支。'],
        ['第三步','将该次自动输出数四舍五入为K，并重新取纯YOLO置信度最高的K项。'],
        ['第四步','该次增量 = 联合正确数估计 − 同K纯YOLO正确数。'],
        ['第五步','将10,000个增量排序，取2.5%分位数和97.5%分位数。'],
    ],[3,13.5])
    equation(d,'历史增量95%抽样区间','[−64.81，+219.32] 个正确输出')
    text(d,'它表示当前抽样信息对总体净增量的估计仍很不精确：小幅负值和正值都与本次抽样相容。不能将下界为负解释为已经证明方法有害，也不能将点估计为正解释为已经证明有效。10,000次中8,552次为正仅是重采样结果占比，不是“方法有效概率85.52%”，也不是标准显著性检验的p值。')
    text(d,'严格的95%覆盖含义：如果在相同抽样设计下反复抽样并构造区间，理想情况下约95%的区间覆盖固定总体参数；它不表示当前固定参数有95%的随机概率落入某个已经算出的区间。此处bootstrap是近似方法，未作有限总体修正，也未覆盖GT误标、模型漂移或新场景差异。')
    text(d,'这里实际执行的是分层候选bootstrap，不是图像簇bootstrap。前者近似本次候选抽样外推误差；后者以图像为重采样单位，可用于场景差异分析。不能把400候选称为400独立场景。若对固定4,108候选全部调用一次，则该有限集合的接受数不再需要抽样外推；新环境泛化和API响应波动仍未因此消失。')

    page(d,'10 尺寸变化与定位诊断的历史原因')
    text(d,'历史上发现部分小目标和图像边缘目标无法辨认，因此尝试用640尺度上的短边不小于64像素筛选VLM输入。这只对应图像信息量，不能在没有深度和相机尺度标定时解释成物理抓取尺寸，也不能因此删除训练集或GT。')
    table(d,['阶段','规则与目的','应如何使用'],[
        ['早期短边筛选','短边≥64像素，减少无法辨认的小目标','作为历史预试验，不套用到当前全部结果。'],
        ['细长例外','短边≥64；或长宽比≥3且长边≥128、掩膜面积≥1024','避免误删细长金属杆、管材和木条；不能证明真实可抓。'],
        ['完整标注模型C','恢复全部尺寸标注，合并矿物类别；不忽略小物体','当前YOLO数据和模型口径。'],
        ['冻结test','无尺寸、边缘、GT掩膜质量门控；按三阈值调用','包含困难和无效候选，报告完整流程效果。'],
    ],[3.3,7,6.2])
    text(d,'早期细长规则在公开val的35,424个候选中保留9,515项，其中7,523项由短边条件保留，1,992项由细长例外保留。这个分母与当前4,108个test中置信候选属于不同域、不同阶段，不能放在一起计算提升。')
    text(d,'为什么做定位诊断：VLM只能确认所见目标的类别，而无法从类别一致性知道某候选是否重复、是否满足分割IoU标准。400项test中70个被接受但未一对一匹配：40项重复、24项弱重叠、6项无重叠。因此类别确认很好与端到端效果一般可以同时发生。')
    equation(d,'掩膜纯度','预测掩膜与GT交集面积','预测掩膜面积')
    equation(d,'掩膜完整度','预测掩膜与GT交集面积','GT掩膜面积')
    text(d,'这些指标使用GT，只用于离线诊断；不得把它们作为上线调用前提。在已接受且匹配的137项中，若再用GT筛选纯度、完整度都不低于0.75，仅剩104项，其中97项正确，97/104=93.27%，并没有比129/137=94.16%更好。故现有证据不支持为提高语义精度再加一个在线掩膜质量阈值。')
    text(d,'当前决策：保持三个置信阈值和完整候选输入。要研究尺寸影响，应单独报告各尺寸组的精度、正确保留率和调用量，不能事后删除表现差的小物体后仍声称是同一总体实验。')

    page(d,'11 V3真实配对复测结果')
    text(d,'固定模型C权重、640输入、NMS IoU 0.70、max_det=300以及0.02/0.40/0.80工作点；只把实际调用提示词更新为V3，两个版本分别保存缓存。V3不仅移除了decision，还精简了类别描述和不确定性措辞，所以先进行同图同候选配对回归。')
    text(d,'本次已启动100项validation V3调用：四个0.10宽置信层各25项、100张不同图，选样不依据GT正确性或VLM结果。它是版本检查样本，优先不同图像的抽样方式没有自然总体扩展权重，不能把100项平均数直接外推成整个val总体性能。样本不覆盖所有类别，亦不用于重新选阈值。')
    bridge_path=ROOT/'artifacts/pure_qwen_v3_prompt_bridge_val_20260927/run/result.json'
    if bridge_path.exists():
        bridge=load(bridge_path); br=bridge['items']; accepted=[x for x in br if x['status']=='accepted']; vc=sum(x['input_reference']['yolo_correct'] for x in accepted); vl=sum(x['input_reference']['localization_valid'] for x in accepted)
        analysis=load(ROOT/'artifacts/pure_qwen_v3_prompt_bridge_val_20260927/analysis.json')
        table(d,['同一100候选','历史V1','本次V3'],[
            ['合法响应','97/100','88/100'],['VLM确认','52/100','44/100'],['确认且定位有效','33','27'],['确认且正确','31','26'],['条件语义确认精度','31/33 = 93.94%','26/27 = 96.30%'],['端到端确认精度','31/52 = 59.62%','26/44 = 59.09%'],['原正确结果保留','31/45 = 68.89%','26/45 = 57.78%'],['全部错误候选拦截','34/55 = 61.82%','37/55 = 67.27%'],
        ],[6.5,5,5])
        text(d,'本次V3实际HTTP请求100次，88项合法；6项证据字段返回字符串而非数组、3项网络异常、2项HTTP错误、1项JSON解析失败。6项字段错误的原始Top-1均为unknown，即使规范成数组也不会被确认，所以不能声称修复数组类型就一定提升接受数量。所有失败按未确认计入分母。')
        text(d,'两版本均合法的87项中，Top-1相同78项，即78/87=89.66%；V1接受47项、正确28项，28/47=59.57%；V3接受43项、正确26项，26/43=60.47%。差异不能全部归因于提示词，因为两次服务时间和模型后端状态并未同时控制。')
        text(d,'判断：96.30%的条件精度提高伴随正确保留率下降，端到端精度未提高。100项只能支持版本诊断，不能证明V3总体改进，也不支持为了追求显著结果而不断扩大样本。若全量测试，目的应是查清固定工作点的真实计数。')
    else:
        text(d,'生成本文时本次100项尚在运行，不填入中途指标，也不将历史V1输出当成V3。完成后以该批次result.json重新生成本节。')
    page(d,'12 固定测试池全量实验的执行口径')
    text(d,'若完成全部test：全量指838张test图中0.40≤C<0.80的全部4,108个候选，而不是所有27,461个Tp以上候选。高置信13,080项按规则无需VLM；低置信10,273项保留待复核。不得先按GT或人工判断排除不清晰目标。')
    text(d,'全量结果至少保留两套计数：固定Tp配对的候选筛选结果，用于连接历史；对最终联合输出与同数量YOLO输出分别按相同规则重新匹配，用于评价实际输出集合。两套都要有接受总数、正确总数、定位失败数、类别错误数及失败调用数，不能挑较好的口径作为唯一结果。')
    text(d,'统计说明：全量调用可去掉固定测试池的候选抽样误差，但这批test已多轮查看，V3又是在此后确定，因此新结果应命名为“既有测试池全量复测”，不能称为V3首次严格未见独立测试。阈值若后续修改，应回到validation，并用新的未参与开发数据验证泛化。')
    text(d,'成本应实测：旧399次成功请求总691,662 token，平均1,733.49 token，旧平均墙钟3.95秒/请求。旧均值外推4,108项约712万token，但本次延迟可能不同。总成本须计入失败请求已消耗的token，响应时间与串行累计耗时、实际并发墙钟时间分别报告。')
    text(d,'本次V3记录到输入143,861、输出13,784，共157,645 token（95项响应有usage，包含字段或JSON不合法但已产生token的响应；没有usage的错误无法据此断言零计费）。全部请求累计1,155.81秒，均值11.56秒，中位10.20秒，P95为20.33秒。按本次均值粗估4,108项串行约13.2小时，三并发理想约4.4小时；不含重试、排队和并发限流，不能承诺此运行时间。')

    text(d,'本轮100项validation已完成，4,108项test全量尚未启动。测试范围应明确选择原400项配对复测还是4,108项全量；不能将“全部完成100项”写成“完整test已完成”。在继续之前冻结失败处理：保留本次严格解析与失败转review规则，若增加重试或改变解析器，应另记版本和首次响应结果，不按类别或正误挑选重试项。')
    page(d,'13 V3提示词与程序采用规则')
    text(d,'System Prompt和User Prompt从当前生产模块直接读取，避免Word与代码不一致。第一张图带洋红目标标记；第二张是无标记扩边裁剪。裁剪每一侧扩展原框宽或高的30%，未触及图像边缘时宽高约为原框的1.6倍。它提供细节和少量背景，不保证排除所有邻近目标。')
    add_code_paragraph(d,SYSTEM_PROMPT_V3); TRACE.append('```text\n'+SYSTEM_PROMPT_V3+'\n```\n')
    text(d,'User Prompt只提供固定类别全集和可能的视觉特征，不泄漏YOLO类别、置信度、GT或人工审核结论。细长且弯曲的管材不因弯曲自动归为软塑料；石膏板不能仅凭浅色和平整判断。描述仍属于语言先验，不是已验证的材料物理定律。')
    add_code_paragraph(d,USER_PROMPT_V3); TRACE.append('```text\n'+USER_PROMPT_V3+'\n```\n')
    example={'top_1_class':'hard_plastic','top_2_class':'metal','evidence_for_top_1':['smooth manufactured tubular surface','hollow pipe-like fragment'],'evidence_against_top_1':[]}
    add_code_paragraph(d,json.dumps(example,ensure_ascii=False,indent=2))
    text(d,'例子仅用于解释schema，不是实验输出。如果YOLO原类别也是hard_plastic，且候选在复核区间，则确认；若YOLO类别为metal，仍保留原候选并转review_required，不改为hard_plastic。证据字符串只用于审计，不再计算属性一致性分数、融合权重或额外语义阈值。')

    page(d,'14 可用于论文的表述与结论边界')
    text(d,'方法表述：本研究采用三阈值选择性语义确认。候选阈值通过两域验证集定位匹配数量的容忍预算确定；复核上下界由置信分层开发样本中的直接分支和一致确认分支表现确定，并冻结为0.02、0.40和0.80。由于上下界开发依赖定位有效子集且采样比例不等，该工作点作为可复现的开发配置进行后续测试，不宣称自然总体上的唯一最优。')
    text(d,'评价表述：VLM接收目标标记全图与扩边裁剪并返回独立Top-1类别。程序仅确认与YOLO一致的合法结果。GT用于离线类别无关一对一IoU50配对，分别统计定位有效条件下的语义确认精度与包含定位失败的端到端接受精度。保持每一指标的分母显式一致，并以同自动输出数量的纯YOLO置信度排序作为对照。')
    text(d,'历史结果表述：在400项真实测试调用中，207项被确认；其中129项定位与类别均正确，8项定位有效但错类，70项定位无效。条件语义确认精度为129/137=94.16%，端到端接受精度为129/207=62.32%。分层外推至4,108项后，条件语义精度为94.37%；加入高置信直通分支，固定配对下总输出精度估计90.50%，同数量YOLO为89.97%。增量区间包含0，当前抽样尚不能明确证明总体净增益。')
    text(d,'研究意义：选择性复核的任务是提高自动接受结果的可靠性，同时保留尽可能多的正确结果，并降低全量VLM调用量。拒绝部分错误可以提高接受精度，但必然可能牺牲覆盖，不能只报90%以上的精度而不报接受数和正确保留率。VLM确认也不解决掩膜修复、目标去重和机器人几何可操作性。')
    text(d,'前一轮关于样本量的解释亦应修正：按预期精度0.94、普通二项近似和±5个百分点计算的87个“已确认且定位有效实例”，只是一种粗略规划，不保证实际Wilson区间恰好为±5个百分点，也没有考虑分层、聚类或版本差异。100个候选适合先检查V3输出分布，260至400项不是已证明充分的正式样本量。全量4,108项可直接回答固定测试池结果。')
    text(d,'关于95%区间的早前31/33例子：历史V1在所选100项中的定位有效且确认数为33，正确31，31/33=93.94%；Wilson区间80.39%至98.32%是该小子集的近似比例区间。它不等于81.77个增量的bootstrap区间，也不表示新V3已经达到该表现。优先不同图像抽样及相邻场景相关性限制其总体推断。')

    page(d,'附录 数据来源与复现说明')
    text(d,'本版数值优先依据机器可读文件和当前代码；历史md或Word中的“当前”“最优”可能只在当时有效。原始GT未在本次修改，不通过修正标签使结果变好；若后续GT审核形成新版本，应同时报告原始和修订标注下的结果。')
    for name in [
        'artifacts/waste10_full_C_validation_thresholds_20260923/public_summary.json',
        'artifacts/waste10_full_C_validation_thresholds_20260923/lab_summary.json',
        'artifacts/top1_agreement_threshold_reassessment_20260924/result.json',
        'artifacts/waste10_full_C_selective_qwen_independent_test_20260924/independent_test_analysis.json',
        'paper_experiments/scripts/analyze_frozen_public_test_selective_qwen.py',
        'paper_experiments/scripts/prepare_frozen_public_test_qwen_sample.py',
        'paper_experiments/docs/fixed_geometry_vlm_threshold_selection_20260924_zh.md',
        'artifacts/pure_qwen_v3_prompt_bridge_val_20260927/manifest.json',
        'wastekg/llm/pure_qwen_prompt.py',
        'wastekg/perception/pure_qwen_verifier.py',
    ]:
        text(d,name.replace('/', ' / '))
    text(d,'校核程序重新计算公开val固定配对的Ta统计，并检验历史test的129/137/207和开发266/279等关键计数。来源文件SHA256另存于artifacts/threshold_logic_audit_20260927/verified_counts.json。')
    d.save(OUT)
    MD.write_text('\n'.join(TRACE),encoding='utf-8')
    print(str(OUT)); print('native_equations',len(d._element.xpath('//m:oMath')))


if __name__=='__main__':
    main()
