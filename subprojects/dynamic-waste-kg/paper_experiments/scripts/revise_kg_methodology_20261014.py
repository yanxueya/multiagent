from pathlib import Path
from copy import deepcopy
import re, json, hashlib
from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT=Path(__file__).resolve().parents[2]
SRC=ROOT/'paper_experiments/docs/小论文1012_10类ABC与V1实验统一校核稿_20261013.docx'
OUT=ROOT/'paper_experiments/docs/小论文1012_知识图谱方法论修订稿_20261014.docx'
ART=ROOT/'artifacts/kg_methodology_revision_20261014'
ART.mkdir(parents=True,exist_ok=True)
d=Document(SRC)
before_hash=hashlib.sha256(SRC.read_bytes()).hexdigest()
ps=list(d.paragraphs)
start=next(p for p in ps if p.text.startswith('3.4 '))._p
end=next(p for p in ps if p.text.startswith('3.6 '))._p
body=d.element.body
nodes=list(body)
old=nodes[nodes.index(start):nodes.index(end)]
figures=[deepcopy(x) for x in old if x.xpath('.//w:drawing')]
assert len(figures)==3
# Retain the actual 10-class seed table as reproducibility material.
seed=next(t for t in d.tables if t.cell(0,0).text=='类别' and any('human_confirmation_required' in c.text for r in t.rows for c in r.cells))
seed_xml=deepcopy(seed._tbl)
for x in old: body.remove(x)

def para(text,style='Normal',anchor=end):
    p=d.add_paragraph(text,style)
    anchor.addprevious(p._p)
    return p

def equation(text,anchor=end):
    p=para('',anchor=anchor)
    p.alignment=1
    eq=OxmlElement('m:oMath');r=OxmlElement('m:r');t=OxmlElement('m:t');t.text=text;r.append(t);eq.append(r);p._p.append(eq)
    return p

def table(rows,title,anchor=end,widths=None):
    p=para('表NEW '+title,'Caption',anchor);p.paragraph_format.keep_with_next=True
    t=d.add_table(rows=1,cols=len(rows[0]));t.autofit=False
    if widths:
        for col,w in zip(t.columns,widths):col.width=Cm(w)
    for c,v in zip(t.rows[0].cells,rows[0]):c.text=v
    for row in rows[1:]:
        for c,v in zip(t.add_row().cells,row):c.text=str(v)
    anchor.addprevious(t._tbl)
    head=OxmlElement('w:tblHeader');t.rows[0]._tr.get_or_add_trPr().append(head)
    for ri,row in enumerate(t.rows):
        trp=row._tr.get_or_add_trPr();trp.append(OxmlElement('w:cantSplit'))
        for ci,c in enumerate(row.cells):
            if widths:c.width=Cm(widths[ci])
            pr=c._tc.get_or_add_tcPr();m=OxmlElement('w:tcMar')
            for side in ['top','left','bottom','right']:
                e=OxmlElement('w:'+side);e.set(qn('w:w'),'85');e.set(qn('w:type'),'dxa');m.append(e)
            pr.append(m);b=OxmlElement('w:tcBorders')
            for side in ['top','left','bottom','right']:
                e=OxmlElement('w:'+side);e.set(qn('w:val'),'single');e.set(qn('w:sz'),'4');e.set(qn('w:color'),'D9D9D9');b.append(e)
            pr.append(b)
            if ri==0:
                s=OxmlElement('w:shd');s.set(qn('w:fill'),'E7EDF4');pr.append(s)
            for p in c.paragraphs:
                p.paragraph_format.space_after=Pt(3);p.paragraph_format.space_before=Pt(3)
                p.paragraph_format.line_spacing=1.05
                for r in p.runs:r.font.size=Pt(9.5);r.bold=ri==0
    return t

