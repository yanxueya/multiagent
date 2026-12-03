"""Revise the user-restructured manuscript against frozen experimental evidence."""
from pathlib import Path
from copy import deepcopy
import hashlib,json,re,statistics
from docx import Document
from docx.shared import Pt,Cm,RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/'artifacts/aei1023_full_audit'
SRC=Path(r'C:\Users\12279\Desktop\AEI1023正文.docx')
DEST=ROOT/'paper_experiments/docs/AEI1023正文_逻辑参数与证据校核修订稿_20261024.docx'
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
load=lambda p:json.loads(Path(p).read_text(encoding='utf8'))
source_hash=sha(SRC)
d=Document(SRC); P=list(d.paragraphs); T=list(d.tables)
changes=[]
def change(i,text):
    old=P[i].text
    P[i].text=text
    changes.append({'source_paragraph':i,'before':old,'after':text})
def remove(i):
    p=P[i]._p
    if p.getparent() is not None:p.getparent().remove(p)
def after(p,text='',style='Normal'):
    node=OxmlElement('w:p');p._p.addnext(node)
    new=Paragraph(node,p._parent);new.style=style;new.text=text
    return new
def equation(p,text):
    node=OxmlElement('w:p');p._p.addnext(node);n=Paragraph(node,p._parent)
    n.alignment=WD_ALIGN_PARAGRAPH.CENTER
    math=OxmlElement('m:oMathPara');o=OxmlElement('m:oMath');r=OxmlElement('m:r');t=OxmlElement('m:t');t.text=text
    r.append(t);o.append(r);math.append(o);node.append(math)
    return n
def candidate_equation(p):
    n=after(p);n.alignment=WD_ALIGN_PARAGRAPH.CENTER
    outer=OxmlElement('m:oMathPara');math=OxmlElement('m:oMath');outer.append(math);n._p.append(outer)
    def run(value,normal=False):
        r=OxmlElement('m:r')
        if normal:
            pr=OxmlElement('m:rPr');pr.append(OxmlElement('m:nor'));r.append(pr)
        t=OxmlElement('m:t');t.text=value;r.append(t);return r
    def sub(base,index):
        s=OxmlElement('m:sSub');e=OxmlElement('m:e');e.append(run(base));b=OxmlElement('m:sub');b.append(run(index,True));s.extend([e,b]);return s
    ss=OxmlElement('m:sSubSup');e=OxmlElement('m:e');e.append(run('T'));lo=OxmlElement('m:sub');lo.append(run('p'));hi=OxmlElement('m:sup');hi.append(run('*'));ss.extend([e,lo,hi]);math.append(ss)
    math.append(run(' = max',True));math.append(run('{t : '));math.append(sub('L','public'));math.append(run('(t) ≤ 206,  '));math.append(sub('L','lab'));math.append(run('(t) = 0}'))
    return n
def table_after(p,headers,rows,widths):
    tb=d.add_table(rows=1,cols=len(headers));tb.autofit=False
    for c,s in zip(tb.rows[0].cells,headers):c.text=s
    for row in rows:
        for c,s in zip(tb.add_row().cells,row):c.text=str(s)
    for row in tb.rows:
        for c,w in zip(row.cells,widths):c.width=Cm(w)
    p._p.addnext(tb._tbl)
    return tb

