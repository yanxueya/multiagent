"""Revise the scientific argument and KG sections without changing measured results."""
from pathlib import Path
import hashlib, json, re
from docx import Document
from docx.shared import Cm, Pt
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_COLOR_INDEX
from docx.shared import RGBColor

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / 'artifacts/aei_kg_revision_20261015'
SRC = ROOT / 'paper_experiments/docs/小论文1012_V3提示词与V1证据分层修订稿_20261015.docx'
OUT = ROOT / 'paper_experiments/docs/小论文1012_AEI科学问题与三层知识图谱修订稿_20261015.docx'
d = Document(SRC)
source_hash = hashlib.sha256(SRC.read_bytes()).hexdigest()
original_images = len(d.inline_shapes)
original_formulas = len(d.element.xpath('//m:oMath'))
original_tables = [[ [c.text for c in r.cells] for r in t.rows] for t in d.tables]
replaced_field_table = None

def find(prefix):
    return next(p for p in d.paragraphs if p.text.startswith(prefix))

def put(text, anchor, style='Normal'):
    p = d.add_paragraph(text, style)
    anchor.addprevious(p._p)
    return p

def replace(prefix, text):
    find(prefix).text = text

def clear_between(start, end):
    a, b = find(start)._p, find(end)._p
    p = a.getnext()
    while p is not b:
        nxt = p.getnext()
        p.getparent().remove(p)
        p = nxt
    return b

def table(title, rows, anchor, widths):
    p = put('表NEW ' + title, anchor, 'Caption')
    p.paragraph_format.keep_with_next = True
    t = d.add_table(rows=1, cols=len(rows[0])); t.autofit = False
    for c,w in zip(t.columns,widths): c.width = Cm(w)
    for i, vals in enumerate(rows):
        row = t.rows[0] if i == 0 else t.add_row()
        rp = row._tr.get_or_add_trPr(); rp.append(OxmlElement('w:cantSplit'))
        if i == 0: rp.append(OxmlElement('w:tblHeader'))
        for c,v,w in zip(row.cells,vals,widths):
            c.text = str(v); c.width = Cm(w); c.vertical_alignment = 1
            sh=OxmlElement('w:shd'); sh.set(qn('w:fill'),'DFEAF2' if i==0 else ('F6F8FA' if i%2 else 'FFFFFF'))
            c._tc.get_or_add_tcPr().append(sh)
            for p in c.paragraphs:
                p.paragraph_format.space_before = Pt(3)
                p.paragraph_format.space_after = Pt(3)
                p.paragraph_format.line_spacing = 1.05
                for r in p.runs: r.font.size = Pt(9); r.bold = i==0
    borders=OxmlElement('w:tblBorders')
    for side in ('top','left','bottom','right','insideH','insideV'):
        x=OxmlElement('w:'+side); x.set(qn('w:val'),'single'); x.set(qn('w:sz'),'4'); x.set(qn('w:color'),'D9D9D9'); borders.append(x)
    t._tbl.tblPr.append(borders); anchor.addprevious(t._tbl)
    return t

# Title, abstract and problem-driven introduction.
d.paragraphs[0].text = '面向建筑废弃物分拣的选择性视觉语言复核与事件驱动知识图谱'
d.paragraphs[1].text = 'Selective vision–language verification and event-driven knowledge graphs for construction waste sorting'
replace('建筑废弃物分拣需要将实例定位',
    '建筑废弃物分拣不仅需要识别物体，还需要判断哪些识别结果可以接受，并在场景变化后保留可追溯的处理状态。针对语义复核开销与结果可信度之间的取舍，以及视觉输出与任务状态脱节的问题，本文提出选择性视觉语言复核与事件驱动知识图谱方法。YOLO11n-seg生成实例掩膜与类别假设；验证集开发的三个阈值将候选划分为暂缓处理、VLM复核和直接接受，仅在有效VLM Top-1与YOLO类别一致时确认中置信候选。长期类别知识、短期场景记忆和动作与观测事件分别表示处理先验、当前实例及状态变化依据。公开数据统一为10类，混合域适配模型C在公开与实验室测试集的Mask mAP50–95分别为68.52%和92.37%。已完成的V1公开测试抽样包含400项候选，其中237项达到离线定位标准；在该子集内，复核拦截41/49个错类、保留129/188个正确项，确认精度由原候选的188/237＝79.32%提高至129/137＝94.16%。全部400项的接受精度为129/207＝62.32%，显示收益取决于定位条件。共同600项验证样本中，选择性路由相对全量复核减少33.33%的调用。知识应用通过真实响应写入、17组RGB变化和50次确定性软件回放验证，分别检验语义来源、观测关联和状态约束。结果表明，该方法能够在保留与拒绝的取舍中获得更可信的语义子集，并将其组织为可查询的任务知识状态；后续真机执行仍需独立验证。')