para('3.4 面向实例处理的知识表示','Heading 2')
para('3.4.1 任务需求与设计依据','Heading 3')
para('建筑废弃物视觉识别输出类别、置信度和掩膜，而后续处理还需要知道该判断是否被接受、当前实例受到何种处理约束，以及一次操作后发生了什么变化。将这些信息汇总为单帧类别列表，会混淆类别先验、当前判断与动作结果。本文以单目标处理任务为范围，通过四项能力问题（competency questions）确定知识表示的内容：当前有哪些实例；类别为何被接受或暂缓；处理目标受何种规则约束；前后观测如何支持状态更新。')
para('以能力问题约束实体、属性和关系，是本体设计与评价的一种已有方法[13]。本文采用其需求驱动原则建立属性图，而不将字段数量或分层数量作为方法有效性的依据。工程三层图架构将参考知识、观测与来源证据分开[11]；KnowRob 2.0将活动经历与相应感知记录关联[14]。这些工作为知识与观测、过程与证据的分离提供依据；本文的具体三层划分和更新规则由建筑废弃物单目标任务决定。')
table([
['能力问题','必要表示','核验所需证据'],
['Q1 某次观测中有哪些候选，其证据是什么？','Scene、实例及DetectionEvent','场景图像、框/掩膜引用及检测类别'],
['Q2 类别为何被接受或转入复核？','候选/确认关系、VLMReviewEvent','当次响应、采用规则、模型及提示词版本'],
['Q3 已接受实例是否仍需人工确认？','类别默认规则、实例处理边界、人工事件','类别接受与处理权限可分别查询'],
['Q4 指定目标在操作后发生什么变化？','前后Scene、SceneTransitionEvent','目标对应、观测结果、匹配方法及图像引用'],
], '知识表示需求与证据对应',widths=[5.2,5.8,6.4])
para('3.4.2 类别知识与场景观测的分离','Heading 3')
para('图谱由长期类别知识、短期场景记忆和事件日志构成。长期层以WasteCategory表示统一后的10个类别；风险、易碎性、通常抓取先验和默认处理策略为人工定义的工程知识。类别先验提供解释和默认处理边界，其中默认处理策略用于实例处理资格查询；风险或抓取先验不直接等于当前实例的物理测量或抓取成功概率。完整种子及字段见附录C。')
para('短期层区分一次观测与一个对象的当前任务状态。Scene通过scene_id、captured_at和rgb_ref确定观测时点与原始图像；每次重新拍摄创建新Scene。对于场景中的实例，bbox_2d、mask_ref、crop_ref和yolo_confidence描述此次视觉证据；候选类别与确认类别分别由CANDIDATE_OF和CONFIRMED_AS关系表示。recognition_status记录类别是否被系统接受，current_handling_policy记录当前处理边界，两者分别更新。')
para('历史追溯以“场景—检测事件—实例”作为观测单元。每次检测事件独立保存当次置信度、框、掩膜及原始类别，即使对象的当前状态随后更新，历史检测证据仍可按场景读取。本文不把旧Scene所连接的最新实例属性作为旧时刻状态；跨场景物体身份也不由重复出现的帧内编号推定。当前RGB案例采用目检指定目标对应，自动追踪和完整历史状态重建不纳入本轮验证。')
para('这种表示保留了逐场景独立记录证据的要求，同时允许ObjectInstance作为当前任务状态的查询入口。若未来需要逐时刻完整快照，可进一步引入独立观测节点及有来源的对应关系；本研究不以尚未实现的track_id、MATCHED_TO或状态版本号解释已有结果。')
table([
['表示对象','核心内容','字段选择理由'],
['WasteCategory','category_name；类别先验；default_handling_policy','稳定知识复用，避免把默认规则当成本次许可'],
['Scene','scene_id；captured_at；rgb_ref','为每次观测提供独立时间和图像依据'],
['场景内检测证据','DetectionEvent关联Scene与实例；框、掩膜、置信度及PROPOSED类别','保存当时所见，避免最新属性覆盖历史证据'],
['ObjectInstance当前状态','recognition_status；current_handling_policy；task_status','分别表达识别、处理约束和任务进展'],
['动作与变化事件','目标、所属场景、来源、结果及证据；实际动作关联action_id','区分计划、执行反馈和重新观测所得结果'],
], '核心信息及其语义职责',widths=[3.7,7.1,6.6])
para('例如，metal实例获得有效的VLM同类确认后，类别状态可设为accepted；其默认处理策略仍要求人工确认，因此不能仅由类别接受推出动作许可。相反，VLM分歧使实例进入review_required，不自动改写类别，也不等同于发现了一个新类别。图谱保存这些区别，程序根据明确规则完成状态写入和资格判断。')
end.addprevious(figures[0]);para('图3 三层知识表示及事件关联。模式包含扩展接口；本研究重点验证检测、视觉确认和指定目标的场景变化记录。','Caption')
end.addprevious(figures[1]);para('图4 十类长期知识种子。属性为人工工程先验，默认处理策略用于约束实例处理；类别先验不等同于实例测量。','Caption')
end.addprevious(figures[2]);para('补充图S1 Neo4j类别知识查询，展示foam和glass的先验及默认处理边界。','Caption')
para('3.5 视觉确认与事件驱动更新','Heading 2')
para('3.5.1 视觉结果的写入与来源记录','Heading 3')
para('YOLO候选进入图谱后建立原类别假设和DetectionEvent。高置信候选直接采用；中置信候选经有效VLM Top-1同类确认后建立CONFIRMED_AS；分歧、unknown响应或无效响应均进入待复核。该写入规则沿用第3.3节，不额外计算KG属性一致性分数。只有发生实际VLM调用时才创建VLMReviewEvent，记录响应、模型、V1提示词版本、耗时与token。')
para('事件记录把状态与产生该状态的活动及来源相联系。该原则与PROV-DM对实体、活动和责任主体的区分一致[15]，本实现采用项目属性图表达相应联系，不声称完成了PROV标准映射。类别关系用于当前查询，图像及响应记录用于追溯判断依据。')
para('3.5.2 计划 执行与重新观测','Heading 3')
para('一个目标被选中、一次动作被执行以及目标被确认移除，是三个不同事实。PlanningEvent保存下一步目标及动作计划；ExecutionEvent保存真实物理尝试与控制器反馈；SceneTransitionEvent保存重新观测后的目标变化。机器人知识表示研究也将场景、对象、任务和动作加以区分[16]；本文只保留单目标处理所需的语义，不引入动作序列学习或运动技能本体。')
para('当前接口中，规划使任务进入processing，表示任务处理中，不表示机器人已开始运动。真实执行才增加attempt_count；控制器报告成功后仍等待重新观测。动作与事件的标识分别用于关联同一次尝试和标识单条记录。软件接口目前以规划事件ID承载该次action_id，执行事件保留对应action_id；二者是关联约定，不是相同概念。')
para('当前实景验证由人工每次移除一个指定物体，前后均为固定视角RGB图像。该路径记录人工操作背景和SceneTransitionEvent，不创建机器人ExecutionEvent，也不增加机器人尝试次数。对动作前目标掩膜Mᵢ⁰，计算其与动作后候选掩膜Mⱼ¹的最大交并比；最大重叠小于0.30时形成移除方向的视觉候选。目标对应由目检指定，比较不要求前后类别一致。')
equation('zᵢ = I[maxⱼ IoU(Mᵢ⁰, Mⱼ¹) < 0.30]')
para('其中I为条件指示函数，zᵢ＝1仅表示原目标区域缺少足够重叠的后帧检测。漏检同样可能产生这一结果，故事件同时保存匹配方法、前后场景和观测判定。该实验评价指定目标条件下的变化判定，不将低重叠直接等同于真实抓取成功。')
table([
['事件或条件','当前状态更新','保留的判定依据'],
['高置信直通或有效同类确认','类别accepted；建立确认关系','YOLO证据；实际发生的VLM响应'],
['VLM分歧或响应无效','review_required；不自动改类','原类别假设及复核事件'],
['规划选择一个目标','任务processing；尝试次数不变','目标、场景及planned_action'],
['真实物理执行','增加尝试次数；反馈成功仍待重观测','ExecutionEvent及对应action_id'],
['人工移除后的目标变化','按观测结果更新任务；不增加机器人次数','前后Scene、目标对应和变化证据'],
], '关键状态转移与证据边界',widths=[5.1,6.0,6.3])
para('3.5.3 更新约束与验证范围','Heading 3')
equation('Sₜ₊₁ = U(Sₜ, K, eₜ₊₁)')
para('Sₜ为当前实例与任务状态，K为固定的长期类别知识，eₜ₊₁为新事件，U为上述确定性更新规则。每次更新追加事件并改变相关当前状态；本轮实验不改变K。该式定义状态更新接口，不是学习得到的动力学模型。更新遵循三项约束：VLM分歧不自动改类；类别接受不越过处理边界；控制器完成不替代动作后观测。')
para('验证分别考察真实图像变化能否形成可追溯记录，以及给定输入下状态转移是否符合约束。四项能力问题用于组织查询和检查，不作为已完成的形式化完备性证明。完整字段及当前实现范围见附录C，第5.5节分别报告RGB案例和确定性软件回放。')