# Argument, contribution and evidence boundaries. Preserve the author's chapter sequence.
change(0,'面向建筑废弃物分拣的选择性视觉复核与可追溯知识维护')
change(1,'Selective Visual Verification and Traceable Knowledge Maintenance for Construction Waste Sorting')
change(3,'建筑废弃物分拣需要将视觉预测转化为可采用、可更新和可追溯的实例知识。本文提出选择性视觉复核与事件驱动知识维护方法：固定YOLO实例分割前端，以三阈值路由决定低分暂缓、目标级视觉语言模型（VLM）同类确认和高分直接接受；采用结果绑定当次观测，类别先验、当前实例状态和历史事件分离保存。700项验证集候选用于工作点开发，400项测试集候选用于冻结规则检验，另在60张固定图像上开展五方案比较。统一Box评价下，关闭VLM的0.40阈值对照与完整方案的输出精度分别为88.17%和95.07%，正确识别召回分别为84.32%和80.61%。固定原候选Mask配对后，VLM额外暂缓77项错误及37项正确预测，表明其收益是有代价的错误筛选。测试集400项的完整接受精度为122/194=62.89%，其中237项定位有效子集为122/130=93.85%。同一700项开发面板上的选择性路由较逐目标全量复核减少42.86%的调用。三组受控事件序列、17组RGB变化案例和83项软件测试支持确认撤销、状态更新与来源追溯。结果揭示了选择性确认的作用及其定位瓶颈，并提供了将视觉采用结果转化为任务知识的可审计实现。')
change(6,'Construction waste sorting requires visual predictions to become usable, updatable, and traceable object knowledge. This study develops selective visual verification with event-driven knowledge maintenance. A frozen YOLO instance-segmentation front end supplies candidates. Three thresholds route them to deferral, target-level vision–language model (VLM) confirmation, or direct acceptance. Accepted hypotheses are linked to their observations, while category priors, current object states, and historical events are stored separately. Operating points are developed on 700 validation candidates and assessed on 400 test candidates; five configurations are also compared on 60 fixed images. Under a common box-based evaluation, a confidence-only control at 0.40 and the selective system achieve output precisions of 88.17% and 95.07%, with correct-instance recalls of 84.32% and 80.61%. Fixed mask-based candidate attribution shows that VLM confirmation additionally defers 77 erroneous and 37 correct predictions, demonstrating error screening at a coverage cost. On the 400 test candidates, acceptance precision is 122/194 (62.89%); within the 237 offline localization-valid candidates, it is 122/130 (93.85%). Selective routing requires 42.86% fewer requests than exhaustive target verification on the same 700-candidate development panel. Three controlled event sequences, 17 RGB-change cases, and 83 software tests support confirmation revocation, state updating, and provenance retrieval. The results identify the contribution and localization limitations of selective confirmation and provide an auditable implementation for connecting visual acceptance to task knowledge.')
change(14,'本文通过三个视觉实验分别分析工作点开发、测试集检验和同图方案比较，再以知识状态实验检验视觉结果的记录与更新。700项开发样本与其中400项复核子集共用来源，不计作独立重复；60张同图实验与400项测试面板实际重叠13张图像，分别用于方案级比较和候选级分析。知识实验使用RGB前后观测、受控事件序列及软件约束测试，评价状态规则和证据查询。')
change(15,'本文的贡献包括：（1）建立保持原YOLO类别、分数与掩膜不变的选择性确认机制，以相同候选上的纯阈值对照和等正确保留对照分离低分筛选与VLM确认的作用；（2）在开发、测试和同图比较中明确完整候选与定位有效子集的评价边界，同时量化错误拦截、正确暂缓及调用资源；（3）以当次检测和复核事件绑定当前类别接受状态，使新证据触发旧确认撤销，并保留处理约束和判断来源。第3节定义方法，第4节规定实验协议，第5节报告结果。')
change(24,'本文限定VLM的职责为同一目标的类别确认。模型观察标记原图和外扩裁剪图，输出Top-1及短证据；程序决定接受或暂缓，不改写类别或几何。因此，评价同时记录正确接受、错误接受、正确暂缓和错误暂缓，调用失败也保留在分母中。证据文本用于复查模型回答与可见目标是否对应，不被当作模型内部推理的忠实证明。')
change(28,'开发工作点的条件精度、等额分层样本的经验精度与自然候选总体表现应分别报告。本文利用700项验证集候选选择工作点并开展路由消融，以测试集400项分层复核候选检验冻结规则，另设60张图像比较完整输出。分层面板的计数不作自然总体外推；95%的开发目标是经验接受精度要求，不是总体精度下界。')
change(31,'机器人知识表示提供了动态信息组织的参考。动态场景图连接场所、对象、主体及空间关系[17]；KnowRob 2.0关联活动经历与感知记录[18]；操作语义知识图谱区分场景、对象和任务[19]；服务机器人研究利用大语言模型与知识图谱支持意图预测及解释[20]。本文借鉴其语义分离和来源关联原则，聚焦已指定实例身份下的类别确认更新与任务状态查询。')
change(34,'上述研究分别提供了废弃物感知与操作、工程视觉语言理解、选择性接受和动态知识表示的方法基础。本文关注其交界处的两个问题：语义确认在固定实例候选上筛除了哪些错误、损失了哪些正确结果；确认结果进入知识状态后，如何在后续冲突和场景变化中保持当前事实与历史依据的关联。前者通过候选级对照检验，后者通过状态转换与来源查询检验。')
change(35,'两环节通过实例身份、当次观测和复核事件连接。视觉实验评价采用判断的可靠性及资源代价；知识实验评价判断的记录、撤销和追溯。为控制归因，视觉对照固定候选及匹配键，知识对照则让当前记录模型和事件模型执行相同的状态规则，比较两者保留和可查询的信息。')
change(38,'总体流程为“感知—选择性确认—知识记录—新观测更新”（图1）。YOLO提出带几何信息的类别假设；路由程序将不确定候选提交VLM，依据同类回答决定是否采用原假设；知识写入器把采用结果、当次图像和复核来源关联到实例。后续观测产生新的检测证据时，先处理旧确认的有效性，再更新当前事实。类别确认回答“是否采用这次识别”，知识状态则进一步回答“依据来自何处、当前仍否有效、后续处理受到什么约束”。')
change(44,'Ultralytics predict的conf为预测输出入口，results.boxes.conf为实际返回实例的类别分数Cᵢ，iou为NMS重叠抑制参数。本文先以t₀=0.01缓存后NMS预测，再按Cᵢ截断得到候选池并扫描Tₚ；后续对照共享该缓存。部署入口可设置为Tₚ，但缓存截断不被报告为重新运行推理。实现中的前置conf采用严格大于，故恰等于入口的数值边界按实际返回集合处理。图2给出候选生成机制。')
change(47,'3.2 三阈值路由与目标级同类确认')
change(48,'设0≤Tₚ<Tᵣ<Tₐ≤1。Tₚ控制候选保留与定位召回的取舍，Tᵣ为启动目标级VLM复核的下限，Tₐ为不经VLM直接接受的下限。三者功能不同：Tₚ由验证集定位覆盖预算确定，Tᵣ与Tₐ由同一开发面板上的确认表现联合确定，具体选择准则见4.2.1。对已返回候选，定义自动接受状态Uᵢ：')
change(53,'VLM输入为洋红色轮廓标记目标的整图，以及以该目标框为中心、向四周各外扩原框宽高30%的未标记RGB裁剪图；图像边界处截断外扩区域。整图提供目标位置，局部图保留目标细节与邻近上下文，不把其他目标从原图中伪造性移除。输入不提供YOLO类别、分数或GT，只提供统一10类及固定视觉参考描述。运行接口为top_1_class、top_2_class、evidence_for_top_1和evidence_against_top_1；合法响应仅以Top-1同类与否决定Aᵢ。Top-2和证据用于审计，不计算分差或融合置信度。当前运行不增加尺寸、边缘或掩膜质量门控；“定位有效”仅为事后GT诊断条件。')
change(61,'长期层以WasteCategory表示统一10类。risk_level、fragility、graspability_prior和default_handling_policy分别表示风险、易碎性、通常抓取先验与默认处理策略，由人工给定的工程种子提供。它们用于解释处理边界和资格查询，不作为RGB测得的物理参数，也不直接决定目标可达或抓取成功。表2—3给出字段及当前完整种子；附录B说明标识和证据引用。')
change(63,'这里的类别属性只描述通常情形。auto_allowed表示在当前软件协议下可继续进行任务资格检查，human_confirmation_required表示应由人工确认处理边界；两者均不能替代机器人本体的安全校验。固定视觉描述由提示词提供，当前纯VLM确认路径不读取KG材料属性进行二次分类评分。')
change(74,P[74].text.rstrip('；;')+'。')
change(81,P[81].text.rstrip('。')+'。')
change(93,'RGB变化诊断针对固定相机视角下已指定的单目标身份。将动作前选定目标与动作后全部YOLO候选比较，采用掩膜优先的IoU几何匹配并计算最大重叠；本轮脚本以该值小于0.30作为“未找到对应候选”的观测判据，前后目标对应由案例整理给出。该0.30是场景变化演示的固定匹配阈值，不属于三阈值视觉路由，也不从该小样本证明其最优性。仅未检测到目标仍可能来自漏检，因此事件必须同时保存图像、对应方法和观测结果。')
change(94,'本轮17组RGB案例的预期变化和目标对应来自事后图像目检及案例整理，尚无独立人工金标准；故以“指定目标变化符合数”报告，用于展示知识更新流程。后续接入机械臂时，ExecutionEvent应记录真实控制器反馈，SceneTransitionEvent记录重观测证据；两种证据仍须区分。')
change(100,'实例身份、当次检测与事件来源共同限定更新对象，使当前确认可以撤销，历史依据仍可追溯。第4.3节规定RGB案例和受控序列设计，第5.5节报告结果；附录B补充标识与证据清单。')
change(104,'本文采用属性图显式组织类别、场景、实例与事件之间的查询路径。其可检验收益是依据能否完整保留和当前状态能否遵守更新契约；数据库速度及规划效率不在本轮比较范围内。')
change(115,'700项是同一批开发候选，Val400是其中子集；Test400表示[0.40,0.80)四层等额抽样的复核面板。60张同图实验使用最终输出的Box匹配；候选级确认分析使用预先固定的Mask匹配。样本选择不使用GT，但离线正确性评价使用GT。三项视觉实验的样本、作用和相互重叠见附录B，指标分母统一在4.4节定义。')
change(118,'公开数据来自CODD、本地Instance Segmentation导出数据（下称InstSeg）和GlassDebris，分别保留2660、2501和248张图，共5409张；另有239张实验室标注图。公开训练/验证/测试为3774/797/838张，实验室为167/36/36张。InstSeg按完整拍摄序列隔离划分，其余来源沿用冻结划分。公开val/test有效GT为20608/17684，实验室val/test为92/107。本轮完整标注10类版本不删除内部小目标、边缘截断目标或细长目标；类别合并保留多边形坐标、顶点和原行序。')
after(P[118],'类别映射统一为mineral_aggregate、tile、wood、gypsum_board、foam、metal、soft_plastic、hard_plastic、paperboard和glass。原concrete、brick及InstSeg宽口径aggregate合并为mineral_aggregate，不把aggregate反向猜测成砖或混凝土；CODD原plastic按本地核验映射为hard_plastic，其余按已冻结同义类映射。unknown由运行逻辑产生，不是训练类别。CODD的发布出处见[3,15]；InstSeg与GlassDebris在本文中表示冻结的本地导出集合，不在缺少完整版本来源证据时与其他论文数据集直接等同。')
change(122,'A/B按各自验证集的训练fitness选权重；C另比较每5轮checkpoint及best/last在两域验证集的Mask mAP50–95。最终best.pt对应第56轮（文件epoch55），公开/实验室验证值分别为0.6237/0.9199，在两项指标上均不低于其余受测C checkpoint，因此无需加权总分。语义实验统一冻结该C及类别顺序，输入640、NMS IoU=0.70、max_det=300、rect=False、half=False。API记录的模型名为qwen3.8-max，temperature=0、enable_thinking=False，目标/整图输出上限为1536/16384 token。测试数据不参与训练；本稿固定0.02/0.40/0.80分析，不利用测试结果再次选阈值。接口见附录A，权重及缓存摘要见附录B。')
change(124,'4.2.1 实验一 候选入口与复核区间开发')
change(125,'在公开与实验室全部验证图像上，以固定的低入口t₀=0.01预测缓存扫描Tₚ∈{0.01,0.02,0.03,0.04,0.05}。记G_d为域d的全部有效GT数，M_d(t)为入口t下与预测掩膜一对一匹配的GT数，L_d(t)=M_d(0.01)−M_d(t)为较低入口新增丢失的匹配数。公开预算为⌊0.01×G_public⌋=⌊0.01×20608⌋=206个GT，实验室新增损失预算为0。在已测网格中选择仍满足两个预算的最大入口，以压缩冗余候选。1%是开发时设定的容许损失，并非数据推导的物理常数；其分母为全部GT，不是已匹配GT。')
candidate_equation(P[125])
change(126,'复核区间使用公开验证集的一批700项候选开发。由C≥0.02缓存中提取[0.30,0.90)候选，分为[0.30,0.40)、[0.40,0.50)、[0.50,0.60)、[0.60,0.70)、[0.70,0.80)、[0.80,0.85)和[0.85,0.90)七层，每层按固定种子与“图像名＋候选序号”的SHA-256排序取前100项，涉及327张图。0.30只是本次探索网格的下界，不能由YOLO常用conf=0.25推出。抽样单位为候选，不限制每图仅一项，也不按大小、边缘、类别、GT或人工可辨性筛选；七层原候选量与纳入比例见附录B。')
change(127,'先对完整C≥0.02候选池进行类别无关的一对一Mask—GT配对，冻结后再提取700项；Mask IoU≥0.50记为定位有效。对同一批定位有效候选，扫描Tₐ∈{0.70,0.80,0.85,0.90}、Tᵣ∈{0.30,0.40,0.50,0.60,0.70,0.80}且Tᵣ<Tₐ。高分分支条件精度P_H为该分支原类别正确数/该分支候选数；复核分支条件精度P_V为该区间同类确认中的正确数/同类确认数。两分支均非空且两项点估计均达到95%时记为可行组合。可行集合内先取较小Tₐ，再取较小Tᵣ：前者让达到开发要求的高分候选尽早直通，后者扩大可复核范围。此为有限网格上的优先级选择，不是加权评分或总体最优性证明。')
n=after(P[127],'高分分支的样本实际只覆盖Tₐ≤C<0.90，不能凭该700项声称已经检验全部C≥Tₐ。Tₐ=0.90在此面板无高分样本，不能评价；Tᵣ<0.30也未被测试。95%仅用于定位有效子集的开发点估计，不为运行时新增掩膜门控。随后在同一700项及原响应上比较R0全采用、R1全量目标复核与R2三阈值路由，用于解释开发工作点的取舍。')
change(128,'4.2.2 实验二 冻结同类确认规则的测试集检验')
change(129,'Val400直接取自700项开发面板的[0.40,0.80)四层，每层100项。Test400来自公开测试集同样四层的845、854、1024和1385项候选，每层以另一固定种子作SHA-256排序取100项，涉及247张图；该名单来自既有测试归档，本稿未另采新测试集。两组均不按尺寸或定位成败预筛，按既定Top-1同类规则分析。类别描述一致，但开发响应复用早期请求缓存，测试及同图实验使用附录A精简接口；不能把差异完全归因于数据域，也不称为逐字相同提示词的跨域受控实验。原请求差异及缓存规则见附录B。')
change(133,'实验三固定60张图像及其1052个GT。预设CODD、InstSeg、GlassDebris和实验室的图像名额为22、23、3和12张，按来源内固定哈希排序取样，不查看预测、GT正确性或VLM结果。该规模用于同图方案与资源比较，不是统计功效计算得到的总体代表样本。比较表11五种配置：由于整图VLM只给出框和类别，各方案在最终输出上独立进行类别无关的一对一Box—GT匹配，以Box IoU≥0.50判定位，再核对类别。被暂缓候选不计最终输出，但损失的正确GT会反映在召回中。')
change(135,'M0、M1、M2、M4均来自同一低入口后NMS缓存，分别进行C≥0.25、C≥0.02、C≥0.40及三阈值接受筛选；M0表示常用工作点，不冒称是另一轮独立conf=0.25推理。M3用单次原图请求识别目标、输出规范化边界框及类别，提示词见附录A。M2与M4保持框、掩膜、类别及分数不变，唯一变化是中置信候选是否通过同类确认，因而该对照用于分离VLM的筛选增量。')
change(139,'知识实验检验相同视觉判据如何形成可更新和可回查的当前事实。设置三组受控事件序列，每组4个Scene、8个检查点，共24处：木材—金属冲突、软硬塑料冲突、瓷砖—骨料及无效响应。各序列依次输入初始候选、同类确认、新观测、冲突或无效复核、重观测、重新确认及后续任务变化。固定实例身份，明确标记模拟复核输入，不调用API，也不将这些事件计入视觉准确率。另使用17组固定视角RGB变化案例演示指定目标状态写入，并引用83项相关软件约束测试结果。')
change(140,'在每个检查点比较A与B。A以单值字段保存当前类别、当前确认、识别状态、任务状态、最新Scene及来源，执行正确的同一状态规则；B除当前状态外，还保存事件及关系，并校验关系端点、确认唯一性、事件完整性和迟到响应。先核对两者当前状态是否相同，再查询“最初何时确认、为何撤销、由什么证据重新确认”。A未保存历史不计作状态错误。RGB案例包含16组人工移除和1组目标出现，预期变化及对应由事后目检整理，不是独立人工标注的变化基准；报告其诊断符合数，不计算真机成功率。')
change(144,'视觉前端使用Ultralytics 8.4.66的实例分割评价，报告Mask Precision、Recall、mAP50和mAP50–95。mAP50使用Mask IoU=0.50；mAP50–95为0.50—0.95、步长0.05的十个IoU阈值上的平均AP。标准报告中的Precision/Recall来自该评价器的F1工作点，不等于本文三阈值的接受精度或正确保留率。实验室test没有gypsum_board实例，其平均AP对应实际存在的类别；因此两域均值用于各域内比较，不把高低差额全部解释为模型改进。')
change(146,'对固定YOLO候选，在完整低入口池建立类别无关的一对一Mask—GT匹配，再提取分析样本，保证切换接受规则不改变每项的正确性。Mask IoU≥0.50且原YOLO类别与匹配GT一致记为正确（yᵢ=1）；没有有效匹配或匹配后错类记为错误（yᵢ=0）。700项和测试面板沿用稳定遍历、按IoU优先增广的最大匹配数算法；60张同图固定候选使用最大匹配数优先、总IoU次优的分配算法。两种配对实现均不使用预测类别配对，但不保证同一歧义图像下对应完全相同，故各集合只在自身冻结键内比较。')
change(149,'P_acc为接受数a+b中的正确比例；R_keep为原正确数a+c中被保留的比例，不是对全部GT的检测Recall；R_int为原错误数b+d中被暂缓的比例；C_acc为N项候选中的接受覆盖。错误接受风险R_acc=b/(a+b)=1−P_acc。分母为零时不定义。定位有效条件指标重新在该子集内计数a、b、c、d，不能将完整候选的分子与子集分母混用。风险—覆盖曲线按原YOLO分数依次扩展接受前缀；VLM曲线只在同类确认集合内按同一分数排序，没有另造VLM置信度。')
change(151,'60张图像的各方案以最终输出独立重新配对，使用类别无关Box IoU≥0.50、最大匹配数优先且总IoU次优的分配规则。设D为输出数、M为定位匹配数、T为其中类别正确数、G为全部GT数。因整图VLM没有可比实例掩膜，使用统一Box指标：')
change(154,'（4）API资源与响应时间。')
change(155,'报告请求数、合法响应数、可用usage数、输入/输出及总token、单次请求时间的中位数和95百分位数（P95），以及请求时间之和。P95是时延分布分位数，不是95%置信区间。失败仍计请求及已记录耗时；缺失usage不作零token。开发缓存按每项最终保存的请求统计，排除另存重试归档，因而不是总账单。YOLO本地计时排除模型载入和预热，包含图像读取、predict及结果转换，另报于API时间。')
remove(157);remove(162)
change(160,'知识状态指标包括24个受控检查点的当前状态一致数、三条序列的历史依据可回查数、关系端点及软件契约通过数，以及17组RGB案例的指定变化符合数。RGB案例缺少独立对应金标准和足够的保持存在负例，故不计算通用变化检测Precision/Recall。软件测试数和关系组合数是覆盖范围，不是统计独立试验次数。')
change(173,'模型B的实验室适配伴随公开域性能下降；混入公开回放的C在实验室Mask mAP50–95为92.37%，公开域为68.52%，明显高于B的26.74%，同时较A的70.81%仍有下降。由此选择C作为后续固定前端，体现两域适配的取舍。该比较使用单个随机种子，且B/C每轮数据暴露与选权重条件不同，不能将全部差值归因为一个独立网络模块。')
change(177,'以0.01为参照，公开val可匹配19272个GT，实验室为90个。Tₚ=0.02时公开匹配19133个，新增损失19272−19133=139个，小于206个预算；实验室仍为90个。再提高到0.03时公开损失超出预算，因此0.02是已测网格中满足两域预算的最大入口。该依据控制的是定位覆盖损失，不要求低分候选本身具有高类别精度；Tₚ与Tᵣ、Tₐ的评价目标不同。')
change(180,'700项中有408项达到固定Mask匹配，其中原类别正确351项。按4.2.1的组合规则，Tₐ=0.70的高分分支为221/239=92.47%，不达开发目标；Tₐ=0.80为164/172=95.35%，是可评价上界中首先达标者。固定Tₐ=0.80后，Tᵣ=0.30为118/126=93.65%，Tᵣ=0.40为105/110=95.45%，因而得到(0.02,0.40,0.80)。直通与复核两分支共接受164+105=269项正确、8+5=13项错误，组合条件精度269/282=95.39%、正确保留269/351=76.64%。实际调用仍为400项，其中197项没有有效Mask匹配。')
change(181,'图4所见0.40处上升来自区间构成变化：将下限由0.30升到0.40，移出的16项定位有效且同类确认中有13项正确、3项错误；再升至0.50，移出的25项确认全部正确，故条件精度反降。0.40是离散样本上的首次达标及局部峰值，不能称为连续曲线的显著拐点。若105项正确中一项改判，精度成为104/110=94.55%，说明95%点估计对少量样本敏感，不构成接受精度下限保证。')
change(183,'图4 同一700项开发面板上的阈值组合解释。高分直通精度使用Tₐ≤C<0.90的定位有效候选；同类确认精度使用Tᵣ≤C<Tₐ内获得确认的定位有效候选。95%虚线为开发目标；嵌套区间的正确/错误构成解释0.40处局部峰值。组合面板以408项定位有效候选为共同分母，展示直通、确认和暂缓去向，不代表实际调用前做了GT筛选。')
change(188,'5.2 选择性确认的开发消融与测试检验')
change(189,'表15在同一700项开发候选和固定标签上比较R0、R1、R2。R0全部采用，R1逐目标全复核，R2仅复核中区间400项。由于该面板同时用于工作点开发，结果说明已观察集合上的机制取舍，不作为独立泛化证据。')
change(195,'表16同时报告Val400与Test400的完整计数及离线定位有效子集。两者使用相同四层抽样结构和Top-1采用规则，失败均按暂缓计入；开发缓存与精简接口请求并非完全相同，故该表用于展示冻结规则在两组证据中的表现，不将数值差异解释为唯一因素的因果效应。')
change(198,'在同样保留122项正确结果时，Test400的置信度最短前缀接受69项错误，VLM确认接受72项错误，多3项；定位有效子集则为18项对8项，减少10项。相应地，Val400在保留105项正确时完整错误为114对107，定位有效子集为21对5。故条件子集中的筛选作用不能直接推广至全部候选。Test400的42项失败可追溯为37项接口校验ValueError、4项JSON解析失败和1项HTTPError，不能全部解释为“模型看错”或“网络故障”。')
change(200,'图5 测试集400项复核面板的风险—覆盖与等正确保留对照。左列为全部400项，右列为237项离线定位有效项；上排横轴为接受数/候选数，纵轴为错误接受数/接受数。下排横轴为正确接受数/原正确数，纵轴为错误接受个数；竖虚线连接保留同样122项正确结果的比较点。星号表示全部同类确认输出，曲线为分数前缀的描述性轨迹，不含置信区间。')
change(204,'表17在相同60张图像、1052个GT和统一Box IoU50下比较五种输出配置。D−T包括未匹配及定位后错类。各配置在最终集合上独立配对，适用于方案级比较；单独VLM贡献由后续固定Mask分析识别。')
change(209,'表18使用原1566项YOLO缓存上预先冻结的Mask匹配键，不使用表17重新Box配对的T。依次比较低入口候选全采用、仅C≥0.40采用、保持高分直通且对中分候选同类确认三种状态。')
change(212,'低分暂缓先移出495项错误和65项正确。固定该分流后，VLM进一步暂缓77项错误和37项正确，因此不能把总计572项错误拦截全部归于VLM。表17最终Box正确数848与表18固定Mask正确数835由几何指标和配对键差异产生，不能解释成自动改类带来13项新增正确实例。')
change(216,'在221项复核候选内，VLM保留78项正确、29项错误；按YOLO分数排序并保留同样78项正确的最短前缀含48项错误。其间少19项错误，说明本集合的收益不只来自减少输出数。135项定位有效子集中，同正确保留下错误为14对2。图6展示两个范围的风险与覆盖，图7—8展示固定图像案例；案例按已有结果选取，只解释机制，不另作总体性能证据。')
change(218,'图6 60张图中的复核区间风险—覆盖曲线。完整221项与定位有效135项分别计数；星号表示采用全部同类确认项的工作点。两曲线均按原YOLO分数排序，VLM曲线仅含同类确认项。等正确保留的整数对照见正文，不另赋VLM置信分数。')
change(221,'图7 复杂堆叠图I045的三方法比较。目标p034的YOLO原类别为paperboard、C=0.711，固定Mask IoU为0.937，GT为wood；目标级VLM返回wood，与YOLO不同，故完整方案暂缓该目标，不改写为wood。整图VLM在该目标上也给出wood。图示强调对原错误假设的拒绝，不是由本文流程自动纠正类别。')
change(223,'图8 复杂堆叠图I026的三方法比较。目标p033的YOLO原类别为hard_plastic、C=0.770，固定Mask IoU为0.827，GT为metal；目标级VLM返回metal，流程将原预测暂缓。整图VLM在该目标上也给出metal。展示中的辅助指示仅用于阅读，不进入模型输入或评价；图7—8属于事后机制实例。')
change(233,'在RTX 5060 Laptop GPU上对60张图进行两次预热、每图三次CUDA同步计时，取每图三次中位数后汇总。常规conf=0.25为28.78±5.16 ms/图；低入口conf=0.02的平均为30.23 ms/图、中位数30.75 ms、P95为37.55 ms。计时含文件读取、model.predict及结果/掩膜多边形转换，排除模型加载与预热，不称为纯网络推理耗时。这是单独计时实验，未替换冻结预测。')
change(228,P[228].text.replace('表15','表20'))
change(236,'开发面板的R1与R2均按每项最终保存请求计资源：R1为700次、693项usage，R2为400次、394项usage；7项和6项usage缺失不作零token。R2的请求减少(700−400)/700=42.86%，已记录token减少(1180072−668078)/1180072=43.39%，累计请求时间减少(3521.35−2003.01)/3521.35=43.12%。另存的12份重试归档未计入此口径，故本表说明固定响应集合的运行资源，而不是历史总费用。')
change(240,'图9 同图实验的API资源对照。60图整图VLM与221次目标级复核分别记录输入/输出token及累计请求时间；纯YOLO对照不调用云端，因此API柱为零，本地时间另报。图中只展示有区别的API负载；三种纯YOLO输出阈值均为零API调用。目标级有1项usage缺失，累计时间不代表并发端到端延迟。')
change(244,'17组RGB案例中，按预设对应与目检预期，16组诊断方向相符：移除15/16，出现1/1。未通过的移除案例在后图仍存在与前目标掩膜IoU=0.365的候选，超过固定0.30匹配阈值，因此不能仅凭类别确认认定移除。事件记录保存前后Scene、目标对应方法及原图引用。由于预期变化为事后案例整理，且缺少保持存在负例，此结果用于证明观测证据可以驱动并解释更新，不作为独立验证的动作成功率。')
change(246,'图10 人工单目标移除后的RGB重观测与事件关联案例。高分原类别直通，前后图像及指定对应支持场景变化诊断；不包含机器人执行。')
change(248,'图11 对应知识状态界面。当前类别接受、处理边界、任务状态与历史来源分别查询；界面是知识状态的呈现，不另作性能实验。')
change(251,'图12 三组受控事件序列的确认、冲突撤销与重新确认。每组8个检查点；模拟输入用于验证状态契约，不计入真实VLM分类或机器人执行结果。')
change(254,'83项相关软件测试全部通过，覆盖关系端点、缺失引用、当前确认重复、迟到与重复响应以及场景成环等边界。3380个端点组合来自关系类型与节点类型枚举，其中30种合法，其余按schema拒绝；该数字不是3380次独立运行实验。验证范围为Python内存写入器、接口和Cypher生成，不涵盖在线并发事务或数据库压测。')
change(257,'目标级VLM的工程作用是减少被自动采用的错误假设，使未获确认的候选进入待复核状态。60张同图固定Mask对照额外拦截77项错误，同时暂缓37项正确；其中定位有效子集拦截18/20项错类，仍保留78/115项正确。应将这组可归因计数与95.07%的最终Box输出精度联合解释，不能用高精度掩盖正确覆盖损失。')
change(260,'证据边界主要有三点。第一，工作点和R0/R1/R2开发对照使用同一700项，95%为有限网格的点估计目标；高分样本止于0.90，不能证明全部高分直通风险。第二，400项来自既有公开test名单，60张同图又与其重叠13张，不能合并样本量或视为两次完全独立确认。第三，最大匹配数相同不保证歧义实例对应相同，各面板沿用自身冻结键；本稿仅给出描述性计数，未对统一归档重新作图像/序列簇不确定区间。后续应在未参与任何开发查看的新场景上一次性验证完整规则。')
change(261,'响应可解析性也是采用覆盖的组成部分。Test400中41项已收到内容但未通过JSON或字段校验，另1项HTTP错误；全部按冻结规则暂缓。字段型式失败不等于语义分类错误，亦不能假设修复格式后必定提高正确率。开发缓存与精简提示词的请求差异已在附录B披露，故不把两组失败率差异解释为单纯域迁移现象；后续可在独立验证中比较结构化输出接口。')
change(264,'效率结论取决于比较基准。相对整图VLM，选择性目标复核产生更多已记录token、较低累计请求耗时和较少错误输出；相对同一候选逐目标全复核，选择性路由同时减少请求、已记录token和请求时间。故本文采用请求数、token及延迟分别报告，而不构造未经计价验证的综合成本分数。并发策略、usage缺失和重试仍影响实际部署成本。')
change(265,'知识图谱的作用是使“为何接受、何时撤销、受何约束、为何改变任务状态”各有可回查的记录。A/B在24个检查点的当前状态一致，而B保留历史事件并执行关系契约，说明价值来自来源信息保存和可检查的更新规则。带事件表和约束的关系数据库也能实现这些语义能力；本文没有将存储引擎本身视为识别或分拣性能提升的原因。')
change(267,'本文以固定实例候选、选择性类别确认和事件驱动知识维护，连接建筑废弃物视觉判断与可追溯任务信息。候选入口依据验证集定位覆盖预算选择，复核上下界依据同一开发面板的双分支条件精度及明确优先级确定，得到0.02/0.40/0.80工作点。VLM仅确认原假设，知识层保存当前采用状态、来源及后续更新。')
change(268,'60张同图比较中，完整方法输出精度为95.07%、正确识别召回为80.61%；固定原Mask配对后，VLM相对同分流无VLM对照额外拦截77项错误并暂缓37项正确。700项开发面板上调用减少42.86%。测试面板完整接受精度62.89%与定位有效条件精度93.85%的差异说明，定位质量限制了语义确认的最终可靠性；完整候选在等正确保留下仍未稳定优于分数筛选。')
change(269,'知识状态实验在相同更新规则下保持24/24当前状态一致，并通过事件保留确认、撤销和重新确认依据；RGB案例说明指定目标变化如何关联前后观测。研究贡献是一个可审计的视觉接受与知识更新流程，现有证据范围为二维观测、受控事件和软件契约。下一步应优先在新连续场景上验证完整自然候选的错误风险及覆盖，再将已定义的观测与执行接口接入深度感知和真实控制器。')
change(295,'附录A 运行提示词与输出接口')
change(296,'以下为目标级V3运行接口。输入为标记原图和外扩未标记裁剪，不提供YOLO类别、分数或GT。类别参考与Top-1确认规则在各分析中统一；开发阶段既有请求的输出字段差异及重放边界见附录B。')
change(303,'接口格式示例（非实验响应）：{"top_1_class":"wood","top_2_class":"paperboard","evidence_for_top_1":["visible linear grain"],"evidence_against_top_1":[]}。YOLO原类别为wood且处于复核区间时，该合法响应确认原假设；若YOLO为paperboard，则进入review_required，不改类为wood。空反证列表合法，证据条数不计分。')

