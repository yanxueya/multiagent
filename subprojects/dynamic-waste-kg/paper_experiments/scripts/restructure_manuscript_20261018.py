"""Separate reusable method, experimental settings and empirical results, preserving evidence."""
from pathlib import Path
import hashlib,json,re,sys
from docx import Document
from docx.oxml import OxmlElement
from docx.text.paragraph import Paragraph
from docx.shared import Pt

sys.stdout.reconfigure(encoding='utf-8')
ROOT=Path(__file__).resolve().parents[2]
SRC=ROOT/'paper_experiments/docs/小论文_AEI逻辑复核与统一提示词稿_20261017.docx'
OUT=ROOT/'paper_experiments/docs/小论文_方法实验结果结构修订稿_20261018.docx'
ART=ROOT/'artifacts/manuscript_structure_20261018';ART.mkdir(exist_ok=True)
d=Document(SRC); old=list(d.paragraphs); body=d.element.body
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
source_sha=sha(SRC)
oldtables=sorted(json.dumps([[c.text for c in r.cells] for r in t.rows],ensure_ascii=False) for t in d.tables)
oldimages={hashlib.sha256(r.target_part.blob).hexdigest() for r in d.part.rels.values() if r.reltype.endswith('/image')}
framework_rid=old[25]._p.xpath('.//a:blip/@r:embed')[0]
framework_old_hash=hashlib.sha256(d.part.rels[framework_rid].target_part.blob).hexdigest()

def p(text,style='Normal'):
    return d.add_paragraph(text,style)._p
def eq(text):
    el=p('');m=OxmlElement('m:oMath');r=OxmlElement('m:r');t=OxmlElement('m:t');t.text=text;r.append(t);m.append(r);el.append(m);return el
def setp(i,text):old[i].text=text
def block(a,b):
    kids=list(body);return kids[kids.index(old[a]._p):kids.index(old[b]._p)]
def heading(text,level=2):return p(text,f'Heading {level}')

# Snapshot XML blocks before moving nodes; equations, table formatting and figures survive.
intro=block(0,22); overview=block(22,27); data=block(27,33); train=block(33,40)
route=block(40,51); kg=block(51,90); update=block(90,111); metrics=block(111,126)
protocol=block(127,131); threshold=block(131,158); sampling=block(158,171); kgexp=block(171,174)
results=block(174,249); ending=block(249,339)+block(339,len(old)-1)+[old[-1]._p]
# Use tail directly to include any final tables after final paragraph.
kids=list(body);ending=kids[kids.index(old[249]._p):];ending=[e for e in ending if not e.tag.endswith('sectPr')]
sect=body.sectPr