# Update related work and validation discussion, retaining all visual experiment data.
for p in d.paragraphs:
    if p.text.startswith('工程知识图谱') or (p==ps[19]):
        pass
ps[19].text='图像检测与知识图谱的结合可将视觉观测组织为带时间和对象关系的工程信息，Pfitzner等将连续图像中的检测结果用于施工过程分析[8]。机器人研究则分别组织对象、场景与动作知识[16]，并通过情景记忆关联活动及其感知证据[14]。工程三层图架构[11]和服务机器人中的KG查询[12]提供了知识组织参考。本文关注视觉确认之后的状态表示与单目标重新观测，以需求问题确定最小表示范围，不将完整机器人任务规划能力作为本轮研究对象。'
ps[145].text='知识状态验证分为两部分。E4采用同一实验室固定视角的17组640×480前后帧，其中16组为人工单目标移除，1组为出现方向对照，目标对应及类别参考来自目检诊断。S0采用五类确定性软件场景，各回放10次，覆盖高置信、VLM一致、语义冲突、执行失败和未确认移除。前者检查图像变化与记录，后者检查状态规则；重复回放表示运行一致性，不作为50个独立物理试验。'
ps[178].text='17组真实RGB变化中，最大IoU诊断得到16组预期方向，其中移除15/16、出现1/1。事件将指定目标、前后图像和变化判定联系起来，使当前任务结果具有可查询依据。由于目标对应由目检指定，且缺少保持存在的独立负例，结果限于该条件下的变化判断；它不提供自动移除误报率或抓取成功率。'
ps[182].text='S0五类确定性场景各重复10次，50/50次状态转移符合预设；20次未确认移除的对照回放中假完成为0，10次语义冲突回放中非法执行为0，360条要求的事件关系检查通过。这些结果检验状态约束及记录联系。E4展示实际图像变化可写入知识状态，S0检验给定输入下的规则一致性，两者分别对应表示可用性和软件契约正确性。'
extra=ps[183].insert_paragraph_before('结合第3.4节的能力问题，E4提供Q1和Q4的场景及变化证据，S0提供Q2和Q3相关分支的规则检查；E4图示目标为高置信直通，不能代替真实VLM响应写入的端到端案例。现有证据支持场景、确认状态与事件的关联组织，尚不足以证明该存储方式优于普通状态表，或已提高任务规划效率。')