# Sequential table references, captions and accurate cell wording.
table_caps={59:'表1 知识表示需求与证据对应',62:'表2 长期类别知识的字段与用途',65:'表3 十类长期知识种子',75:'表4 短期场景与实例字段',80:'表5 事件类型及来源内容',84:'表6 关系与状态约束',96:'表7 事件触发与状态更新规则',103:'表8 知识查询与可检查输出',110:'表9 图谱演化节点与来源',119:'表10 数据来源及划分 数量单位为图像',134:'表11 同图实验的五种输出配置',171:'表12 A B C模型在两域test上的分割指标',175:'表13 候选入口与验证集定位匹配数',178:'表14 同一开发面板的高分直通与复核条件精度',190:'表15 700项开发候选的路由消融',196:'表16 Val400与Test400的固定Mask候选计数',205:'表17 60张同图的最终输出Box评价',210:'表18 固定原Mask配对的阶段归因',214:'表19 同图复核区间的接受与暂缓计数',229:'表20 60图两种VLM任务的已记录API资源',234:'表21 同一700项开发候选的路由资源',252:'表22 知识状态实验的结果与证据范围',302:'表A1 类别参考描述的中文释义',304:'表A2 输出字段及采用规则'}
for i,text in table_caps.items():change(i,text);P[i].style='Caption'
P[171].text+=' 数值单位为百分比'
T[10].cell(1,1).text='同一低入口后NMS缓存中C≥0.25的实例全采用'
T[21].cell(5,2).text='事后目检整理的指定对应；非独立变化基准'
change(108,P[108].text.replace('图4','图3',1))
change(99,P[99].text.replace('表7','表7'))
# Remove drafting notes and excess blank paragraphs without touching image/math blocks.
for p in list(d.paragraphs):
    if not p.text.strip() and not p._p.xpath('.//w:drawing | .//m:oMath | .//w:sectPr'):
        p._p.getparent().remove(p._p)