# Method 3.1: model outputs and runtime policy, no selected numerical thresholds.
setp(22,'3 方法')
setp(23,'本方法将实例分割产生的类别假设，经选择性语义确认转化为可采用的实例判断，再以事件来源连接当前知识状态与后续观测。图1给出信息职责；本章定义输入输出、调用规则、参数选择准则以及知识表示与更新规则。数据数量、训练配置和评价协议见第4章，实际阈值与观察到的效果见第5章。')
overview.remove(old[24]._p) # Numeric instantiated framework moves to supplementary appendix G.
setp(40,'3.2 三阈值路由与目标级语义确认')
route.remove(old[41]._p);route.remove(old[42]._p)
route.remove(old[43]._p) # Output definition is relocated to 3.1.
setp(44,'设0≤Tₚ<Tᵣ<Tₐ≤1。Tₚ是候选保留下限：Cᵢ<Tₚ时不进入候选池。Tₚ≤Cᵢ<Tᵣ的实例保留为review_required，不调用VLM；Tᵣ≤Cᵢ<Tₐ时进行目标级复核；Cᵢ≥Tₐ时直接接受YOLO类别。Tᵣ确定调用区间的下界，Tₐ确定直接接受区间的下界。低分候选不等于背景，进入复核区间也不表示定位已经合格。三个阈值的选择准则见第3.3节。')
setp(45,'VLM接收标记目标的原图及同一目标的外扩裁剪图。原图用于目标对应，局部图用于观察细节；裁剪保留原RGB背景，允许邻物可见，因此提示词必须限定只判断标记目标。模型不接收YOLO类别、置信度或GT，接收统一类别集合及视觉描述。V3接口输出top_1_class、top_2_class、evidence_for_top_1和evidence_against_top_1。程序校验完整响应后，仅以Top-1是否与YOLO同类决定确认；外扩比例和调用配置见第4.4节。')
front=[heading('3.1 实例候选与置信度的定义'),
 p('对于实例i，YOLO输出Dᵢ＝(Bᵢ,Mᵢ,cᵢʸ,Cᵢ)，分别为边界框、实例掩膜、Top-1类别和该类别的预测分数。以sᵢₖ表示模型对类别k的分数，cᵢʸ＝argmaxₖsᵢₖ，Cᵢ＝maxₖsᵢₖ。当前YOLO11标准预测路径以类别分数进行筛选与NMS；Cᵢ不是掩膜质量分数，也不是经本任务校准后的正确概率。'),
 p('命令行或predict接口中的conf是用户设定的候选分数下限，不是模型输出值；结果对象boxes.conf中的每个元素才对应Cᵢ。同一名称在接口参数和结果字段中的含义不同。改变conf通常改变保留哪些预测，而不重新计算某个保留预测的类别分数。NMS的iou是重叠框抑制门槛，与conf也不同。'),
 p('部署时可把predict(conf=...)设为Tₚ；开发时也可用更低的记录门槛t₀保存候选，再扫描Tₚ。参数conf控制预测入口，Tₚ控制研究流程的候选集合，两者在部署配置中对齐，但不应与Cᵢ混写为“最终置信度”。本文不定义VLM融合分数：复核后保留原YOLO的Cᵢ，另以接受状态Zᵢ记录是否采用。'),
 p('下文用包含等号的区间定义路由。当前Ultralytics前置conf过滤采用严格大于比较；恰等于入口门槛的预测可能在返回前被移除。复现时以实际返回候选为准，并固定软件版本、NMS及max_det，避免把不同预测集合的变化解释成语义复核收益。')]

# Move threshold equations from results and generalize experiment constants.
threshold_eqs=[e for e in threshold if e.xpath('.//m:oMath')]
for e in threshold_eqs:threshold.remove(e)
def reset_eq(el,text):
    m=el.xpath('.//m:oMath')[0]
    for c in list(m):m.remove(c)
    r=OxmlElement('m:r');t=OxmlElement('m:t');t.text=text;r.append(t);m.append(r)
for e,t in zip(threshold_eqs,[
 'Tₚ = max{t ∈ 𝒢ₚ : ∀d, M_d(t₀) − M_d(t) ≤ δ_d}',
 'Tₐ = min{t ∈ 𝒢ₐ : P_high(t) ≥ q_a}',
 'Tᵣ = min{r ∈ 𝒢ᵣ : r < Tₐ, P_agree(r,Tₐ) ≥ q_r}']): reset_eq(e,t)