replace('关键词：','关键词：建筑废弃物分拣；选择性预测；视觉语言复核；知识图谱；事件溯源')
a = clear_between('1 引言','2 相关研究')
intro = [
    '建筑与拆除废弃物具有材质混杂、形态破碎和堆叠遮挡等特征。视觉分拣系统需要发现目标、确定类别，并据此组织后续处理。已有研究将目标检测、实例分割与机器人抓取结合，推动建筑废弃物自动分选[1,2]；公开基准与拥挤场景研究进一步表明，类别标签与实例边界必须共同考虑[3,4]。然而，一帧图像中的检测结果并不能直接回答某个类别判断是否足够可信、目标受到何种处理约束，以及操作后其状态应如何改变。',
    '这一问题包含相互衔接的两个环节。首先，检测器分数反映模型对当前预测的相对支持程度，却不是经校准的任务正确概率。直接接受所有候选会将错类与不可靠定位传递到后续任务；一味提高阈值又会舍弃可识别物体。其次，即使类别已经接受，也不能据此推断允许执行或动作已经完成。例如，玻璃的类别判断与其处理风险是不同事实，已选择的目标与经重新观测确认移除的目标也应处于不同任务状态。研究因此需要同时处理语义筛选和状态组织，而非仅提高一个图像级精度数值。',
    '视觉语言模型为类别判断提供了与检测器不同的语义信息。AEI中的相关工作围绕施工危险识别与报告生成组织视觉语言框架[6]，并将领域知识、多模态模型与推理过程分别设计以支持安全检查[19]。这些研究说明，模型的作用应由工程任务和可验证输出界定。对建筑废弃物而言，直接使用VLM还要承担多目标发现与定位；逐候选全量调用则增加时延与token开销。本文让YOLO保持定位职责，VLM只对指定目标进行独立类别判断，不把语义一致作为掩膜正确的替代证据。',
    '这种复核是一种选择性确认：VLM不修改YOLO类别，而是支持保留或暂缓原判断。其研究价值应体现为拦截多少原错误、保留多少原正确、接受结果有多可信，以及付出多少调用成本。接受子集精度提高并不意味着正确物体总数增加。选择性预测的风险—覆盖权衡[5]为评价提供了基础，本文进一步在相同候选及固定几何配对下分别统计类别确认和定位条件，避免因更换评价对象而夸大收益。',
    '视觉结果进入任务过程后，需要将稳定的类别知识与变化的对象状态分开，并记录变化的来源。已有工程研究将连续图像检测转化为可查询的施工过程知识[8]，通过分层图表示加工对象及其中间状态[17]，或围绕决策知识的检索和导航验证图谱用途[18]。其共同启示是：知识图谱的价值应通过具体问题的可回答性和应用结果体现，而不只由节点数量或可视化形式证明。本文据此围绕当前目标、判断依据、处理约束和前后变化建立三层表示。',
    '本研究的核心科学问题是：在有限的语义复核开销下，如何从建筑废弃物实例分割结果中筛选出更可信的类别判断，并将这些判断及后续场景变化组织成可追溯、可一致更新的知识状态？这一问题分解为两个可检验子问题。RQ1：固定YOLO候选后，选择性VLM确认能在多大程度上拦截错误、保留正确结果，并减少调用？RQ2：分离类别先验、实例状态与事件证据后，系统能否回答当前状态及其依据，并避免把类别接受、动作许可和观测完成混为一谈？',
    '围绕上述问题，本文首先以公开数据、实验室数据及其混合适配建立统一10类实例分割前端；其次构建由验证集开发的三阈值路由，采用不向VLM透露YOLO预测的双图复核，并以同候选四格计数报告确认收益与代价；最后建立类别知识—场景记忆—事件日志表示，以真实历史响应、RGB前后变化和确定性软件回放检验知识写入、查询与更新。A/B/C训练提供前端选择依据，三层划分提供信息职责，二者均不被包装为新的网络结构或通用世界模型。',
    '本文的贡献在于给出视觉语义筛选与任务知识状态衔接的可复现方法及其证据链：一方面明确复核的条件收益和成本，另一方面将状态结论连接到类别先验、观测和事件。第2节讨论相关研究，第3节给出方法，第4节说明阈值开发与实验协议，第5节报告视觉和知识应用结果，第6节总结研究结论。'
]
for s in intro: put(s,a)
replace('图像检测与知识图谱的结合可将',
    '工程知识图谱的应用通常从业务对象和查询需求出发，再定义实体、关系及证据来源。Pfitzner等将连续图像、对象检测和知识图谱连接，用于施工过程分析[8]；Bao等以加工过程的中间状态及几何、非几何信息组织分层领域图谱，并以应用案例验证其用途[17]；Hao等围绕工程决策知识的表示、转换与导航开展评价[18]。这些工作支持“表示设计—数据实例化—应用检验”的研究顺序，但不意味着采用图数据库本身就能提高视觉识别精度。')