# Fix the mechanism from its editable source; use the separately regenerated image.
fixed=ART/'figures/selective_kg_mechanism_zh.png'
if not fixed.exists():raise FileNotFoundError(fixed)
P[39].clear();P[39].add_run().add_picture(str(fixed),width=Cm(16.5))
after(P[39],'图1 选择性视觉确认与知识状态更新机制。视觉描述为固定类别参照，KG保存处理先验、当前状态与事件来源；scene_id、instance_id和event_id连接观测、实例与事件。图中RGB移除为人工操作示意，未调用真实机器人。','Caption')
after(P[46],'图2 YOLO11n-seg候选形成与原分数语义。后续流程保持预测框、掩膜、类别及分数不变，只改变是否自动采用。','Caption')

# Add whole-image prompt verbatim from the frozen manifest.
prompts=load(ROOT/'artifacts/whole_target_v3_same_images_20261016/manifest.json')['prompts']
d.add_heading('A.2 整图VLM对照提示词',level=2)
d.add_paragraph('整图对照只输入原图，不输入YOLO候选、类别或分数，要求自行发现目标并输出类别与0—1规范化框。与目标级任务使用相同类别参照，但其任务额外包含目标发现和定位。无效整图响应在严格主评价中输出为空，不修复坐标后替换主结果。')
d.add_paragraph('System prompt',style='Heading 3');d.add_paragraph(prompts['whole_image_system'])
d.add_paragraph('User prompt',style='Heading 3');d.add_paragraph(prompts['whole_image_user'])
d.add_paragraph('整图每次最多16384个输出token；目标级每次最多1536个。均使用temperature=0和enable_thinking=False。整图字段校验保留失败，不通过修改错误框或重分类补救主评价结果。')