refanchor=next(p for p in d.paragraphs if p.text.startswith('附录A'))._p
refs=[
'[13] Grüninger M, Fox M S. Methodology for the Design and Evaluation of Ontologies. Workshop on Basic Ontological Issues in Knowledge Sharing, IJCAI-95, 1995. https://www.eil.utoronto.ca/wp-content/uploads/enterprise-modelling/papers/gruninger-ijcai95.pdf',
'[14] Beetz M, Beßler D, Haidu A, et al. KnowRob 2.0 — A 2nd Generation Knowledge Processing Framework for Cognition-enabled Robotic Agents. IEEE International Conference on Robotics and Automation, 2018: 512–519. https://doi.org/10.1109/ICRA.2018.8460964',
'[15] Moreau L, Missier P, eds. PROV-DM: The PROV Data Model. W3C Recommendation, 2013. https://www.w3.org/TR/prov-dm/',
'[16] Miao R, Jia Q, Sun F, et al. Semantic Representation of Robot Manipulation with Knowledge Graph. Entropy, 2023, 25(4): 657. https://doi.org/10.3390/e25040657'
]
for s in refs:para(s,anchor=refanchor)

# Append concise reproducibility schema rather than the old implementation-manual section.
append_anchor=body.find(qn('w:sectPr'))
para('附录C 知识表示字段及实现范围','Heading 1',append_anchor)
para('本附录列出与正文能力问题直接相关的字段。当前属性图将对象最近状态保存在ObjectInstance，将每次观测证据保存在Scene及DetectionEvent；独立观测节点、MATCHED_TO和逐时刻完整快照为后续可选实现，不用于解释现有实验。',anchor=append_anchor)
table([
['对象或记录','字段与关系','取值及范围'],
['类别知识','category_name；risk_level；fragility；graspability_prior；default_handling_policy','10类人工种子；三项先验为low/medium/high；处理策略见下表'],
['Scene','scene_id；captured_at；rgb_ref；NEXT_SCENE','每次重新观测建立新Scene；depth_ref为扩展接口'],
['当次检测','event_id；event_time；IN_SCENE；DETECTED；PROPOSED；置信度及几何引用','每条事件对应当次证据；不以最新实例值替代旧证据'],
['当前类别状态','recognition_status；vlm_consistency；CANDIDATE_OF；CONFIRMED_AS','accepted/review_required/unknown；同类确认不修改原类别'],
['当前处理与任务','current_handling_policy；task_status；attempt_count','策略含自动允许、人工确认、人工复核、禁止；任务pending/processing/completed/failed'],
['VLMReviewEvent','model_name；prompt_version；response_valid；top_1_class；agreement；证据文本；latency_ms；tokens；thresholds','实际调用才写入；论文采用V1；提示词版本与接口schema版本分开'],
['PlanningEvent / ExecutionEvent','目标及场景关系；planned_action；action_id；physical_attempt_started；execution_result','规划选择与实际尝试分离；现有规划事件ID承载动作ID，执行事件引用该ID'],
['SceneTransitionEvent','FROM_SCENE；TO_SCENE；UPDATES；transition_type；observed_outcome；matching_method；change_summary','人工变化与robot_action区分；仅机器人路径关联并验证ExecutionEvent'],
], '核心字段及实现口径',anchor=append_anchor,widths=[3.6,7.3,6.5])
para('表NEW 十类长期知识的人工种子','Caption',append_anchor)
append_anchor.addprevious(seed_xml)
para('深度几何、UnknownCluster和KnowledgeEvolutionEvent保留为扩展接口，不承担当前实验结论。VLM分歧在本文流程中进入待复核，人工明确mark_unknown后进入未知处理；通用图谱接口也可接收显式unknown观测，因此不把人工标记写成所有接口的唯一创建途径。类别先验尚未通过独立材料实验或抓取统计标定。',anchor=append_anchor)
para('场景内观测标识与物理对象身份需分开：前者可由场景与检测事件唯一定位，后者须有可靠对应依据。若后续采用独立观测节点，当前单目标任务中相邻场景的对应应保持一对一，且记录人工或算法来源。无对应证据时保留未关联状态，不由未检测到直接推定物理消失。',anchor=append_anchor)