a=find('3 数据与方法')._p
put('机器人研究进一步强调场景、对象与动作语义的区分[16]，以及活动经历和感知记录的关联[14]。三层工程知识架构与服务机器人知识查询提供了组织参考[11,12]。本文针对单目标处理保留长期类别先验、当前实例记忆和动作与观测事件，具体字段由能力问题约束；与以任务规划或知识推理能力为主要结果的研究不同，本轮验证集中于视觉确认的写入、处理约束查询和RGB场景变化后的状态更新。',a)

# Expand three layers, while preserving all old figures and tables.
replace('3.4.2 类别知识与场景观测的分离','3.4.2 长期类别知识：处理先验及其适用范围')
a=find('短期层区分一次观测')._p
table('长期类别知识的内容、来源与用途',[
 ['字段或关系','知识含义及来源','在本文中的使用'],
 ['category_name；CANDIDATE_OF／CONFIRMED_AS','统一10类名称；两种关系分别保存候选假设与已接受类别','连接实例与类别知识；不以VLM不同答案自动覆盖原类别'],
 ['risk_level；fragility','低／中／高的风险与易碎性工程先验','解释默认处理边界；不是RGB测量，也不是危险性鉴定'],
 ['graspability_prior','类别层面的低／中／高抓取先验','作为任务信息参考；不表示该实例可达、可夹或抓取成功概率'],
 ['default_handling_policy','人工定义的默认处理策略','实例资格查询的默认边界；auto_allowed不等于真机执行许可'],
 ['vlm_review_policy','当前10类均为threshold_based','与统一三阈值保持一致；不启用玻璃或石膏板类别例外']
],a,[4.7,6.4,6.3])
put('例如，木材、硬塑料和纸板的默认策略为auto_allowed，玻璃为human_confirmation_required；其余类别的具体种子见附录C。这些设置是当前受控任务的工程先验，不是由本轮图像训练或抓取统计学得。长期层不保存当前待抓顺序和规划优先级；实例几何、识别状态及后续资格检查仍需单独读取。现存旧visual_prototype／visual_conflicts字段不进入本文的V3同类确认路径。',a)
put('3.4.3 短期场景记忆：观测证据与实例当前状态',a,'Heading 3')
a=find('表6 ')._p
table('短期知识字段与状态分离',[
 ['信息组','主要字段或关系','语义及更新方式'],
 ['场景与来源','Scene：scene_id、captured_at、rgb_ref、depth_ref；CONTAINS','每次重新观测生成新Scene；图像引用用于回溯；未知拍摄时间不推算为实际时间'],
 ['视觉证据','ObjectInstance：instance_id、bbox_2d、mask_ref、crop_ref、yolo_confidence','提供当前实例证据入口；当次原始预测另存DetectionEvent以保留历史'],
 ['识别状态','recognition_status；vlm_consistency；CANDIDATE_OF／CONFIRMED_AS','区分accepted、review_required和unknown；VLM一致性与类别接受来源分开记录'],
 ['处理与任务状态','current_handling_policy；task_status；attempt_count','处理许可、pending／processing／completed／failed及物理尝试次数独立更新'],
 ['几何扩展','center_xyz_camera、depth_valid_ratio、observed_extent_3d、occlusion_state','接口已定义；当前RGB案例不把缺失深度补成虚构坐标或可抓取结论']
],a,[2.9,7.0,7.5])
put('时间字段需要区分采集时刻与导入时刻。现有E4快照的captured_at保存了历史导入时间，因此本文用C0／C1观测顺序和原始图片引用表达前后关系，不据该时间字段计算动作耗时。实例最新状态、事件记录时间与原图采集时间分别解释，避免将技术写入时间当作物理过程时间。',a)
# The two explicit layer tables replace the older, redundant overview table.
old_caption=find('表6 ')._p
old_table=old_caption.getnext()
assert old_table.tag==qn('w:tbl')
from docx.table import Table
replaced_field_table=[ [c.text for c in r.cells] for r in Table(old_table,d).rows]
old_table.getparent().remove(old_table)
old_caption.getparent().remove(old_caption)
# Insert the event-layer explanation immediately before the first KG figure.
fig=find('图3 ')._p
image_p=fig.getprevious()
while image_p is not None and not image_p.xpath('.//w:drawing'):
    image_p=image_p.getprevious()