d.add_heading('附录B 样本与实现的复现说明',level=1)
d.add_heading('B.1 样本与抽样范围',level=2)
p=d.add_paragraph('表B1 三项视觉实验的样本关系',style='Caption')
table_after(p,['集合','规模与选择','用途'],[
 ['开发面板','公开val七层各100项；700项／327图','选工作点及R0/R1/R2开发对照'],
 ['Val400','上述700项中[0.40,0.80)四层','开发确认表现；不另算独立样本'],
 ['Test400','公开test四层各100项；400项／247图','既有test名单上的冻结规则检验'],
 ['同图实验','预设来源名额共60图；1052 GT','五方案比较；与Test400重叠13图']],[2.8,7.3,6.4])
p=d.add_paragraph('表B2 开发700项的各层候选量及样本量',style='Caption')
vm=load(ROOT/'artifacts/waste10_full_C_vlm_probability_recalibration_20260923/manifest.json')
table_after(p,['置信层','层内候选量','抽取数','纳入比例'],[[s['stratum'],s['population_candidates'],100,f"100/{s['population_candidates']} = {s['inclusion_probability']*100:.2f}%"] for s in vm['selection']['strata']],[4,3,3,6.5])
d.add_paragraph('各层等额抽样而层内候选量不同，故直接合计是平衡面板结果，不是候选总体的无偏比例估计。本文保留原整数分子分母，不以扩展权重合成一个总体提升数。固定种子仅用于重现哈希排序，不意味着同一图像内候选在统计上独立。')
d.add_heading('B.2 固定参数及缓存一致性',level=2)
d.add_paragraph('C权重SHA-256：76511f0d3644726d0431428c1c7948791b24c847a4c2a823c7176c349faddd79。候选入口由conf=0.01后NMS缓存截断至0.02；输入640、NMS IoU=0.70、max_det=300，关闭rect和half。保留所有尺寸、边缘及细长候选，不增加预测mask NMS或GT质量门控。')
d.add_paragraph('开发700项的早期System请求在四个视觉输出字段之外还要求decision，并要求不确定时使用ambiguous；实际User类别描述与精简运行接口一致。本文按Top-1同类规则重放这些既有响应，decision不参与采用，但这不证明删除字段不会改变模型生成。测试400项及60图目标级实验使用附录A的四字段请求。因此，开发结果是规则重放证据，不被改写成精简提示词重新调用的实测结果。')
d.add_paragraph('API资源按最终保存尝试统计。开发700项存在另存的12份重试归档，不计入表21；该口径必须与总请求账单区分。60图目标级响应有1项usage缺失；测试400项有399项usage。模型名以响应中qwen3.8-max为准，不推断未公布的底层权重版本。')
d.add_paragraph('匹配实现分别冻结：开发与测试面板使用按IoU顺序增广的最大匹配数算法；同图Box及Mask配对使用最大匹配数、总IoU两级目标。均为类别无关配对，随后才核查类别；不将其等同Ultralytics计算AP时的逐类匹配。每个对照只切换自身冻结候选的采用状态。')
d.add_heading('B.3 知识标识与更新证据',level=2)
p=d.add_paragraph('表B3 当前实现中的标识与引用',style='Caption')
table_after(p,['标识或引用','记录含义','约束作用'],[
 ['scene_id','一次观测的场景标识，附时间及rgb_ref','前后观测用NEXT_SCENE关联'],
 ['instance_id','实例身份；跨帧由显式对应提供','不据此声称自动跟踪'],
 ['event_id','检测、复核、规划或变化事件标识','追加保存来源及当时判断'],
 ['detection_event_id','复核指向的具体检测事件','拒绝迟到或重复回写'],
 ['bbox_2d／mask_ref／crop_ref','原检测几何及文件引用','保留原证据，不由VLM修复'],
 ['recognition_status／task_status','类别采用与任务进度分别保存','接受类别不等于完成动作']],[4.8,6.2,5.5])
