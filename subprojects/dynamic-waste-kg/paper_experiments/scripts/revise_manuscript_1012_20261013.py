"""Edit the supplied DOCX using final mineral10 results and actual V1 caches.

Preserves selected original images, native equations and manuscript structure.
V3 data are not relabelled as V1. No dataset/model/runtime changes are made.
"""
from pathlib import Path
from copy import deepcopy
from zipfile import ZipFile
import hashlib
import json
import re

from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/'artifacts/manuscript_1012_audit_20261013'
SOURCE=Path(r'C:\Users\12279\Desktop\小论文1012-知识图谱+视觉感知0929_知识图谱实景插图版.docx')
TARGET=ROOT/'paper_experiments/docs/小论文1012_10类ABC与V1实验统一校核稿_20261013.docx'
e=json.loads((ART/'verified_evidence.json').read_text(encoding='utf-8'))
costs=json.loads((ART/'v1_full_costs.json').read_text(encoding='utf-8'))
abc=json.loads((ROOT/'artifacts/waste10_full_B_supplement_20261013/abc_comparison.json').read_text(encoding='utf-8'))
doc=Document(SOURCE); ps=list(doc.paragraphs);ts=list(doc.tables)
plan=[];changes=[];comment_targets=[];table_number=0

def paragraph(text,style='Normal',bold=False):
    p=doc.add_paragraph(text,style=style)
    if bold:
        for run in p.runs:run.bold=True
    plan.append(p._p)
    return p

def p(index,text=None,style=None,comment=None):
    item=ps[index]
    if text is not None:
        if item.text!=text:changes.append({'paragraph':index,'before':item.text,'after':text})
        item.text=text
    if style:item.style=style
    plan.append(item._p)
    if comment:comment_targets.append((item,comment))
    return item

def table(rows,caption=None,widths=None):
    global table_number
    table_number+=1
    if caption:paragraph(f'表{table_number} {caption}','Caption')
    tab=doc.add_table(rows=len(rows),cols=len(rows[0]));tab.style='Table Grid';tab.alignment=WD_TABLE_ALIGNMENT.CENTER
    tab.autofit=False
    if widths is None:widths=[17.4/len(rows[0])]*len(rows[0])
    for col,width in zip(tab.columns,widths):col.width=Cm(width)
    for i,row in enumerate(rows):
        for j,value in enumerate(row):
            cell=tab.cell(i,j);cell.text=str(value);cell.width=Cm(widths[j]);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            if i==0:
                shading=OxmlElement('w:shd');shading.set(qn('w:fill'),'E5EDF2');cell._tc.get_or_add_tcPr().append(shading)
                for run in cell.paragraphs[0].runs:run.bold=True
        trpr=tab.rows[i]._tr.get_or_add_trPr()
        if i==0:trpr.append(OxmlElement('w:tblHeader'))
        if i>0:trpr.append(OxmlElement('w:cantSplit'))
    plan.append(tab._tbl)
    return tab

def original_table(index,caption):
    rows=[[cell.text for cell in row.cells] for row in ts[index].rows]
    if index==33:
        rows[0][2]='自动接受K / 正确a'
        for row in rows[1:]:row[2]=re.sub(r'(\d+)\s+(\d+)',r'\1 / \2',row[2])
    return table(rows,caption)

def native_math(text):
    para=doc.add_paragraph();para.alignment=WD_ALIGN_PARAGRAPH.CENTER
    math=OxmlElement('m:oMath');run=OxmlElement('m:r');node=OxmlElement('m:t');node.text=text;run.append(node);math.append(run);para._p.append(math);plan.append(para._p)
    return para

def figure(original_id=None,path=None,caption='',width=17.4):
    if path:
        para=doc.add_paragraph();para.add_run().add_picture(str(path),width=Cm(width))
    else:para=ps[original_id]
    para.alignment=WD_ALIGN_PARAGRAPH.CENTER
    plan.append(para._p)
    if caption:paragraph(caption,'Caption')

# Title and abstract; remove drafting placeholders and duplicated introduction.
p(0,'面向建筑废弃物分拣的选择性视觉复核与事件化知识状态方法','Title')
p(2)
p(3)
p(4,'建筑废弃物分拣需要将实例定位、类别不确定性和处理过程组织为可追溯的任务状态。本文构建YOLO11n实例分割、三阈值选择性VLM确认和三层知识图谱流程。公开数据统一为10类，实验室239张标注图用于单域及混合域适配；模型C在公开和实验室test上的Mask mAP50–95分别为68.52%和92.37%，实验室单域模型B分别为26.74%和89.25%。固定C后，验证集形成0.02、0.40和0.80三个工作阈值，V1提示词使VLM在不获知YOLO类别的情况下判断同一标记目标，仅Top-1一致时确认原类别。公开test的400项分层候选中，237项达到离线定位标准；该子集内VLM拦截41/49个YOLO错类，保留129/188个正确项，确认精度为129/137＝94.16%。全部400项中接受207项、正确129项，说明语义确认不能替代定位质量评价。知识图谱区分类别先验、当前实例与追加式事件；17组真实RGB变化图得到16组预期方向判定，50个确定性软件回放符合预设状态转移。结果支持以有限调用获得可信语义确认并维护可审计状态，不将确认精度解释为掩膜质量或真实抓取成功率。',comment='摘要已统一到最新10类A/B/C与实际V1调用，未将V3结果改名或用于本稿。')
p(7)
p(8)
p(20,'建筑与拆除废弃物材质异质、形态不规则，破碎、遮挡和堆叠使自动分拣同时面临目标定位、类别判断与过程状态维护问题。已有机器人系统把视觉检测与废弃物抓取连接起来[1,2]，公开数据和拥挤场景研究进一步揭示实例边界的重要性[3,4]。对于一个具体目标，分类结果还需要与处理规则、复核来源及动作后观测相联系，才能支持下一步任务。')
p(21,'实例分割同时提供类别、位置和对象轮廓，适合作为分拣的定位前端；但类别标签和模型分数不能直接表达处置许可，也不能说明某次操作后的目标是否仍在场景中。仅保留每帧类别列表，会丢失视觉证据与任务状态之间的对应关系。')
p(22,'视觉语言模型具有丰富的语义识别能力，施工领域已将其用于危险识别和信息生成[6,7]。然而，整图多目标识别还要求稳定发现全部对象和输出位置；把VLM接在检测器之后也不会自动修复错误掩膜。本文将定位与语义确认分工，利用YOLO提供实例位置，让VLM对指定目标给出独立类别判断。')
p(24,'模型置信度较高并不保证类别正确，YOLO和VLM也可能形成相同的错误判断。因此，本研究不把两模型一致当作真值，也不任意融合两者分数，而是把一致结果作为自动接受的明确条件，同时保留未确认结果。选择性预测中的风险与覆盖取舍为这一设计提供评价思路[5]。')
p(26,'感知到任务状态的衔接还需要区分稳定的类别处理先验、当前实例判断及其变化依据。工程知识图谱和动态场景图研究强调对观测、知识与时间信息的组织[8,9,11,12]。本文以三层属性图表达这些职责，类别确认由Python规则完成，图谱保存知识、状态及事件证据，不作为另一个视觉分类器。')
p(32,'本文回答三个问题：实验室单域与混合域适配如何影响两域实例分割能力；选择性VLM确认能否拦截YOLO错误并尽量保留正确结果；如何把类别先验、视觉确认和单目标场景变化保存为可查询的知识状态。研究贡献包括同候选的确认能力与调用成本评价、类别假设和处理许可分离的事件化表示，以及真实RGB变化与软件回放相互区分的状态验证。')
p(27,'本文第2节讨论相关研究，第3节描述数据、视觉处理和知识图谱方法，第4节给出实验与阈值开发协议，第5节报告结果与讨论，第6节总结结论。')
p(33)
p(36)
p(37)
p(39,'2.2 YOLO与VLM协同','Heading 2')
p(40)
p(41)
p(42,'施工图像与知识图谱结合的研究将持续观测转为可查询的工程过程信息[8]，动态场景图强调对象与时间状态对后续行动的作用[9]。三层工程知识图谱研究提供了分离知识与工程数据职责的设计参考[11]，服务机器人研究展示了稳定知识与在线场景推理的联系[12]。本文据此区分类别先验、当前二维实例和事件来源；不直接采用这些研究的完整机器人能力，也不由KG视觉属性计算本轮类别融合分数。')