a=image_p if image_p is not None else fig
put('3.4.4 动作与观测事件层：状态变化的来源',a,'Heading 3')
put('第三层保存发生过的活动及其证据，故称“动作与观测事件层”，也称事件日志层。所有事件共享event_id、event_type、event_time和event_source。检测、语义复核、人工判断、规划、执行和重新观测分别记录，不能用一个动作状态字段代替全过程。事件通过关系连接实例、类别和前后场景，从而回答谁产生了判断、判断基于哪次观测、为何改变当前状态。',a)
table('事件类型、记录事实与本轮证据范围',[
 ['事件类型','记录的事实','本轮使用或验证范围'],
 ['DetectionEvent','某场景的原始框、掩膜、分数与候选类别','YOLO观测与RGB案例'],
 ['VLMReviewEvent','响应类别、可见证据、模型及实际提示词版本、token和延迟','历史V1响应与本轮离线写入回放'],
 ['HumanReviewEvent','人工确认、标记未知或处理资格决定','接口定义；不把软件interrupt自动等同于真实人工回复'],
 ['PlanningEvent／ExecutionEvent','计划意图／物理尝试与控制器结果','软件规则回放；当前RGB人工移除不创建机器人执行事件'],
 ['SceneTransitionEvent','前后场景、对应依据、变化判定及更新目标','17组RGB变化与保存快照的查询'],
 ['DepthUpdateEvent／KnowledgeEvolutionEvent','深度补全／长期知识维护','扩展接口；不计入当前已验证能力']
],a,[5.2,6.0,6.2])
put('事件的主要关系包括IN_SCENE、DETECTED、PROPOSED、REVIEWS、CHECKS_AGAINST、FROM_SCENE、TO_SCENE、UPDATES和VALIDATES。NEXT_SCENE表达观测顺序。原类别与VLM答案都保留来源；跨场景对应也需记录其获得方式。这样的组织支持沿关系回查证据，不要求每个实例都经历全部事件类型；具体字段、枚举和实现范围列于附录C。',a)