d.add_paragraph('scene_version与trace_id不是本轮持久化字段。新观测撤销旧的当前CONFIRMED_AS，但旧DetectionEvent与VLMReviewEvent保留。关系约束在受支持写入接口执行，Neo4j导出刷新当前类别边并保留事件；并发事务或任意历史整图重建不属于当前已验证能力。')
d.add_heading('B.4 候选生成补充图',level=2)
# Keep the user's second frontend illustration as a supplementary visual, not a duplicate in Methods.
d._body._body.insert(len(d._body._body)-1,P[45]._p)
d.add_paragraph('图B1 YOLO前端与候选输出的补充示意。与图2表示同一前端，仅辅助解释共享原始候选；不表示增加了另一个网络模块。',style='Caption')

# Consistent readable academic typography; preserve figures and editable tables.
for style in ['Title','Normal','Caption','Heading 1','Heading 2','Heading 3']:
    s=d.styles[style];s.font.name='Times New Roman';s.font.color.rgb=RGBColor(0,0,0)
    s._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'宋体' if style in ['Normal','Caption'] else '黑体')
    s.font.size=Pt({'Title':18,'Normal':10.5,'Caption':9,'Heading 1':14,'Heading 2':12,'Heading 3':11}[style])
    s.paragraph_format.space_after=Pt(6 if style=='Normal' else 7)
    s.paragraph_format.line_spacing=1.18
    for e in s._element.xpath('./w:pPr/w:pBdr'):e.getparent().remove(e)