selection=[heading('3.3 三个阈值的选择原则与计算方法'),
 p('三个阈值分开选择，因为它们对应不同问题：Tₚ控制候选发现的召回损失；Tₐ控制无需VLM即可直接采用的语义可靠性；Tᵣ控制送入VLM的候选范围。先在验证集确定候选入口，再根据开发面板选择Tₐ，最后在固定Tₐ下选择Tᵣ。确定后冻结参数，在后续评价中不根据测试表现回调。'),
 heading('3.3.1 候选阈值的定位保留预算',3),
 p('令t₀为低分候选记录门槛，𝒢ₚ为候选阈值的有限扫描集合。对数据域d，M_d(t)表示在门槛t下，预测与GT进行类别无关一对一几何匹配后覆盖的GT数；δ_d表示相对t₀允许减少的匹配数。选择仍满足所有域预算的最大已测门槛，以减少候选数量。'),threshold_eqs[0],
 p('若预算以召回下降ε_d表示，δ_d＝floor(ε_d N_d)，其中N_d为该域有效GT数。该规则允许由研究需求设定容忍预算，不将曲线形状当作唯一最优阈值证明。GT仅用于离线参数开发；上线不需要GT，也不把被筛掉的预测全部判为背景。'),
 heading('3.3.2 直接接受阈值的条件精度准则',3),
 p('在开发面板中，用类别无关配对标记定位有效的候选集合𝒟loc。令n_high(t)为其中Cᵢ≥t的候选数，a_high(t)为这些候选中YOLO类别正确数，P_high(t)＝a_high(t)/n_high(t)。在有限集合𝒢ₐ内选择达到开发目标q_a的最小门槛，以保留尽可能宽的直接接受区间。'),threshold_eqs[1],
 p('P_high是开发面板定位有效子集的经验精度，不是全部自然候选的正确概率。采用分层面板时，必须说明采样范围及各层数量，并另行检查全验证集的直接接受结果；条件目标达标不意味着全体输出达到相同精度。'),
 heading('3.3.3 VLM复核下界的确认精度准则',3),
 p('固定Tₐ，对每个候选下界r，统计𝒟loc中r≤Cᵢ<Tₐ且响应有效、VLM Top-1与YOLO同类的候选数n_agree(r,Tₐ)，其中类别正确数为a_agree(r,Tₐ)。定义P_agree(r,Tₐ)＝a_agree(r,Tₐ)/n_agree(r,Tₐ)，选择达到开发目标q_r的最小已测r。'),threshold_eqs[2],
 p('取最小合格r旨在扩大允许复核的范围，而不是让区间尽可能窄。若没有扫描点达标，或分母为零，则不从该准则产生阈值。条件确认精度可能不随r单调变化，因此需同时报告调用数、正确保留和错误拦截，不能只显示一个高比例。'),
 p('𝒟loc是解释语义能力及开发阈值的离线分析子集，不是在线掩膜筛选器。实际调用由模型分数和路由规则决定；所有被调用候选，包括定位失败、尺寸小、触边和细长目标，都进入完整口径评价。有限扫描的取值、预算和开发目标属于实验设置，所选工作点及其局限属于实验结果。')]

# KG methods keep schema/update logic; factual implementation artefacts go to protocols.
setp(74,'时间字段区分图像采集时刻、事件发生或接收时刻及技术导入时刻。实例当前状态与历史观测通过明确关系连接；不能把数据库写入时间当作物理动作耗时，也不能用新状态覆盖旧观测的证据。')
setp(97,'对于固定视角下的指定目标，动作后重新观测通过比较前后掩膜提供目标变化证据。令Mᵢ⁰为动作前目标掩膜，Mⱼ¹为动作后候选掩膜，τ_move为低重叠判定门槛；比较不要求前后类别相同。该判定仅描述目标原位置是否还有足够重叠的检测，不能独自证明真实抓取成功。')
reset_eq(old[98]._p,'zᵢ = 𝟙[max_j IoU(Mᵢ⁰,Mⱼ¹) < τ_move]')
setp(103,'3.5.3 知识状态更新算子')
setp(106,'通过实例身份、当次观测及事件来源应用更新规则，可在保留历史依据的同时维护当前确认。第4.5节定义真实图像案例和软件序列的检验设计，第5.6节报告实际写入与状态维护结果；字段清单见附录C。')

# Experiment settings: datasets/training/parameter development/sampling/KG/evaluation.
setp(27,'4.1 数据来源与划分')
setp(33,'4.2 前端训练与推理设置')
setp(38,'B与C均采用AdamW、lr0＝0.0001、lrf＝0.1、640输入、batch＝4、seed＝0，最后10轮关闭mosaic。两种微调策略的数据量、优化步数及选权重过程不同，因此比较实际域适配策略，不将其称为严格等计算量的单因素回放消融。')
setp(39,'A与B的best.pt由各自训练val选择；C在完整公开val与实验室val的Mask mAP50–95二维向量上复评checkpoint，选择兼顾两域的checkpoint；具体表现见第5.1节。测试集不参与权重选择。后续语义实验固定模型C，权重SHA-256为76511f0d…faddd79，输入640、YOLO NMS IoU＝0.70、max_det＝300。')
protocol=protocol[1:] # no second 4.1 heading
setp(127,'4.2 前端测试协议')
setp(158,'4.4 视觉对照与抽样协议')
setp(159,'4.4.1 分层候选与路由对照')
setp(165,'4.4.2 同图方案比较及资源测量')
setp(161,old[161].text.replace('最终缓存693项满足当次接口校验。','接口有效性计数在第5.4节报告。'))
setp(168,'两类云端任务使用相同qwen3.8-max服务、temperature＝0和关闭thinking的配置。M1采用整图任务提示词及规范化框，M2采用附录A双图V3，类别描述相同。目标框每侧按宽或高的30%外扩，未触边时局部图约为原框1.6倍宽和1.6倍高；原图以洋红色标记目标，局部图不加标记。M1与M2输出上限分别为16384和1536 token，以容纳整图多目标与单目标任务。M1每图请求一次；M2对所有进入复核区间的候选请求一次，不以GT定位有效性决定是否调用。无效响应不产生自动确认，其耗时与已返回usage仍计入。实际请求数和失败数见第5.3节。')
setp(171,'4.5 知识状态验证设计')
setp(111,'4.6 评价指标与统计口径')