# Explicit applications: queries, not an unvalidated robot planning claim.
a=find('3.6 ')._p
put('3.5.4 知识应用：状态查询、处理约束与过程追溯',a,'Heading 3')
put('本文将知识应用落实为三个查询任务。第一，查询当前实例清单及其识别状态，同时返回原始图像、候选类别和确认来源，用于区分自动接受与待复核对象。第二，连接实例与长期类别知识，查询当前处理策略及依据，为下一步任务提供结构化输入。第三，沿场景转移和事件关系查询某个目标为何完成或仍待处理，并返回前后观测及事件来源。查询结果提供事实与约束；下一步动作由规划程序决定，不把优先级或规划顺序写入类别知识。',a)
table('知识应用的输入、查询路径与可检查输出',[
 ['应用问题','图查询路径或字段','可检查的输出'],
 ['现在有哪些目标值得继续处理？','Scene→CONTAINS→ObjectInstance；recognition_status、task_status','目标ID、接受／待复核状态、当前任务状态及图像证据'],
 ['该目标为何接受或暂缓？','DetectionEvent→DETECTED／PROPOSED；VLMReviewEvent→REVIEWS／CHECKS_AGAINST','YOLO分数、原类别、VLM Top-1、提示词版本及分歧来源'],
 ['即使类别已接受，处理仍受什么约束？','ObjectInstance→CONFIRMED_AS→WasteCategory；current_handling_policy','类别先验、默认和当前处理策略；是否仍需人工确认'],
 ['移除结论来自哪一次观测？','SceneTransitionEvent→FROM_SCENE／TO_SCENE／UPDATES；NEXT_SCENE','前后图像、对应方法、变化判定、人工／机器人动作来源']
],a,[4.0,7.0,6.4])
put('上述任务也可以用关系表实现。本文采用图表示，是为了把类别、场景、对象和事件的多种联系显式组织为同一查询路径；现有实验检验的是信息是否完整关联及规则是否一致，未测得相对其他存储方式的查询速度或规划效率优势。后续若比较图数据库和表结构，应在相同数据与查询任务上独立评价。',a)

# Align experimental design and evidence with the new applications.
replace('知识状态验证分为两部分。',
    '知识状态验证包含三个互补部分。首先从既有V1缓存按候选ID顺序选取复核区间内首条合法同类响应和首条合法分歧响应，以当前适配器离线重放知识写入；该选择不用GT，只覆盖两种分支，不用于估计分类精度。其次，E4采用同一实验室固定视角的17组640×480前后帧，其中16组为人工单目标移除，1组为出现方向对照；目标对应及类别参考来自目检诊断，并从已存快照执行状态与来源查询。最后，S0采用五类确定性软件场景，各回放10次，覆盖高置信、VLM一致、语义冲突、执行失败和未确认移除。三者分别检验真实响应的写入、图像变化及记录、给定输入下的规则一致性；不把回放次数作为独立物理试验数。')