p(43)
p(45,'总体流程由实例发现、选择性语义确认和知识状态更新组成。YOLO先输出框、掩膜、类别假设与分数；三阈值控制保留、复核与直接接受；Python根据合法VLM Top-1是否与YOLO一致确定识别状态，再写入图谱。类别处理先验与识别状态共同约束后续任务，但当前实景验证仅采用RGB人工单目标变化。图1区分视觉裁决、知识存储和状态更新。')
figure(path=ART/'figures/framework_v1.png',caption='图1 选择性视觉确认与三层知识状态框架。类别先验、实例状态及事件证据分别组织；当前真实观测为RGB，深度与机械臂执行是预留接口。')
p(47)
p(48,'公开数据由CODD、本地Instance Segmentation导出包和GlassDebris三个来源构成，共5409张图像。CODD公开发布版提供3129张图像及多边形标注[3,10]；本研究保留转换后有可用实例的2660张。本地InstSeg为2501张，GlassDebris为248张。各来源经过类别映射和统一YOLO多边形格式后合并，实验室239张标注图独立组织。')
table([['来源','train','val','test','合计','本研究类别映射'],['CODD',1874,398,388,2660,'砖/混凝土等矿物→mineral_aggregate；瓷砖、木材、泡沫、石膏板分别映射；来源plastic/管材→hard_plastic。'],['InstSeg',1739,364,398,2501,'aggregate→mineral_aggregate；timber→wood；cardboard→paperboard；hard/soft plastic、metal映射同名类。'],['GlassDebris',161,35,52,248,'Glass→glass；Not Glass不作为训练类别。'],['实验室',167,36,36,239,'相同10类顺序；实际出现9类，无gypsum_board。']], '来源、划分与类别统一',[2.1,1.15,1.15,1.15,1.15,10.7])
p(51,'统一类别为mineral_aggregate、tile、wood、gypsum_board、foam、metal、soft_plastic、hard_plastic、paperboard和glass。mineral_aggregate合并历史concrete、brick及来源中的宽口径aggregate，避免强行从未区分二者的标签恢复细类。unknown只表示系统识别状态，不是YOLO类别。公开数据按InstSeg完整拍摄序列隔离train/val/test，其他来源沿用既有划分；合并后为3774/797/838张。完整标注保留小目标、边缘及细长目标，不按机械臂可抓取性删除GT。',comment='已移除旧11类831张口径，并依据完整10类数据重算各来源划分和类别实例数量。')
names=abc[0]['metrics']['class_names']; counts=e['public_class_raw_counts']
table([['ID','类别','train原始行','val原始行','test原始行','合计']]+[[i,name,counts['train'][str(i)],counts['val'][str(i)],counts['test'][str(i)],sum(counts[s][str(i)] for s in ('train','val','test'))] for i,name in enumerate(names)],'10类公开标注原始实例行数',[.6,5.1,3,2.7,2.8,3.2])
paragraph('表中计数为文件中的原始标注行；Ultralytics原生清理重复行后，公开val/test有效GT分别为20608和17684个。原始val/test为20615和17689行，两种计数不混用。实验室train/val/test为475/92/107个实例。')
p(52)
p(53,'模型A以COCO预训练YOLO11n-seg初始化，在完整公开训练集训练100轮。B和C都以该10类A的best.pt初始化并微调60轮：B只用167张实验室train；C每轮使用167张公开回放图及167张实验室图的3倍重复，共668个条目、334张独立图像。重复采样增加训练暴露次数，不增加独立数据量。')
p(54)
p(55)
table([['模型','初始化','微调/训练数据','轮数','权重选择'],['A','COCO预训练','完整公开train 3774张',100,'公开val训练fitness'],['B','完整10类A','实验室train 167张',60,'实验室val训练fitness'],['C','完整10类A','公开167条＋实验室501条',60,'两域val的Mask mAP50–95性能向量']], 'A/B/C训练与权重选择',[.6,2.6,6.5,1,6.7])
p(57,'B与C均采用AdamW、lr0＝0.0001、lrf＝0.1、640输入、batch＝4、seed＝0，最后10轮关闭mosaic。B完整运行60轮，训练CSV累计336.17秒。两种微调策略的数据量、优化步数及选权重过程不同，因此本研究比较实际域适配策略，不将结果称为严格等计算量的单因素回放消融。',comment='已补入2026-10-13真实训练的10类B及其两域测试；未使用旧11类B替代。')
p(59,'A与B的best.pt由各自训练val选择；C在完整公开val与实验室val的Mask mAP50–95二维向量上复评checkpoint，最终best.pt同时支配本次扫描的其他C候选。测试集不参与权重选择。后续语义实验固定C，权重SHA-256为76511f0d…faddd79，输入640、YOLO NMS IoU＝0.70、max_det＝300。')
p(75)
figure(path=ART/'figures/routing_v1.png',caption='图2 V1实验对应的三阈值路由。没有类别例外，不依据GT或尺寸预先筛选目标；GT只在离线评价时使用。')
p(73,'对于第i个实例，YOLO输出Dᵢ＝(Bᵢ,Mᵢ,cᵢʸ,Cᵢ)，分别为边界框、掩膜、Top-1类别及置信度。Cᵢ是模型分数，不是校准后的正确概率。本稿的V1定量实验采用原YOLO NMS，没有额外的类别无关掩膜NMS。')
p(82,'三个阈值承担不同职责：Tₚ＝0.02为候选保留下限；Tᵣ＝0.40为VLM复核下限；Tₐ＝0.80为YOLO直接接受下限。Cᵢ＜Tₚ时不输出；Tₚ≤Cᵢ＜Tᵣ时保留为review_required，不调用VLM；Tᵣ≤Cᵢ＜Tₐ时调用VLM；Cᵢ≥Tₐ时直接接受原YOLO类别。低置信不等于背景，Tᵣ也不证明定位成功；它是验证集开发的调用边界。')
p(85,'VLM接收洋红色标记目标的原图和外扩裁剪图各一张。裁剪在框的每侧按宽/高的30%扩边，未触边时约为原框1.6倍宽、1.6倍高；裁剪来自原RGB，不是掩膜外背景清零。原图负责定位对应，裁剪提供局部细节，仍可能包含邻物。模型看不到YOLO类别、分数或GT，仅接收完整10类描述。V1输出top_1_class、top_2_class、decision、evidence_for_top_1和evidence_against_top_1；程序只依据合法Top-1是否与YOLO一致确认，decision、Top-2和证据字段均不参与接受条件。',comment='采用实际V1五字段请求和缓存。decision保留在响应中供审计，但不作为接受条件；未将V1请求改写为V3。')
native_math('Aᵢ = I(响应合法 ∧ cᵢⱽ = cᵢʸ)')
native_math('Zᵢ = I[Cᵢ ≥ Tₐ ∨ (Tᵣ ≤ Cᵢ < Tₐ ∧ Aᵢ = 1)]')
p(88,'I为指示函数，条件成立取1；Aᵢ表示中置信同类确认，Zᵢ表示最终自动接受。不一致、unknown或调用/解析失败均进入review_required，不自动改类或修掩膜。Aᵢ＝0不表示YOLO已被证明错误；两模型一致也不等于真值。类别参考约束语义词表，证据说明用于溯源，不将VLM自报概率或文本理由直接转成一致性分数。完整V1提示词见附录A。')