thresholdprotocol=[heading('4.3 阈值开发设置与冻结流程'),
 p('开发使用公开val 797张和实验室val 36张。Tₚ基于完整验证集扫描；Tₐ/Tᵣ使用验证图像生成的700项分层候选面板，分层及抽样规则见第4.4.1节。面板先抽样和调用，再离线确定定位有效子集，不按GT预先挑选调用对象。'),
 p('候选记录门槛t₀设为0.01；𝒢ₚ＝{0.01,0.02,0.03,0.05}。公开域允许相对记录门槛损失不超过1个百分点定位召回，即floor(0.01×20608)＝206个匹配目标；实验室域设为零额外损失。各扫描点重新进行类别无关IoU50一对一匹配，GT分母固定。'),
 p('历史直接接受扫描𝒢ₐ＝{0.70,0.80,0.85}，复核下界扫描𝒢ᵣ＝{0.30,0.40,0.50,0.60,0.70}，开发目标q_a＝q_r＝0.95。先选择Tₐ，再比较满足r<Tₐ的Tᵣ。另对公开val完整候选检查直接接受门槛0.70、0.80、0.85、0.90和0.95，用于展示条件面板以外的输出与调用取舍。'),
 p('该设置记录实际采用的回顾性开发过程，不声称预算和目标在全部探索前已经预注册。原开发配对键及统一低分候选池后的配对校核分别保留；不同配对口径不混用计数，也不利用后续test重选阈值。第5.2节给出逐点计数、选值及冻结配置；后续实验引用该配置。')]
kgnotes=[p('真实E4采用人工单目标移除，不产生机器人ExecutionEvent，也不增加机器人尝试次数。固定视角下的低重叠门槛τ_move＝0.30，目标对应由目检指定。现有captured_at保存历史导入时间，因此只用C0/C1观测顺序与原图引用表达前后关系，不估计动作物理耗时。')]

# Threshold evidence is a result, not the generic method or sampling design.
setp(131,'5.2 阈值开发结果与冻结配置')
setp(132,'本节将第3.3节的选择准则应用于第4.3节开发设置，依次报告候选保留、直接接受和VLM复核下界的结果。表内分母保留原开发口径，并说明其与后续完整候选配对校核的区别。')
setp(133,'开发目标是条件子集上的经验精度；选择结果用于形成可复现工作点，不代表自然候选总体的95%保证。')
threshold.remove(old[134]._p)
setp(135,'5.2.1 候选下限的保留与损失')
setp(136,'按206个公开域匹配损失预算和实验室零额外损失预算，得到表13的候选保留结果。')
setp(141,'5.2.2 直接接受下限的选值与全集检查')
setp(143,'原开发面板700项中，402项满足定位有效条件，置信度范围为0.30≤C<0.90。表14报告该子集不同下限下的直接接受数及类别正确数；这些分母不包含C≥0.90或定位失败候选。')
setp(150,'5.2.3 复核下界及冻结路由')
setp(152,'按上一节选出的Tₐ固定上界，表16比较各复核下界的同类确认精度。定位有效分析数是离线统计子集大小，不是HTTP请求总数。')

# Renumber result subsections consistently, leaving data unchanged.
sectionmap={'5.2':'5.3','5.3':'5.4','5.4':'5.5','5.5':'5.6'}
for idx in range(179,249):
    x=old[idx]
    if x.style.name.startswith('Heading'):
        x.text=re.sub(r'^5\.[2345](?=\.| )',lambda m:sectionmap[m.group()],x.text)