# Renumber table captions and their in-text references consistently.
mapping={};k=0
for p in d.paragraphs:
    m=re.match(r'^表(\d+|NEW)\s*(.*)',p.text)
    if m:
        k+=1
        if m.group(1)!='NEW':mapping[m.group(1)]=str(k)
        p.text=f'表{k} {m.group(2)}'
        p.paragraph_format.keep_with_next=True
for p in d.paragraphs:
    if p.style.name!='Caption' and re.search(r'表\d+',p.text):
        for r in p.runs:r.text=re.sub(r'表(\d+)',lambda m:'表'+mapping.get(m.group(1),m.group(1)),r.text)
for p in d.paragraphs:
    if p.style.name.startswith('Heading') or p.style.name=='Title':
        for r in p.runs:r.font.color.rgb=RGBColor(0,0,0)
    for r in p.runs:
        if r._element.rPr is None:r._element.get_or_add_rPr()
        fonts=r._element.rPr.rFonts
        if fonts is None:fonts=OxmlElement('w:rFonts');r._element.rPr.insert(0,fonts)
        fonts.set(qn('w:eastAsia'),'宋体')

d.save(OUT)
check=Document(OUT)
assert len(check.inline_shapes)==len(Document(SRC).inline_shapes)
assert hashlib.sha256(SRC.read_bytes()).hexdigest()==before_hash
alltext='\n'.join(p.text for p in check.paragraphs)
for required in ['129/137','68.52%','附录C','[13]','[16]','105/110']:
    assert required in alltext,required
summary={'output':str(OUT),'source_sha256':before_hash,'paragraphs':len(check.paragraphs),'tables':len(check.tables),'images':len(check.inline_shapes),'source_preserved':True,'new_experiments':False}
(ART/'revision_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
(ART/'revised_text.txt').write_text(alltext,encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False))