for sec in d.sections:
    sec.page_width=Cm(21);sec.page_height=Cm(29.7)
    sec.left_margin=Cm(2.2);sec.right_margin=Cm(2.2)
    sec.top_margin=Cm(2);sec.bottom_margin=Cm(2)
for p in d.paragraphs:
    pf=p.paragraph_format;pf.page_break_before=False;pf.widow_control=True
    if p.style.name.startswith('Heading'):pf.keep_with_next=True
    elif p.style.name=='Caption':
        pf.keep_with_next=p.text.startswith('表');pf.keep_together=True
    else:pf.keep_with_next=False
    if p._p.xpath('.//w:drawing'):
        p.alignment=WD_ALIGN_PARAGRAPH.CENTER;pf.keep_with_next=True;pf.space_before=Pt(5);pf.space_after=Pt(4)
    for run in p.runs:
        if p.style.name in ['Title','Heading 1','Heading 2','Heading 3','Caption']:
            run.font.color.rgb=RGBColor(0,0,0);run.font.size=None
        if p.style.name=='Normal':run.font.size=Pt(10.5)
        run.font.name='Times New Roman';run._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'宋体')
for shape in d.inline_shapes:
    if shape.width>Cm(16.5):
        ratio=Cm(16.5)/shape.width;shape.width=Cm(16.5);shape.height=int(shape.height*ratio)