setp(181,'三种方法在同一60张原图及1052个参考GT上评价。按第4.6节规定的统一Box IoU50重新配对口径，表19给出输出数D、匹配数M及匹配且类别正确数T；固定工作点的比例不等同于前端Mask mAP。')
setp(187,'在固定低分候选池中，共得到1566个预测；后续只改变接受决策，不重新分配GT。按第4.6节的掩膜配对评价，实际进入VLM分支的221项中有135项离线定位有效。下表先报告全部221项，再报告条件诊断；135项不是调用前的筛选结果。')
extra_result=p('同图实验实际发出60次整图请求与221次目标请求，严格接口有效响应分别为57/60和199/221；已返回choices的请求均为stop结束。以下同时报告输出效果与失败请求的资源开销。')
results.insert(results.index(old[182]._p),extra_result)
results.insert(results.index(old[202]._p),p('验证700项面板中，693项满足当次接口校验；未通过校验项按拒绝规则保留在评价分母中。'))
results.insert(results.index(old[176]._p),p('按第4.2节的选权重流程，最终C的best.pt在本次扫描候选中同时支配其他C候选的两域验证指标。B完成60轮，训练CSV累计336.17秒；两域独立测试结果见下表。'))

# Evaluation definitions belong with protocol, not results.
metrics.insert(1,p('三类评价分别对应不同问题：前端标准分割性能、同候选语义筛选能力、知识状态维护正确性。所有定位与类别正确性以原始GT为离线参照；GT不参与部署时路由。'))
metrics.extend([
 p('三种整图处理方案的共同评价采用类别无关Box IoU≥0.50一对一匹配，因为直接整图VLM不输出实例掩膜。每种方法在自己的最终输出集合上重新配对：D为输出数，M为匹配GT数，T为匹配且类别正确数，N_GT为参考实例总数；输出精度为T/D，定位召回为M/N_GT，正确识别召回为T/N_GT。该口径评价最终图像输出，与固定候选掩膜诊断互补，正确数不可互换。'),
 p('固定候选掩膜诊断先在320×320栅格计算IoU，以0.50为配对下限，先最大化匹配数量，再最大化IoU总和。确认策略只改变是否采用，不改变原候选—GT配对。该口径用于将错误拦截与正确误拒归于同一候选，而不是把重新匹配产生的差异算作VLM纠错。'),
 p('知识实验分别检查：真实响应是否映射为预期识别状态及来源关系；已知目标的前后变化是否生成预期方向事件；受控序列的当前状态是否正确、旧确认是否撤销且历史是否保留。当前记录A与事件记录B在相同输入下比较，软件测试数量、回放次数及真实图像案例数分别报告，不合并成一个成功率。')])

# Build final chapter sequence, reusing every empirical table and image.
for e in list(body):
    if e is not sect:body.remove(e)
new= intro+overview+front+route+selection+kg+update
new += [heading('4 实验设计',1),p('本章说明数据和训练设置、参数开发样本、视觉对照及知识状态实验，并统一评价分母。第3章的符号规则在这些设置下实例化；实际观测值及参数选择结果集中放在第5章。')]
new += data+train+protocol+thresholdprotocol+sampling+kgexp+kgnotes+metrics
# Split result chapter after 5.1, insert threshold results and instantiated routing.
cut=results.index(old[179]._p)
new += results[:cut]+threshold+[old[41]._p,old[42]._p]+results[cut:]+ending
new += [heading('附录G 冻结配置下的整体流程图',1),p('下图为第5.2节选值后的配置实例，用于复现完整流程。方法章采用符号阈值；图中数值不作为参数选择的先验。'),old[24]._p,p('图12 冻结实验配置下的视觉确认与知识状态流程。阈值来自验证开发；机器人与深度接口不表示已完成真机验证。','Caption')]
assert len({id(e) for e in new})==len(new),'Duplicated XML nodes'
for e in new:body.insert(len(body)-1,e)