a=find('5.5 ')._p.getnext()
put('5.5.1 真实历史响应到知识状态的写入',a,'Heading 3')
put('本轮复用PRB0101和PRB0102两条真实V1响应，核对原预测缓存、响应文件及哈希后，通过当前接口重放到独立内存图谱；未调用新API，也未改写原实验缓存。两例均以hard_plastic为YOLO假设，分别展示同类与分歧。历史响应的实际提示词版本仍记为V1，当前适配协议与重放时间单独记录，不能据此声称完成了V3视觉实验。',a)
table('历史V1响应的两条知识写入实例',[
 ['项目','PRB0101：同类','PRB0102：分歧'],
 ['YOLO类别／分数','hard_plastic／0.498178','hard_plastic／0.431744'],
 ['VLM Top-1','hard_plastic','gypsum_board'],
 ['识别状态','accepted','review_required'],
 ['当前处理策略','auto_allowed','human_review_required'],
 ['CONFIRMED_AS关系数','1，连接原hard_plastic','0，保留原候选假设'],
 ['追加事件','1 DetectionEvent＋1 VLMReviewEvent','1 DetectionEvent＋1 VLMReviewEvent'],
 ['机器人尝试次数','0','0']
],a,[5.2,6.1,6.1])
put('两例说明：同类结果建立确认关系，但不会产生执行记录；分歧则保留YOLO假设和VLM替代答案，并转入待复核。auto_allowed仅表示类别与当前状态层面的默认资格，实际执行仍依赖几何、规划及执行前检查。由于两例按规则分支选取而非按GT抽样，本表检验数据流和状态写入，不将其写成“2/2识别正确”或VLM准确率改进。',a)
put('5.5.2 RGB变化后的场景记忆与查询',a,'Heading 3')
a=find('真实图像案例中，某白色')._p
table('E4单目标快照的知识应用查询结果',[
 ['查询问题','已存快照返回值','解释'],
 ['为什么类别被接受？','mineral_aggregate；YOLO＝0.929507；accepted；vlm_consistency＝not_checked','由高置信直通接受，不能归功于VLM复核'],
 ['接受后能否直接由机器人处理？','risk_level＝medium；默认／当前策略均human_confirmation_required','类别已确认，处理仍需人工确认；二者职责分离'],
 ['为什么task_status＝completed？','SceneTransitionEvent：manual_removal、removed；人工指定对应；C0→C1','完成来自所记录的人工移除与前后观测，不是控制器成功反馈'],
 ['是否发生机器人抓取？','attempt_count＝0；无ExecutionEvent','本例没有机器人物理尝试'],
 ['如何回查？','C0_fixed_scene.jpg／C1_variant_scene.jpg；DetectionEvent与SceneTransitionEvent','图像、目标及事件保持关联；旧C0记录保留，不删除历史对象']
],a,[4.0,7.2,6.2])
put('该查询来自保存的E4单目标快照：包含10个长期类别、2个Scene、1个目标及2个事件，不是完整实验室场景中所有物体的统计。C0保留原CONTAINS联系，实例当前任务状态更新为completed，C1与C0经NEXT_SCENE相连。快照中的captured_at为导入时间，表中只使用有证据的前后顺序，不报告物理动作时长。',a)
a=find('S0五类确定性场景')._p
put('5.5.3 状态规则回放与应用证据的边界',a,'Heading 3')
a=find('结合第3.4节的能力问题')._p
table('知识状态评价的计数与计算口径',[
 ['评价项','分子／分母及结果','能够检验的内容'],
 ['RGB变化方向符合率','16组符合预期／17组＝94.12%；移除15/16，出现1/1','指定目标与固定视角下的变化诊断；无保持存在负例，非移除误报率'],
 ['软件状态转移符合率','50次符合规则／50次确定性回放＝100%','五类预定分支各10次的软件一致性'],
 ['未确认移除的假完成率','0次错误完成／20次相关回放＝0%','给定未确认移除情形不写成completed'],
 ['语义冲突的非法执行率','0次非法执行／10次冲突回放＝0%','冲突分支不越过复核门控'],
 ['要求事件关系的通过率','360条通过／360条要求检查＝100%','预定义关系与引用契约；非通用知识完备性']
],a,[4.2,6.6,6.6])
replace('结合第3.4节的能力问题',
    '结合第3.4节的能力问题，真实V1响应回放补充了Q2的类别确认来源；E4快照将Q1的目标记录、Q3的处理约束和Q4的场景变化连接起来；S0检查相应状态转移分支。三类证据共同说明该表示能组织“识别依据—当前约束—变化来源”，其中真实视觉性能仍由第5.3—5.4节评价，软件回放不重复计为感知实验。图谱应用的当前贡献是可查询的信息衔接和一致更新，而不是已经测得的抓取成功率、规划提速或图数据库相对表结构的性能优势。')