# KG: retain detailed design while matching actual schema and evidence.
p(257)
p(258)
p(259,'3.4.1 长期类别知识','Heading 3')
p(260,'长期层以10个WasteCategory节点保存稳定类别知识，category_name为业务标识。risk_level、fragility、graspability_prior及default_handling_policy均为人工定义的工程先验，不是RGB测得的物理属性或抓取成功概率。当前类别级VLM策略均为threshold_based，本轮不设置玻璃、石膏板强制调用例外。图4和表中的取值直接对应实际知识种子。')
table([['字段','允许值或类型','作用与来源'],['category_name','10类类别标识','唯一业务引用，连接候选和确认关系。'],['risk_level / fragility / graspability_prior','low / medium / high','人工规则种子；分别表达风险、易碎性和通常抓取先验。'],['vlm_review_policy','threshold_based / always','schema允许两值，本研究10类均采用threshold_based。'],['default_handling_policy','auto_allowed / human_confirmation_required','人工默认处理边界，不等于当前实例获准执行。'],['visual_prototype / visual_conflicts','五字段支持/冲突集合','为历史属性实验保留，当前Top-1确认不读取。']], '长期节点字段及当前用途',[4.3,5.6,7.5])
policies=[['mineral_aggregate','medium','low','low','human_confirmation_required'],['tile','medium','high','medium','human_confirmation_required'],['wood','low','low','medium','auto_allowed'],['gypsum_board','medium','high','low','human_confirmation_required'],['foam','low','low','medium','human_confirmation_required'],['metal','medium','low','medium','human_confirmation_required'],['soft_plastic','low','low','medium','human_confirmation_required'],['hard_plastic','low','low','medium','auto_allowed'],['paperboard','low','medium','medium','auto_allowed'],['glass','high','high','low','human_confirmation_required']]
table([['类别','风险','易碎性','抓取先验','默认处理策略']]+policies,'实际10类人工知识种子',[4.3,1.3,1.7,1.9,8.2])
paragraph('先验来源在schema说明和版本化种子中记录，当前业务节点没有provenance属性；本研究不声称这些取值由独立材料实验或抓取统计标定。规划优先级、失败恢复计划和动作顺序不写成类别属性。')
p(266,'3.4.2 短期场景记忆','Heading 3')
p(267)
p(271,'Scene表示一次观测快照，保存scene_id、captured_at、rgb_ref与depth_ref。每次重新观测创建新Scene，原场景保留；相邻场景通过NEXT_SCENE关联。当前实景实验仅RGB，depth_ref不代表已采集深度。')
table([['字段','当前语义'],['scene_id','场景唯一业务标识'],['captured_at','场景采集时间'],['rgb_ref','原图证据引用'],['depth_ref','预留深度引用；本RGB实景实验未采集']], 'Scene节点字段',[4.5,12.9])
p(273,'场景快照与实例当前状态分开存储。ObjectInstance字段表示最近状态，检测与复核历史保存在事件中；本实现没有独立的scene_version、state_version或permission_status节点字段。历史分析应读取相应Scene与Event，不能把当前实例值当成旧场景状态。',comment='已纠正未实现的版本、审批和跨场景关系字段；保留真实节点、接口与事件职责，不修改代码来迁就论文。')
native_math('Sceneₜ ≠ Sceneₜ₊₁；Sceneₜ —NEXT_SCENE→ Sceneₜ₊₁')
p(275,'场景实例及处理状态','Heading 3')
p(276,'ObjectInstance承载某一个具体候选的当前证据和状态。识别状态与处理许可必须分开：类别被接受，不代表机器人已经获得操作许可。表中六组字段对应实际节点schema。')
table([['属性组','实际字段','语义'],['身份','instance_id','稳定业务ID；帧内det_001不是跨场景物理身份。'],['YOLO证据','yolo_confidence, bbox_2d, mask_ref, crop_ref','类别假设与确认通过关系表达；保留图像和几何证据引用。'],['识别状态','recognition_status, vlm_consistency','accepted / review_required / unknown；agree / disagree / unknown / invalid / not_checked。candidate为候选概念，不是此节点的持久枚举。'],['几何接口','center_xyz_camera, depth_valid_ratio, observed_extent_3d, occlusion_state','为深度接入保留；本RGB实验不以默认值冒充实测3D信息。'],['处理边界','current_handling_policy','auto_allowed / human_confirmation_required / human_review_required / robot_forbidden。'],['任务状态','task_status, attempt_count','pending / processing / completed / failed；仅真实物理执行开始才增加尝试次数。']], 'ObjectInstance实际字段与职责',[2.2,6.8,8.4])
p(279,'类别不直接作为ObjectInstance的持久属性。CANDIDATE_OF表达当前YOLO类别假设，CONFIRMED_AS表达当前采用规则接受的类别。检测历史通过DetectionEvent的PROPOSED关系及原始证据保留，不能把确认关系解释为材料真值已测得。')
p(280,'ObjectInstance —CANDIDATE_OF→ WasteCategory：当前YOLO的Top-1假设。')
p(281,'ObjectInstance —CONFIRMED_AS→ WasteCategory：直接接受、同类确认或人工确认后的系统类别状态。')
p(285,'跨场景物理身份与帧内编号','Heading 3')
p(286,'不同图像都可能出现det_001，因此帧内编号不能识别同一物体。上游显式提供stable_track_id或有效空间匹配时，接口才可关联已有实例；没有可靠身份信息则创建新实例。当前RGB变化实验使用目检指定的目标对应，不声称完成了自动物体跟踪。')
p(287,'当前业务图不导出MATCHED_TO关系或track_id属性。跨场景过程通过Scene、NEXT_SCENE及SceneTransitionEvent记录；ObjectInstance保存最近一次观测值，原检测信息保留在DetectionEvent中。对帧未检测到目标只提供变化证据，不自动证明抓取成功。')
p(290,'当高置信直通或合法VLM Top-1同类时，程序建立CONFIRMED_AS并将recognition_status设为accepted；分歧或失败只保留候选关系并设为review_required。人工可以另行确认已有类，但本轮VLM不会提出并写入新类别。')
p(292,'KG保存知识与状态，Python规则负责判定和写入。任务规划先做硬资格过滤，再选择一个下一步动作；处理优先级不作为KG节点属性。')
p(293,'未知样本与受控知识扩展','Heading 3')
p(294,'VLM的unknown响应和待复核状态不自动创建UnknownSample。只有明确的HumanReviewEvent.mark_unknown才将实例记为unknown、禁止机器人处理并形成未知样本记录。UnknownCluster是schema支持的聚合节点，本文没有运行自动聚类或完成新类别晋升实验。')
original_table(14,'未知记忆schema及扩展接口')
p(296,'受控扩展路径为：UnknownSample积累→可选UnknownCluster→人工类别定义与数据审核→必要训练和独立验证→KnowledgeEvolutionEvent→长期类别更新。')
p(297,'这一路径规定知识演化的写入条件；单次YOLO、VLM或聚类判断不能直接新增长期类别。')
p(300,'ObjectInstance通过RECORDED_AS连接UnknownSample，UnknownSample可通过MEMBER_OF连接UnknownCluster。')
p(302,'本研究检验已知类别确认和单目标状态更新，未知类聚合、新类训练及长期知识演化不作为已完成的效果实验。')
p(313,'3.4.3 动作与事件日志','Heading 3')
p(314,'事件层采用追加式记录：新状态通过新事件表达，不覆盖已有证据。八类事件覆盖检测、VLM复核、深度更新、人工决定、规划、物理执行、场景转移和知识演化。定义八类事件不等于每个案例实际发生八类流程；实景案例只写入确实发生的事件。')
table([['公共字段','说明'],['event_id','事件唯一业务标识'],['event_type','八类事件之一'],['event_time','事件发生时间'],['event_source','schema规定的来源模块']], '事件公共字段',[4.5,12.9])
table([['事件','固定来源','主要专属字段','本研究边界'],['DetectionEvent','yolo_detector','yolo_confidence, bbox_2d, mask_ref, crop_ref','实景感知'],['VLMReviewEvent','vlm_service','model_name, prompt_version, response_valid, top_1_class, top_2_class, agreement, reason, latency_ms, input_tokens, output_tokens, thresholds','只有实际调用时创建；V1原始decision归档，不作为接受条件。'],['DepthUpdateEvent','depth_processor','center_xyz_camera, depth_valid_ratio, observed_extent_3d, occlusion_state','预留，实景RGB未测'],['HumanReviewEvent','human_reviewer','review_action, reason','confirm_existing / mark_unknown / approve_robot / forbid_robot / discard_detection'],['PlanningEvent','task_planner','planned_action, reason','记录唯一一步计划，不增加物理尝试数。'],['ExecutionEvent','robot_controller','action_id, physical_attempt_started, execution_result, failure_reason','真实执行预留；软件回放不冒充真机事件。'],['SceneTransitionEvent','scene_comparator','transition_type, observed_outcome, matching_method, change_summary','RGB人工变化记录及软件状态验证'],['KnowledgeEvolutionEvent','knowledge_updater','evolution_action, reason','受控扩展接口，未验证新类晋升效果']], '八类事件及证据职责',[3.4,2.6,6.2,5.2])
p(321,'VLMReviewEvent保存实际模型与提示词版本、Top-1/Top-2、可见证据、响应有效性、采用规则、阈值、时延和token记录。V1原始JSON另行归档。审计时可从Scene经ObjectInstance及类别关系读取当前识别状态，再沿事件读取其图像、模型响应和人工决定。文本证据并不自动等于经独立验证的推理正确性。')
p(327,'例如，一个metal候选在中置信区获得同类Top-1确认后，其识别状态可为accepted；metal默认处理策略仍要求人工确认，因此该实例不能直接进入物理执行。若两模型分歧，它保留metal假设并进入review_required。这个例子说明类别确认与操作许可的分离，不是某次实际机械臂执行结果。')
p(330,'事件写入与状态转移','Heading 3')
table([['事件','必要前提','状态或关系变化'],['DetectionEvent','新Scene及C≥Tp的10类候选','建立实例、CANDIDATE_OF及检测证据；vlm_consistency=not_checked。'],['VLMReviewEvent','Tr≤C<Ta且调用已发生','同类→accepted＋CONFIRMED_AS；分歧/unknown/失败→review_required；不改类。'],['HumanReviewEvent','收到明确人工决定','按五类人工操作更新识别或处理边界；mark_unknown才创建未知样本。'],['DepthUpdateEvent','实际有效深度证据','更新几何及NEAR；本RGB实验不触发。'],['PlanningEvent','最新Scene及硬资格过滤完成','只记录一步计划；选中实例设processing，不增加attempt_count。'],['ExecutionEvent','真实动作已开始且action_id通过门控','attempt_count增加；控制器成功仍为processing，失败为failed。'],['SceneTransitionEvent','前后Scene及指定目标变化证据','removed→completed；机器人目标仍在→failed；uncertain→保持processing；人工移除不增加尝试数。'],['KnowledgeEvolutionEvent','人工、样本、必要训练及独立验证','记录未知知识变化；只有受控promote_new_category可增加长期类别。']], '事件触发与状态更新规则',[3.7,5.2,8.5])
p(332,'关系模式与语义约束','Heading 3')
p(333,'关系采用明确的Source–Relation–Target模式，不在关系边上重复保存时间、分数或原因，相关证据进入事件属性。表中的单目标约定区分类别确认与任务执行；关系模式不等同于已执行的操作或数据库完整性实验。')
table([['Source','Relation','Target','语义'],['Scene','CONTAINS','ObjectInstance','观测场景包含实例'],['ObjectInstance','CANDIDATE_OF','WasteCategory','当前YOLO假设'],['ObjectInstance','CONFIRMED_AS','WasteCategory','当前系统确认类别'],['ObjectInstance','NEAR','ObjectInstance','空间关系接口；RGB实景未由深度测得'],['ObjectInstance','RECORDED_AS','UnknownSample','人工未知记录'],['UnknownSample','MEMBER_OF','UnknownCluster','可选未知聚合'],['Event','IN_SCENE','Scene','事件场景'],['DetectionEvent','DETECTED / PROPOSED','ObjectInstance / WasteCategory','实例与原类别证据'],['VLMReviewEvent','REVIEWS / CHECKS_AGAINST','ObjectInstance / WasteCategory','复核实例及原类别假设'],['HumanReviewEvent','REVIEWS / CONFIRMS','复核目标 / WasteCategory','人工决定及类别确认'],['DepthUpdateEvent','UPDATES','ObjectInstance','几何更新接口'],['PlanningEvent','SELECTS','ObjectInstance','选中的唯一目标'],['ExecutionEvent','EXECUTES_ON','ObjectInstance','真实物理尝试目标'],['SceneTransitionEvent','FROM_SCENE / TO_SCENE','Scene','前后场景'],['SceneTransitionEvent','UPDATES / VALIDATES','ObjectInstance / ExecutionEvent','状态回写；机器人路径关联执行'],['Scene','NEXT_SCENE','Scene','观测顺序'],['KnowledgeEvolutionEvent','UPDATES / CREATES','未知记忆 / WasteCategory','受控知识演化']], '实现中的核心关系模式',[3.6,4.2,4.6,5])
p(336,'图谱价值体现在类别知识与当前实例分离、识别和操作边界可查询，以及过程证据可追溯。本文分别报告视觉确认、真实RGB变化和软件状态回放，不把图数据库的使用本身归因为识别精度或物理操作安全提高。')
figure(original_id=338,caption='图3 三层知识图谱模式。长期层保存10类类别先验，短期层保存场景和实例，事件层追加真实发生的过程证据。')
figure(original_id=340,caption='图4 十类长期知识种子。风险、易碎性、抓取先验与默认处理边界均为人工规则；允许自动候选不等于真实抓取成功。')
figure(original_id=342,caption='补充图S1 Neo4j长期类别查询实景，展示foam与glass的实际种子属性。')
p(344)
p(345)
p(346)
p(347,'对于动作前目检指定的目标掩膜Mᵢ⁰，计算其与动作后全部候选Mⱼ¹的最大IoU。最大值小于τₘ＝0.30时，形成移除方向的视觉候选判定；比较不要求前后类别一致。固定视角下的漏检、遮挡和掩膜漂移也可能产生低重叠，因此这一判定不构成抓取成功的充分条件。出现方向对照反向指定目标进行比较。')
native_math('zᵢ = I[maxⱼ IoU(Mᵢ⁰, Mⱼ¹) < 0.30]')
p(349)
p(350,'标准前端性能使用Ultralytics的Box/Mask P、R和AP评价。语义确认则先固定同一候选池，进行类别无关、最大基数、一对一掩膜配对；Lᵢ＝1表示Mask IoU≥0.50，Yᵢ＝1表示已匹配且YOLO类别正确。该诊断使用320尺度栅格掩膜，不等同于官方mAP评价。GT只用于离线计分，不作为在线筛选依据。')
p(112)
p(113)
original_table(4,'确认能力的四格计数')
p(116);p(117);p(118)
p(119)
p(120,'主要指标为接受精度、正确保留率、错误拦截率及自动覆盖率；四者共同描述接受结果的可靠性和拒绝代价。只在L＝1集合上计算时，错误拦截指错类拦截；完整候选集合中还包含未匹配预测。调用失败和unknown也计入未接受，不能从总体分母删除。')
p(121)
p(122,'同输出量增量ΔT(K)用于检验额外筛选信息，是辅助对照，不是新识别或纠正的物体数。确认模式的正确自动输出上限仍为原YOLO正确总数a＋c。最理想的确认器保留所有正确候选、拒绝全部错误候选，此时接受精度、正确保留和错误拦截均为100%，覆盖率为(a＋c)/N。')