# Correct cross-references by original section IDs, once, after node moves.
refs={'3.3':'3.2','3.6':'4.6','4.3.1':'4.4.1','4.3.2':'4.4.2','4.4':'4.5','5.2.3':'5.3.3','5.2':'5.3','5.3':'5.4','5.4':'5.5','5.5':'5.6'}
# Only old narrative references; newly composed paragraphs already use target numbering.
new_elements=set(new)-set(o._p for o in old)
for x in old:
    if x._p.getparent() is None or x.style.name.startswith('Heading'):continue
    if old.index(x) in [23,44,45,106,132,161,168,181,187]:continue
    for run in x.runs:
        v=re.sub(r'第(3\.3|3\.6|4\.3\.1|4\.3\.2|4\.4|5\.2\.3|5\.2|5\.3|5\.4|5\.5)(?=节)',lambda m:'第'+refs[m.group(1)],run.text)
        if v!=run.text:run.text=v
# Ordered captions generate a simultaneous map, including references in prose.
tablemap={};figmap={};tc=fc=0
for x in d.paragraphs:
    if x.style.name=='Caption':
        m=re.match(r'表(\d+)',x.text)
        if m:tc+=1;tablemap[m.group(1)]=str(tc)
        m=re.match(r'图(\d+)',x.text)
        if m:fc+=1;figmap[m.group(1)]=str(fc)
for x in d.paragraphs:
    for run in x.runs:
        if run._r.xpath('.//w:drawing'):continue
        run.text=re.sub(r'表(\d+)',lambda m:'表'+tablemap.get(m.group(1),m.group(1)),run.text)
        run.text=re.sub(r'图(\d+)',lambda m:'图'+figmap.get(m.group(1),m.group(1)),run.text)
        # Restore conceptual reference in new overview, old table and figure maps irrelevant there.
setp(23,'本方法将实例分割产生的类别假设，经选择性语义确认转化为可采用的实例判断，再以事件来源连接当前知识状态与后续观测。图1给出信息职责；本章定义输入输出、调用规则、参数选择准则以及知识表示与更新规则。数据数量、训练配置和评价协议见第4章，实际阈值与观察到的效果见第5章。')
for x in d.paragraphs:
    if x.style.name.startswith('Heading'):continue
    for run in x.runs:
        v=run.text.replace('第5.5.4节','第5.6.4节').replace('第5.3—5.4节','第5.3—5.5节').replace('报告3.6四项复核指标','报告第4.6节四项复核指标')
        if v!=run.text:run.text=v
# Style fixes: no excessive manual blank spacers; captions followed by tables stay with them.
framework_new=(ART/'figures/framework_method.png').read_bytes()
d.part.rels[framework_rid].target_part._blob=framework_new
for x in d.paragraphs:
    if x.style.name.startswith('Heading'):x.paragraph_format.keep_with_next=True
    if x.style.name=='Caption' and x.text.startswith('表'):x.paragraph_format.keep_with_next=True

assert sorted(json.dumps([[c.text for c in r.cells] for r in t.rows],ensure_ascii=False) for t in d.tables)==oldtables
assert len(d.inline_shapes)==14
assert {hashlib.sha256(r.target_part.blob).hexdigest() for r in d.part.rels.values() if r.reltype.endswith('/image')}==(oldimages-{framework_old_hash})|{hashlib.sha256(framework_new).hexdigest()}
assert len(d.element.xpath('//m:oMath'))==13
text='\n'.join(x.text for x in d.paragraphs)
assert 'V1' not in text
assert 'Tₚ＝0.02' not in text[text.index('3 方法'):text.index('4 实验设计')]
d.save(OUT);assert sha(SRC)==source_sha
outline=[x.text for x in d.paragraphs if x.style.name.startswith('Heading')]
(ART/'outline.txt').write_text('\n'.join(outline),encoding='utf-8')
(ART/'manuscript_text.txt').write_text(text,encoding='utf-8')
(ART/'audit.json').write_text(json.dumps({'source':str(SRC),'source_sha256':source_sha,'output':str(OUT),'output_sha256':sha(OUT),'tables_unchanged':len(d.tables),'images_preserved':14,'native_equations':13,'table_number_map':tablemap,'figure_number_map':figmap,'new_api_calls':0,'training':False},ensure_ascii=False,indent=2),encoding='utf-8')
print(OUT)