# Conclusion aligned with the stated two questions.
a=clear_between('6 结论','参考文献')
for s in [
    '本文围绕有限复核开销下的可信类别筛选及知识状态维护，构建了实例分割、选择性视觉语言确认和事件驱动知识图谱流程。统一10类后，混合域适配模型C在公开与实验室测试集获得68.52%与92.37%的Mask mAP50–95，为后续目标级复核提供固定前端。',
    '对于RQ1，V1公开测试的237项定位有效候选中，同类确认拦截41/49个错类并保留129/188个正确项，留下137项中的129项正确，确认精度94.16%。它以舍弃59个正确项为代价获得更可信的接受子集，而非增加正确目标数量。共同600项验证样本中，选择性路由比全量调用少33.33%的请求。完整400项接受精度62.32%与条件精度的差异说明，实例定位仍是系统的重要限制。',
    '对于RQ2，长期类别先验、短期实例记忆和动作与观测事件分别承担处理约束、当前状态与变化来源的职责。真实V1响应回放验证了同类确认和分歧的写入路径；E4案例支持从图谱回查类别来源、处理限制与人工移除证据；S0回放检验了预设状态更新约束。研究据此形成从视觉判断到任务知识的可审计联系，后续应以新的V3调用、保持存在的变化对照和真实执行反馈检验扩展场景，而不将当前RGB及软件结果替代真机验证。'
]: put(s,a)

# Real references support the argument in relevant paragraphs, not just a bibliography dump.
a=find('附录A ')._p
refs=[
 '[17] Bao Q, Zheng P, Dai S. Hierarchical construction and application of machining domain knowledge graph based on as-fabricated information model. Advanced Engineering Informatics, 2024, 62: 102638. https://doi.org/10.1016/j.aei.2024.102638',
 '[18] Hao J, Zhao L, Milisavljevic-Syed J, Ming Z. Integrating and navigating engineering design decision-related knowledge using decision knowledge graph. Advanced Engineering Informatics, 2021, 50: 101366. https://doi.org/10.1016/j.aei.2021.101366',
 '[19] Wang Y, Luo H, Fang W. An integrated approach for automatic safety inspection in construction: Domain knowledge with multimodal large language model. Advanced Engineering Informatics, 2025, 65: 103246. https://doi.org/10.1016/j.aei.2025.103246'
]
for s in refs: put(s,a)

# Add a full event inventory to appendix; keep the ten-category seed table intact.
a=find('附录D ')._p
put('C.1 动作与观测事件的字段清单',a,'Heading 2')
put('各事件均包含event_id、event_type、event_time和event_source。下表列出专有内容；标为扩展的类型表示当前接口可以表达，不表示本研究已经完成相应物理或知识学习实验。事件时间在离线重放时是本次重放的记录时间，原API调用时间及源响应路径另保存在审计材料中。',a)
table('八类事件的核心专有内容与职责',[
 ['事件','专有内容','职责与范围'],
 ['DetectionEvent','yolo_confidence、bbox_2d、mask_ref、crop_ref；PROPOSED类别关系','保存某次观测的原始预测，避免历史证据被当前实例状态覆盖'],
 ['VLMReviewEvent','model_name、prompt_version、protocol_version、response_valid、top_1_class、top_2_class、evidence_for_top_1、evidence_against_top_1、agreement、reason、latency_ms、input_tokens、output_tokens、thresholds','记录实际调用依据；V1实验来源与V3接口分开；证据文本不转为额外分数'],
 ['HumanReviewEvent','review_action、reason','动作含confirm_existing、mark_unknown、approve_robot、forbid_robot、discard_detection；保留人工来源'],
 ['PlanningEvent','planned_action、reason','robot_grasp、request_human_review、rescan、no_action；计划不等于执行'],
 ['ExecutionEvent','action_id、physical_attempt_started、execution_result、failure_reason','记录物理尝试及结果；mock与实机分别解释；attempt_count只随尝试开始增加'],
 ['SceneTransitionEvent','transition_type、observed_outcome、matching_method、change_summary；FROM_SCENE／TO_SCENE／UPDATES','manual_removal或robot_action；removed／still_present／uncertain；机器人路径可VALIDATES执行事件'],
 ['DepthUpdateEvent','center_xyz_camera、depth_valid_ratio、observed_extent_3d、occlusion_state','几何扩展接口；当前RGB无有效深度时保持缺失'],
 ['KnowledgeEvolutionEvent','evolution_action、reason','长期知识维护接口；不把本轮VLM分歧自动升级为新类']
],a,[4.0,8.0,5.4])
put('C.2 状态枚举及其关系',a,'Heading 2')
table('实例状态的互不替代语义',[
 ['字段','取值','为何单独保存'],
 ['recognition_status','accepted／review_required／unknown','表达原类别是否采用；不表示可执行'],
 ['vlm_consistency','agree／disagree／unknown／invalid／not_checked','区分同类、分歧、未知、格式失败和未调用'],
 ['current_handling_policy','auto_allowed／human_confirmation_required／human_review_required／robot_forbidden','表示处理边界；独立于类别状态及完成状态'],
 ['task_status','pending／processing／completed／failed','表达任务进展；processing不等于机械臂已运动'],
 ['attempt_count','非负整数','实际物理尝试计数；人工移除示例为0']
],a,[5.0,7.2,5.2])
put('当前设计不在KG中存储计划优先级、规划顺序或历史统计评分；它们属于规划策略。实例确认后，程序读取类别默认策略和当前状态形成资格信息，再由规划与执行模块决定下一步。三层是语义职责划分，非三个各自训练的模型，也不要求拆成三个数据库。',a)