p(371)
p(372)
p(373,'A/B/C分别在相同公开test 838张、17684个有效GT和实验室test 36张、107个GT上评价；类别顺序、数据入口、640输入、batch＝4及软件版本一致。B本次补训练与测试，A/C采用既有正式结果。')
p(374)
paragraph('训练与评价不预先排除尺寸小、触边或细长实例。语义实验固定完整标注C；样本选择不使用人工类别修订、GT正误或VLM答案。运行规则没有玻璃、石膏板例外，也没有GT掩膜质量门控。')
p(387)
p(388)
paragraph('阈值开发基于公开val 797张和实验室val 36张。Tₚ在全验证集扫描中确定；Tₐ/Tᵣ由历史V1分层样本的定位有效条件统计形成。95%是采用的开发目标，不是总体保证；现有记录不证明所有准则在查看数据前已严格预注册。以下保留阈值形成过程，同时给出配对口径校核。')
paragraph('4.2.1 候选下限Tₚ','Heading 3')
p(438,'以conf＝0.01为参照，公开val允许定位召回最多损失1个百分点；20608个有效GT对应向下取整206个目标。实验室92个GT对应预算0，不允许额外少匹配。每个扫描点重新配对剩余候选，分母固定为完整GT数。这个容忍预算是公开的开发设定，不是由曲线形状证明的唯一最优值。')
original_table(25,'验证集Tₚ扫描与个数预算')
native_math('Tₚ = max{t : Mpublic(0.01) − Mpublic(t) ≤ 206，Mlab(t) ≥ Mlab(0.01)}')
paragraph('M表示类别无关IoU50的一对一匹配GT数。Tₚ＝0.02少匹配139个公开GT、减少4821个候选；0.03少匹配220个，超过206个预算。实验室两点均匹配90/92个GT，因此在已测网格中取0.02。被排除的候选不全是背景，也可能包括少量可匹配目标。')
p(445,'4.2.2 直接接受下限Tₐ','Heading 3')
p(446)
p(447,'在历史原冻结开发键中，保留700项内的402个定位有效候选，置信度覆盖0.30≤C＜0.90。P_high(t)为该条件子集中C≥t时YOLO类别正确数/候选数；从测试网格选取首次达到95%开发目标的点。')
original_table(27,'Tₐ的历史条件开发计数')
p(449,'0.80对应163/171＝95.32%，故形成Tₐ＝0.80。这里没有覆盖C≥0.90或定位失败项；公开val全集固定Tp配对下，C≥0.80为12836/13905＝92.31%。不能把条件95.32%写成所有高置信输出的精度。提高Tₐ还会增加调用并可能拒绝正确高置信项。')
p(450,'4.2.3 VLM复核下限Tᵣ','Heading 3')
p(451)
p(452,'本研究采用顺序选择：先固定Tₐ＝0.80，再比较Tᵣ。P_agree为相应定位有效条件子集中，同类确认正确数/同类确认数。表中的第一列数量是分析子集，不是实际HTTP请求总数。')
trrows=[[cell.text for cell in row.cells] for row in ts[28].rows];trrows[0][1]='定位有效分析项'
table(trrows,'Tᵣ的历史条件开发计数')
p(454,'原冻结键在0.40下得到103/108＝95.37%，0.30为116/124＝93.55%，因此取0.40。结果并不随下限单调提高，不能称0.40为稳定或唯一拐点。随后统一到C≥Tp＝0.02的完整配对池，原199个中置信定位项校核为203项，确认计数变为105/110＝95.45%；提示词、实际响应和工作点不变。',comment='199/103/108保留为历史选值证据；203/105/110为统一Tp后的计分，二者已标注清楚，不再混算。')
figure(original_id=455,caption='图5 三阈值开发证据。候选下限基于两域GT匹配预算；Tₐ、Tᵣ与组合图来自历史V1条件样本。图中199等为定位有效分析项，不是HTTP请求总数；曲线不证明完整候选总体具有95%精度或唯一最优拐点。')
paragraph('本稿固定Tₚ/Tᵣ/Tₐ＝0.02/0.40/0.80作为可复现工作点。尺寸、边缘距离及细长例外只在历史预试验中比较，没有参与本工作点的前置筛选。GT定位标记用于解释确认器在何种实例上有效，不把它画成在线调用条件。')
p(493,'4.3 候选抽样与语义对照','Heading 2')
table([['验证置信层','总体候选','抽样候选','R1','R2']]+[[r['stratum'],r['population_candidates'],100,'全部确认','待复核' if r['stratum']=='0.30-0.40' else ('YOLO直通' if r['stratum'] in ('0.80-0.85','0.85-0.90') else 'VLM确认')] for r in e['strata']], 'V1验证抽样及策略',[4.2,2.7,2.7,3.8,4])
p(494,'V1验证面板由七个置信层各100项组成，共700个候选，来自327张图像；按层内固定SHA-256排序选择，不先筛掉小目标或定位失败项。来源为InstSeg 655项、CODD 37项和GlassDebris 8项。一个图像可贡献多个候选，未进行重复代理簇排重，700项不是700个独立场景。最终缓存693项满足V1响应校验。')
paragraph('R1对700项都作同类确认，R2在相同面板中只复核0.40≤C＜0.80的400项，高置信200项直接接受，低置信100项待复核。对共同0.40≤C＜0.90的600项另作对照，分离高置信直通的效果。策略调用数和缓存子集成本是反事实路由统计，不能写成本次又发出了相同数量的HTTP请求。')
p(495,'公开test在工作点冻结后，从838张图内的4108个中置信候选抽取四层各100项，共400项、247张图像。四层总体分别为845、860、971和1432项。抽样不使用GT、类别正误、尺寸或来源；GT配对在每图C≥0.02的全候选池内固定，再分析抽样结果。')
paragraph('原始样本率用于同候选机制比较；自然总体估计使用层内总体数/样本数的扩展因子，属于抽样估计，不是用多个指标加权选择阈值。分层候选bootstrap只反映该抽样诊断的不确定性，不能消除同图与连续帧相关性。700项也不能由简单独立二项近似直接证明对总体或每个类别都充分。')
p(496)
p(497,'真实RGB诊断使用同一实验室固定视角下17组640×480前后帧，16组为人工单目标移除，1组为出现方向对照。目标对应和类别参考来自目检诊断，未形成独立完整GT；它检验已知目标条件下的变化判定。S0另设五类确定性软件输入各10个episode，覆盖高置信、VLM一致、语义冲突、执行失败及未确认移除，不含真实VLM请求或机械臂运动。')