for tb in d.tables:
    tb.autofit=False
    # Original fixed widths may exceed the new page; preserve proportions.
    grid=tb._tbl.tblGrid
    widths=[int(x.get(qn('w:w'))) for x in grid]
    if widths and sum(widths)>9350:
        scaled=[round(x*9350/sum(widths)) for x in widths]
        for g,w in zip(grid,scaled):g.set(qn('w:w'),str(w))
        for row in tb.rows:
            for c,w in zip(row.cells,scaled):c.width=int(Cm(16.5)*w/9350)
    borders=OxmlElement('w:tblBorders')
    for side in ['top','left','bottom','right','insideH','insideV']:
        b=OxmlElement('w:'+side);b.set(qn('w:val'),'single');b.set(qn('w:sz'),'4');b.set(qn('w:color'),'D9D9D9');borders.append(b)
    for oldb in tb._tbl.tblPr.findall(qn('w:tblBorders')):tb._tbl.tblPr.remove(oldb)
    tb._tbl.tblPr.append(borders)
    for ri,row in enumerate(tb.rows):
        pr=row._tr.get_or_add_trPr()
        for h in pr.findall(qn('w:trHeight')):pr.remove(h)
        if ri==0 and not pr.find(qn('w:tblHeader')) is not None:pr.append(OxmlElement('w:tblHeader'))
        if pr.find(qn('w:cantSplit')) is None:pr.append(OxmlElement('w:cantSplit'))
        for cell in row.cells:
            cell.vertical_alignment=1
            tc=cell._tc.get_or_add_tcPr()
            shade=tc.find(qn('w:shd'))
            if shade is None:shade=OxmlElement('w:shd');tc.append(shade)
            shade.set(qn('w:fill'),'E8EEF4' if ri==0 else 'FFFFFF')
            margin=OxmlElement('w:tcMar')
            for side,val in [('top',70),('bottom',70),('left',85),('right',85)]:
                e=OxmlElement('w:'+side);e.set(qn('w:w'),str(val));e.set(qn('w:type'),'dxa');margin.append(e)
            tc.append(margin)
            for pp in cell.paragraphs:
                pp.paragraph_format.keep_with_next=False;pp.paragraph_format.space_after=Pt(2);pp.paragraph_format.space_before=Pt(2);pp.paragraph_format.line_spacing=1.05
                if len(pp.text)<20:pp.alignment=WD_ALIGN_PARAGRAPH.CENTER
                for run in pp.runs:
                    run.font.size=Pt(8.5);run.font.bold=ri==0;run.font.color.rgb=RGBColor(0,0,0)
                    run.font.name='Times New Roman';run._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'宋体')

# Correct lingering references after sequential table numbering.
replacements={
  '表10给出':'表13给出', '表11和图5':'表14和图4',
  '表8最终Box':'表17最终Box','表9固定Mask':'表18固定Mask',
  '表12中':'表19中','表13给出两':'表20给出两'}
for p in d.paragraphs:
    for a,b in replacements.items():
        if a in p.text:p.text=p.text.replace(a,b)
# Remove draft-only background and highlighting; figures and table fills remain.
for background in d._element.xpath('./w:background'):
    background.getparent().remove(background)
for highlight in d._element.xpath('.//w:highlight'):
    highlight.getparent().remove(highlight)
for color in d._element.xpath('.//w:rPr/w:color'):
    color.set(qn('w:val'),'000000')
    for attr in ['themeColor','themeTint','themeShade']:
        color.attrib.pop(qn('w:'+attr),None)
for sec in d.sections:
    sec.footer_distance=Cm(1)
    fp=sec.footer.paragraphs[0];fp.clear();fp.alignment=WD_ALIGN_PARAGRAPH.CENTER
    fld=OxmlElement('w:fldSimple');fld.set(qn('w:instr'),'PAGE');rr=OxmlElement('w:r');tt=OxmlElement('w:t');tt.text='1';rr.append(tt);fld.append(rr);fp._p.append(fld)
d.save(DEST)
assert sha(SRC)==source_hash
out=Document(DEST)
body='\n'.join(p.text for p in out.paragraphs)
assert len(out.inline_shapes)==13
assert '[加一部分' not in body and '【再丰富' not in body and '4.7节' not in body
assert '42.86%' in body and '122/130' in body and 'scene_version' in body
assert len(out._element.xpath('.//m:oMath'))>=3
record={'source':str(SRC),'source_sha256':source_hash,'source_unchanged':True,'revised':str(DEST),'revised_sha256':sha(DEST),
 'paragraph_edits':len(changes),'images_retained':len(out.inline_shapes),'tables':len(out.tables),'native_equations':len(out._element.xpath('.//m:oMath')),'changes':changes}
(ART/'revision_audit.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf8')
(ART/'revised_text.txt').write_text(body,encoding='utf8')
print(json.dumps({k:v for k,v in record.items() if k!='changes'},ensure_ascii=False,indent=2))