# Renumber all table captions and existing prose references without touching image runs.
mapping={}; n=0
for p in d.paragraphs:
    m=re.match(r'^表(\d+|NEW) ',p.text)
    if m:
        n+=1
        if m.group(1)!='NEW': mapping[m.group(1)]=str(n)
        p.text=re.sub(r'^表(?:\d+|NEW)',f'表{n}',p.text)
        p.paragraph_format.keep_with_next=True
for p in d.paragraphs:
    if re.match(r'^表\d+ ',p.text): continue
    for r in p.runs:
        if re.search(r'(?<!代)表\d+',r.text):
            r.text=re.sub(r'(?<!代)表(\d+)',lambda m:'表'+mapping.get(m.group(1),m.group(1)),r.text)

# Captions, headings and paragraph typography; no change to existing evidence figures.
for p in d.paragraphs:
    if p.style.name.startswith('Heading'):
        p.paragraph_format.keep_with_next=True
    if p.text.startswith('[17]') or p.text.startswith('[18]') or p.text.startswith('[19]'):
        for r in p.runs:r.font.size=Pt(9)
    # Preserve the user's added prose, but remove revision-only red/yellow emphasis.
    for r in p.runs:
        if r.font.highlight_color: r.font.highlight_color=None
        if r.font.color.rgb and str(r.font.color.rgb)=='FF0000': r.font.color.rgb=RGBColor(0,0,0)

d.save(OUT)
check=Document(OUT)
now_tables=[[[c.text for c in r.cells] for r in t.rows] for t in check.tables]
assert all(t in now_tables for t in original_tables if t!=replaced_field_table), 'An original evidence table changed'
assert len(check.inline_shapes)==original_images==11
assert len(check.element.xpath('//m:oMath'))==original_formulas
text='\n'.join(p.text for p in check.paragraphs)
assert '分别代表8.45、8.60、9.71和14.32' in text
assert len(re.findall(r'^表\d+ ',text,re.M))==len(check.tables)
assert '[19]' in text and '核心科学问题' in text
(ART/'revised_text.txt').write_text(text,encoding='utf-8')
audit={'source':str(SRC),'output':str(OUT),'source_sha256':source_hash,'source_unchanged':hashlib.sha256(SRC.read_bytes()).hexdigest()==source_hash,'paragraphs':len(check.paragraphs),'tables':len(check.tables),'preserved_original_tables':len(original_tables)-1,'replaced_table':'redundant KG field overview only; all original experimental tables unchanged','inline_images':len(check.inline_shapes),'native_formulas':original_formulas,'api_calls':0,'replayed_cached_responses':2,'table_renumbering':mapping}
(ART/'manuscript_audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(audit,ensure_ascii=False,indent=2))