p(498)
p(499)
resultrows=[['测试域','模型','Mask P/%','Mask R/%','mAP50/%','mAP50–95/%']]
for domain in ('public','lab'):
    for name in ('A','B','C'):
        m=next(r['metrics'] for r in abc if r['domain']==domain and r['model']==name)['overall']['mask']
        resultrows.append(['公开838张' if domain=='public' else '实验室36张',name]+[f'{m[k]*100:.2f}' for k in ('precision','recall','map50','map50_95')])
table(resultrows,'完整10类A/B/C同域测试',[3.5,.7,3.1,3.1,3.1,3.9])
p(502,'B相对A在实验室Mask mAP50–95提高58.60个百分点，在公开域下降44.06个百分点，表现出明显的目标域适配和源域遗忘。C相对B在公开域提高41.77个百分点、实验室提高3.12个百分点；相对A，公开域只下降2.29个百分点、实验室提高61.72个百分点。当前C在两域总体上优于B，支持选择其作为稳定前端，但不代表所有类别都优于B，也不能把整个差值归因于等预算条件下单一回放因素。')
paragraph('实验室test没有石膏板，mAP平均9个有GT类别，公开test平均10类。B/C网络结构未改变，这些结果证明实际适配策略的表现，不是模块创新；单种子和同一实验室划分也不证明新场景普遍泛化。')
p(503)
original_table(35,'历史11类整图开发对照的输出与匹配计数')
p(506,'十张历史开发图为CODD五张、InstSeg五张，按诊断需要选择，不是正式公开test总体的概率样本。表中历史YOLO使用conf＝0.05与类别无关Box IoU≥0.50匹配；图6只显示conf＝0.25以上掩膜。Qwen字段兼容只修解析，不改变框和类别。YOLO找到更多目标，兼容Qwen输出精度152/261＝58.24%则高于低阈值YOLO的288/639＝45.07%；该诊断不支持所有指标全面占优，Box匹配也不是Mask mAP。')
p(507,'图6保留逐实例审核后选定的S07/S08三方法对照。上排为历史YOLO的掩膜与类别，中排为整图Qwen框，下排沿用YOLO几何并标记语义确认或待复核。两图采用旧11类体系，仅展示定位与确认职责，不与当前10类正式指标合并。')
original_table(36,'图6历史开发图的逐实例核查')
p(510,ps[510].text.replace('表6', '该逐实例核查表'))
figure(original_id=512,caption='图6 历史11类开发图的YOLO、整图Qwen与YOLO＋Qwen同图对照。S07类别冲突进入待复核，S08同类保留原掩膜；该图不是当前10类定量消融。')
p(515,'5.3 V1验证同候选确认与调用取舍','Heading 2')
full=e['all700']
rows=[['策略','目标复核数','接受K','正确a','错误b','接受精度/%','覆盖率/%']]
for name,key,calls in [('纯YOLO全部接受','yolo',0),('R1全调用确认','R1',700),('R2三阈值','R2',400)]:
    m=full[key];rows.append([name,calls,m['k'],m['a'],m['b'],f"{100*m['a']/m['k']:.2f}",f"{100*m['k']/m['n']:.2f}"])
table(rows,'V1验证700项完整面板结果',[4.2,2.2,1.5,1.5,1.5,3.2,3.3])
p(516,'固定Tp配对后，700项中408项定位有效、351项定位且YOLO类别正确。R2确认或直通412项，其中269项正确；它保留269/351＝76.64%的原正确项，拦截206/349＝59.03%的原错误项。R1与R2的同输出量YOLO正确数分别为270和266，辅助增量为−10和＋3；不能由此声称显著总体性能提升。')
table([['V1中置信候选','N','正确接受a','错误接受b','正确项拒绝c','错误项拦截d','精度a/(a+b)'],['全部候选',400,105,107,61,127,'105/212＝49.53%'],['离线定位有效',203,105,5,61,32,'105/110＝95.45%']], 'VLM分支完整与条件口径',[3.1,1.2,2.25,2.25,2.25,2.25,4.1])
paragraph('203＝45＋40＋51＋67，来自四个中置信抽样层的GT配对；不是人工先筛选的VLM输入。定位有效时，YOLO正确166/203＝81.77%，VLM拦截32/37＝86.49%的错类，保留105/166＝63.25%的正确项，确认覆盖110/203＝54.19%。95.45%说明接受子集更纯，但仍拒绝61个正确候选；全部400项中的49.53%不能被这个条件比例替代。')
p(522,'在共同600项上，R1全部复核并接受379项，其中247项正确、132项错误；R2复核400项并接受412项，其中269项正确、143项错误。高置信直通节省200/600＝33.33%的复核，多保留22个正确项，也多接受11个错误项。三阈值的作用是可靠性、覆盖和调用预算的取舍，不是无代价改进。')
figure(path=ART/'figures/v1_confirmation_counts.png',caption='图7 V1复核的条件四格计数。两图分别为val 203项与test 237项定位有效候选；绿色为正确保留或错误拦截，浅橙为错误接受或正确拒绝。条件集合只用于离线评价。')
p(524,'5.4 V1公开test确认能力与总体边界','Heading 2')
p(525)
table([['公开test候选状态','VLM确认','不确认','合计'],['定位且YOLO正确',129,59,188],['定位有效但错类',8,41,49],['未匹配GT',70,93,163],['合计',207,193,400]], 'V1测试400项原始计数',[8.4,3,3,3])
paragraph('237＝35＋55＋66＋81，是400项抽样中的离线定位有效子集。该子集内错类拦截41/49＝83.67%，正确保留129/188＝68.62%，确认覆盖137/237＝57.81%。在同一237项中，置信度排序选择137项正确119项，VLM确认正确129项；辅助差值10项不表示VLM改正10个类别，更不表示新增掩膜或目标。')
original_table(38,'V1分层测试样本扩展到自然候选总体的估计')
p(528,'四层每个样本分别代表8.45、8.60、9.71和14.32项自然候选。按这些因子扩展，正确确认数1453.77、定位有效确认数1540.54、全部确认数2201.05，故条件精度1453.77/1540.54＝94.37%，全部确认精度1453.77/2201.05＝66.05%。这些小数是样本估计，不是实际逐个复核的物体数。加入高置信直通，固定配对总体精度估计90.50%，同输出量YOLO为89.97%。增量95%区间−64.81至＋219.32跨0，且候选bootstrap未消除帧间相关性，不能称显著总体增益。',comment='保留V1真实test原始与扩展统计，明确94.16%、94.37%、62.32%、66.05%、90.50%的不同分母及估计性质。')
paragraph('5.4.1 响应时间与token成本','Heading 3')
costrows=[['统计范围','目标请求记录','有usage','平均/中位/P95秒','输入/输出token','记录总token']]
for key,title in [('all700','V1 val全700项'),('medium400','V1 val R2中置信400项')]:
    c=costs[key];costrows.append([title,c['records'],c['usage_records'],f"{c['mean']:.2f}/{c['median']:.2f}/{c['p95']:.2f}",f"{c['input_tokens']}/{c['output_tokens']}",c['total_tokens']])
costrows.append(['V1 test抽样400项',400,399,'3.95/3.93/5.09','631752/59910',691662])
table(costrows,'V1实际响应缓存的成本统计',[3.5,1.8,1.6,3.7,3.8,3])
paragraph('验证表按每个目标的最终缓存响应计时，未将重试归档重新累加。R2子集的累计请求墙钟时间为2003.01秒、R1全700项为3521.35秒，前者记录token 668078、后者1180072；相对全700项，目标复核数少42.86%，记录token少43.39%。这是策略缓存子集的资源比较，不是并发端到端完成时间；缺失usage不能解释为零计费。测试平均token为691662/399＝1733.49/有usage请求。')
paragraph('测试自然候选中复核区间占4108/27461＝14.96%，这一比例是策略所需调用率；实际只抽样400项调用。不能写成4108项或全部test均已完成云端复核。YOLO模型C公开test的预处理、推理、后处理分别为0.772、3.719、1.456毫秒/图；batch＝4的三项合计约5.95毫秒，不是整套视觉—VLM—任务系统周期。')
p(539)
p(540,'17组人工单目标变化图中，直接最大IoU诊断得到16/17组预期方向，其中移除15/16、出现1/1。目标对应为事后目检指定，缺少目标保持存在的独立负例，不能由此估计自动移除误报率或抓取成功率。系统保留指定目标的重叠与事件证据，不以全图检测数恰好减少1作为完成条件。')
figure(original_id=541,caption='图8 E4指定目标的RGB重观测与事件记录。模型C高置信直通，目标经人工移除，未调用VLM，物理执行次数为0。')
p(543)
p(544)
p(545,'图9展示已保存的E4知识快照，长期类别、当前实例及检测/场景转移事件可在同一视图查询。界面是证据组织展示，不作为额外的模型准确率或机器人能力实验。')
figure(original_id=546,caption='图9 E4知识图谱原型界面。目标高置信直通，vlm_consistency＝not_checked、attempt_count＝0；显示类别、处理边界、状态及证据来源。')
p(548)
p(549)
p(550,'完整序列隔离避免了已知InstSeg连续帧跨划分，但不等于严格物体身份隔离。公开来源存在小目标与GT缺漏争议，实验室样本来自有限环境；这些条件限制了跨新场景推断。历史test在本次整理前已多次查看，本稿保留最初冻结V1结果作为协议证据，不以这些结果重新优化阈值。深度、真实动作反馈及未见场景应分别验证，不用RGB变化或mock结果替代。')
p(551)
p(552,'本文构建了建筑废弃物实例分割、选择性语义确认及事件化知识状态流程。实验室单域B提高目标域能力却显著损失公开域能力；混合适配C在公开和实验室test上分别获得68.52%与92.37%的Mask mAP50–95，形成更适合后续感知的两域表现。固定三阈值使VLM仅确认中置信YOLO目标；V1公开test定位有效子集内错类拦截83.67%、正确保留68.62%、确认精度94.16%，表明接受结果更可信，同时存在正确输出损失。完整候选与条件结果的差异说明语义一致不能代替有效定位。三层KG区分类别先验、当前实例和事件来源，真实RGB变化与软件回放分别检验状态记录及规则执行。当前证据支持可审计的选择性确认与状态组织，不支持整体分割性能或真实抓取成功率提高的结论。')
p(553)
for i in range(554,566):
    text=ps[i].text
    if i==564:text=text.replace('Mehlstäubl B','Mehlstäubl J')
    p(i,text)

p(566,'附录A 实测V1提示词与输出接口','Heading 1')
p(567,'以下文本逐字取自V1验证manifest；test请求沿用同一系统与用户提示词。该提示词要求五字段，其中decision仅保留在原始响应供审计，接受规则仍为合法Top-1与YOLO一致。每目标输入标记原图及扩边裁剪图各一张。')
paragraph('System prompt','Heading 2')
p(568,e['v1_system'])
paragraph('User prompt','Heading 2')
p(570,e['v1_user'])
p(571)
original_table(39,'V1类别参考的中文释义')
p(573,'接口示例（非实验响应）：{"top_1_class":"wood","top_2_class":"paperboard","decision":"ambiguous","evidence_for_top_1":["visible linear grain"],"evidence_against_top_1":[]}。该示例说明即使decision为ambiguous，程序仍不使用它决定接受；最终采用仅依赖合法Top-1是否同类。')
paragraph('附录B 历史开发网格与条件成本','Heading 1')
paragraph('本附录保留阈值形成时的原开发键，199和370等数量是离线定位条件子集，不是全量输入或实际新请求数。它不与统一Tp后的203项主结果混算。')
gridrows=[[cell.text for cell in row.cells] for row in ts[29].rows]
gridrows[0][2]='中置信分析项'
for row in gridrows[1:]:row[5]=re.sub(r'(\d+)\s+(\d+)',r'\1 / \2',row[5])
table([['Tr','Ta','分析项','接受K/正确a','接受精度','正确保留','ΔT(K)']]+[[r[0],r[1],r[2],r[5],r[6],r[7],r[8]] for r in gridrows[1:]], '原冻结开发键的代表性组合',[1.0,1.0,2.2,4.1,3.1,3.1,2.9])
original_table(33,'原370项定位有效开发子集的条件成本')
paragraph('370＝199个中置信分析项＋171个高置信分析项；选择性策略确认103个正确中置信项并直通163个正确高置信项，合计266/279＝95.34%。全量VLM确认原370项得到244/253＝96.44%，但少保留22个正确结果。该对照仅解释原条件子集内的取舍，不将199写成V1验证实际总调用。')
figure(original_id=485,caption='补充图S2 原370项定位有效开发子集的精度覆盖与条件成本。主文全候选成本另按真实V1缓存计算，二者不混算。')

# Reassemble the original package, retaining its referenced image/math parts.
body=doc.element.body
sect=deepcopy(body.sectPr)
for node in list(body):body.remove(node)
for node in plan:
    copy=deepcopy(node)
    # Remove pasted section breaks; use one coherent original portrait baseline.
    for s in list(copy.iter(qn('w:sectPr'))):s.getparent().remove(s)
    body.append(copy)
body.append(sect)
for section in doc.sections:
    section.page_width=Cm(21.59);section.page_height=Cm(27.94)
    section.left_margin=Cm(2.05);section.right_margin=Cm(2.05)
    section.top_margin=Cm(1.8);section.bottom_margin=Cm(1.8)
for name,size in [('Normal',11),('Title',17),('Heading 1',14),('Heading 2',12.5),('Heading 3',11.5),('Caption',9.5)]:
    style=doc.styles[name];style.font.name='宋体';style.font.size=Pt(size);style.font.color.rgb=RGBColor(0,0,0)
    style.element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'),'宋体')
    style.paragraph_format.space_after=Pt(5);style.paragraph_format.line_spacing=1.2
    if name.startswith('Heading'):style.paragraph_format.keep_with_next=True
for para in doc.paragraphs:
    para.paragraph_format.page_break_before=False
    para.paragraph_format.widow_control=True
    if re.match(r'^表\s*\d+',para.text):para.paragraph_format.keep_with_next=True
    if para._p.xpath('.//w:drawing'):
        para.paragraph_format.line_spacing=1;para.paragraph_format.keep_with_next=True
        for shape in para._p.xpath('.//wp:extent'):
            oldw=int(shape.get('cx'));oldh=int(shape.get('cy'));maxw=int(Cm(17.4));maxh=int(Cm(17.0))
            factor=min(1,maxw/oldw,maxh/oldh)
            if factor<1:
                shape.set('cx',str(round(oldw*factor)));shape.set('cy',str(round(oldh*factor)))
                for transform in para._p.xpath('.//a:xfrm/a:ext'):
                    transform.set('cx',str(round(oldw*factor)));transform.set('cy',str(round(oldh*factor)))
    for run in para.runs:
        run.font.highlight_color=None
        if para.style.name.startswith('Heading') or para.style.name=='Title':run.font.color.rgb=RGBColor(0,0,0)
# Pasted draft formatting must not impose extra page breaks or highlights.
for mark in list(doc.element.xpath('.//w:highlight')):
    mark.getparent().remove(mark)
for mark in list(doc.element.xpath('.//w:strike | .//w:dstrike')):
    mark.getparent().remove(mark)
for br in list(doc.element.xpath('.//w:br[@w:type="page"]')):
    br.getparent().remove(br)
for style in doc.styles:
    if hasattr(style,'font'):style.font.strike=False;style.font.double_strike=False
    if style.type==1:style.paragraph_format.page_break_before=False
for tab in doc.tables:
    for row in tab.rows:
        for cell in row.cells:
            properties=cell._tc.get_or_add_tcPr();margins=OxmlElement('w:tcMar')
            for side in ('top','left','bottom','right'):
                edge=OxmlElement('w:'+side);edge.set(qn('w:w'),'70');edge.set(qn('w:type'),'dxa');margins.append(edge)
            properties.append(margins)
            borders=OxmlElement('w:tcBorders')
            for side in ('top','left','bottom','right','insideH','insideV'):
                border=OxmlElement('w:'+side);border.set(qn('w:val'),'single');border.set(qn('w:sz'),'4');border.set(qn('w:color'),'D9D9D9');borders.append(border)
            properties.append(borders)
            for para in cell.paragraphs:
                para.paragraph_format.space_after=Pt(2);para.paragraph_format.space_before=Pt(2);para.paragraph_format.line_spacing=1.05
                for run in para.runs:run.font.size=Pt(9.5);run.font.name='宋体';run.font.color.rgb=RGBColor(0,0,0);run.font.highlight_color=None
    for para in tab.rows[0].cells[0].paragraphs:para.paragraph_format.keep_with_next=False
    if len(tab.rows)<=5:
        for row_index,row in enumerate(tab.rows):
            for cell in row.cells:
                for para in cell.paragraphs:
                    para.paragraph_format.keep_with_next=row_index<len(tab.rows)-1

# Native audit comments at key edited claims, avoiding visible manuscript callouts.
for old,text in comment_targets:
    found=next((item for item in doc.paragraphs if item.text==old.text),None)
    if found and found.runs:doc.add_comment(found.runs[0],text,author='实验校核',initials='QA')
for index,para in enumerate(doc.paragraphs):
    for math in para._p.xpath('.//m:oMath'):
        for item in math.iter(qn('m:t')):
            if item.text:item.text=re.sub(r'\s*\(1[3456789]\)|\s*\(20\)','',item.text)

used={node.get(qn('r:embed')) for node in doc.element.xpath('.//a:blip')}
for rid,rel in list(doc.part.rels.items()):
    if rel.reltype.endswith('/image') and rid not in used:doc.part.drop_rel(rid)
TARGET.parent.mkdir(parents=True,exist_ok=True)
doc.save(TARGET)
(ART/'paragraph_changes.json').write_text(json.dumps(changes,ensure_ascii=False,indent=2),encoding='utf-8')
review=Document(TARGET)
text='\n'.join(p.text for p in review.paragraphs)+'\n'+'\n'.join(c.text for t in review.tables for row in t.rows for c in row.cells)
assert 'V3' not in text
assert not re.search(r'597\s*张|316/404|76\.79%',text)
assert '26.74' in text and '89.25' in text and 'decision' in text
assert '105/110' in text and '129/137' in text
assert hashlib.sha256(SOURCE.read_bytes()).hexdigest()=='288ef75bac5d11ece6a939c062d6fb4ef1137ba7f6b57579494771fd22b0abdb'
summary=dict(target=str(TARGET),paragraphs=len(review.paragraphs),tables=len(review.tables),images=len(review.inline_shapes),
             native_equations=len(review.element.xpath('.//m:oMath')),edited_paragraphs=len(changes),source_preserved=True)
(ART/'document_revision_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False,indent=2))
