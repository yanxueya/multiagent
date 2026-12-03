"""Evidence-led manuscript revision with two distinct visual experiments and KG tests."""
from pathlib import Path
from copy import deepcopy
import json,re,hashlib,statistics
from docx import Document
from docx.shared import Inches,Pt
from docx.oxml import OxmlElement
ROOT=Path(__file__).resolve().parents[2]
SRC=ROOT/'paper_experiments/docs/小论文_方法实验结果结构修订稿_20261018.docx'
OUT=ROOT/'paper_experiments/docs/小论文_Ta090双实验与知识状态完善稿_20261019.docx'
ART=ROOT/'artifacts/ta90_analysis_20261019';FIG=ART/'figures'
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
val=load(ART/'validation.json');test=load(ART/'test600.json');kg=load(ART/'kg_recheck.json')
same=load(ROOT/'artifacts/whole_target_ta90_20261019/result.json');assert same['status']=='complete'
d=Document(SRC);old=list(d.paragraphs);tables=list(d.tables);body=d.element.body;kids=list(body);sect=body.sectPr
oldhash={hashlib.sha256(r.target_part.blob).hexdigest() for r in d.part.rels.values() if r.reltype.endswith('/image')}
used=set();oldparas=[];tablemap={};figmap={};tc=fc=0
for el in list(body):
    if el is not sect:body.remove(el)
def put(el):
    assert id(el) not in used;used.add(id(el));body.insert(len(body)-1,el)
def block(a,b,skip=()):
    global tc,fc
    seq=kids[kids.index(old[a]._p):kids.index(old[b]._p)]
    for el in seq:
        if el in [old[i]._p for i in skip]:continue
        put(el)
        for p0 in old[a:b]:
            if p0._p is el:
                if p0.style.name=='Caption':
                    m=re.match(r'表(\d+)',p0.text)
                    if m:tc+=1;tablemap[m[1]]=str(tc);p0.text=re.sub(r'^表\d+',f'表{tc}',p0.text)
                    m=re.match(r'图(\d+)',p0.text)
                    if m:fc+=1;figmap[m[1]]=str(fc);p0.text=re.sub(r'^图\d+',f'图{fc}',p0.text)
                else:oldparas.append(p0)
def p(s,style=None):return d.add_paragraph(s,style)
def h(s,n=2):return p(s,f'Heading {n}')
def eq(s):
    para=p('');m=OxmlElement('m:oMath');r=OxmlElement('m:r');t=OxmlElement('m:t');t.text=s;r.append(t);m.append(r);para._p.append(m)
def tab(title,headers,rows):
    global tc
    tc+=1;p(f'表{tc} {title}','Caption');t=d.add_table(rows=1,cols=len(headers));t.style='Table Grid'
    for c,s in zip(t.rows[0].cells,headers):c.text=str(s)
    for row in rows:
        for c,s in zip(t.add_row().cells,row):c.text=str(s)
    for row in t.rows:
        for c in row.cells:
            for pp in c.paragraphs:
                pp.paragraph_format.space_after=Pt(2)
                for r in pp.runs:r.font.size=Pt(9)
    head=OxmlElement('w:tblHeader');t.rows[0]._tr.get_or_add_trPr().append(head)
    return t
def fig(path,caption):
    global fc
    d.add_picture(str(path),width=Inches(6.1));fc+=1;p(f'图{fc} {caption}','Caption')
def pct(x):return '—' if x is None else f'{100*x:.2f}%'
def frac(n,de):return f'{n}/{de}＝{pct(n/de if de else None)}'
def four(title,rs):
    tab(title,['分析集合','N','正确接受a','错误接受b','正确拒绝c','错误拦截d'],[[name,z['N'],z['a'],z['b'],z['c'],z['d']] for name,z in rs])
def rates(title,rs):
    tab(title,['分析集合','接受精度','正确保留率','错误拦截率','接受覆盖率'],[[name,frac(z['a'],z['a']+z['b']),frac(z['a'],z['a']+z['c']),frac(z['d'],z['b']+z['d']),frac(z['accepted'],z['N'])] for name,z in rs])

block(0,39)
old[36].text='程序按固定V3接口校验响应，并以有效Top-1与YOLO类别是否一致决定接受。模型版本、提示词、输入图像、原始响应及请求时间均保存，用于复现调用和追踪结果。'
sm=same['common_box_results']['all'];z=sm['M2_selective'];med=same['same_candidate_mask_results']['all_medium']
old[3].text=('建筑废弃物分拣需要在识别可靠性、语义复核成本和连续场景的知识维护之间取得平衡。本文提出选择性视觉语言确认与事件驱动知识图谱方法。YOLO11n-seg生成实例掩膜及类别假设，三阈值策略保留候选、调用VLM并直接接受高置信输出；复核只确认同类判断，不修改原类别。知识图谱分别表示长期类别先验、短期实例状态和观测动作事件，并在新证据出现时撤销过期确认、保留历史来源。统一10类后，适配模型C在公开与实验室测试集上的Mask mAP50–95分别为68.52%和92.37%。'
    f'在60张固定图像的共同Box评价中，选择性系统的输出精度为{pct(z["output_precision"]["value"])}，正确识别召回为{pct(z["correct_recognition_recall"]["value"])}；其目标复核分支保留{med["a"]}项正确结果并拦截{med["d"]}项错误，同时拒绝{med["c"]}项正确结果。'
    '验证开发与公开测试候选实验分别评价调用范围和确认能力，资源分析同步报告每图请求时间及输入输出token。知识状态实验包含17组真实RGB变化、3组连续事件序列和83项软件测试。研究表明，语义确认的主要作用是筛选可信接受子集，事件化表示则将当前判断、处理约束与历史依据组织为可查询的状态。')
h('3.3 阈值选择与工作点复核')
p('三个阈值解决不同问题。候选下限Tₚ控制目标发现损失；直接接受下限Tₐ控制跳过语义复核的输出可靠性；复核下限Tᵣ界定值得付出VLM成本的候选范围。参数分析使用验证集，测试阶段保持配置不变。')
h('3.3.1 候选下限',3)
p('设t₀为预测缓存的低分记录门槛，M_d(t)为数据域d在候选门槛t下通过类别无关一对一掩膜匹配覆盖的GT数，δ_d为允许减少的匹配数。选择满足各域损失预算的最大已测门槛。')
eq('Tₚ = max{t ∈ 𝒢ₚ : M_d(t₀) − M_d(t) ≤ δ_d，∀d}')
p('𝒢ₚ是预先列出的有限扫描集合。δ_d用物体个数报告，同时给出相对该域GT数的比例。该约束限制候选遗漏，不表示保留的掩膜均正确；GT只用于离线计算。')
h('3.3.2 直接接受下限',3)
p('在验证集Cᵢ≥Tₚ的固定候选池内确定几何配对，令Yᵢ＝1表示该候选与GT匹配且类别正确，否则为0。对每个候选上界t，计算全部Cᵢ≥t预测的接受精度，不预先排除定位失败候选。')
eq('P_high(t) = Σᵢ 1[Cᵢ ≥ t]Yᵢ / Σᵢ 1[Cᵢ ≥ t]；Tₐ = min{t ∈ 𝒢ₐ : P_high(t) ≥ qₐ}')
p('qₐ是研究设定的直接接受精度目标，不是理论保证；𝒢ₐ是有限候选网格。采用达到目标的最小已测t，旨在兼顾可靠性和直接处理量。报告完整计数及更高门槛的覆盖损失，避免只用一处曲线拐点解释选值。')
h('3.3.3 复核区间的收益与拒绝代价',3)
p('固定Tₐ后，扫描不同r形成复核集合𝒱(r)＝{i:r≤Cᵢ<Tₐ}。令Zᵢ＝1表示接口有效且VLM Top-1与YOLO类别一致。分别统计正确接受a、错误接受b、正确拒绝c和错误拦截d；在完整集合与离线定位有效子集上报告接受精度、正确保留率和错误拦截率。')
eq('P_accept(r) = a/(a+b)；R_correct(r) = a/(a+c)；I_error(r) = d/(b+d)')
p('复核下限不存在无需目标约束的唯一最优值。降低r扩大调用范围，但也可能增加不可辨认候选；提高r减少调用，却放弃部分可确认结果。本文将既定下界作为固定配置，在改变直接接受下限后重新验证上述指标，并报告相邻下界的敏感性，不把某个经验高比例写成唯一最优证明。')
block(54,114)
# Remove a repeated implementation-stage qualification while retaining scientific scope once.
old[92].text='程序校验关系端点及必需关系，限制每个实例的当前候选与当前确认分别至多一条，并将复核事件绑定到最新检测。新观测先撤销旧确认，再据当次证据更新状态；历史检测与复核事件继续保留。迟到或重复响应不得覆盖当前候选。连续序列及反例测试检验这些约束。'
h('4 实验设计',1)
p('实验分为视觉前端评价、两类视觉对照及知识状态验证。整图方案比较检验目标发现与最终输出，候选级路由实验检验语义筛选与调用取舍；二者使用独立的样本清单和评价分母。')
block(116,132,skip=(124,131))
old[129].text='A/B/C在相同公开test 838张、17684个有效GT和实验室test 36张、107个GT上评价，固定类别顺序、数据入口、640输入、batch＝4及软件版本。'
h('4.3 参数开发与样本冻结')
p('候选下限扫描使用公开val 797张图像和实验室val。直接接受下限在完整公开val候选上计算，扫描0.70、0.75、0.80、0.85、0.90、0.95，以95%作为直接接受的开发目标。所有候选以固定掩膜配对确定正误，阈值变化只改变是否接受。')
p('候选记录门槛为0.01，Tₚ扫描0.01、0.02、0.03、0.05。公开域允许匹配GT减少不超过206个，即20608个GT的1%；实验室域要求不增加匹配损失。这是任务容忍预算，不是数据自动推导的常数。Tₚ扫描在各候选池重新做几何匹配；选定入口后，Tᵣ与Tₐ及策略对比固定候选配对。')
p('目标复核的验证诊断使用700项真实V3响应，来自597张图像。该面板按0.30—0.40、0.40—0.50、0.50—0.60、0.60—0.70、0.70—0.80、0.80—0.85、0.85—0.90七层各取100项，并在抽样前进行预测掩膜去重和代理图像簇分散；没有尺寸或触边剔除。它用于比较路由规则及条件语义能力，不按700项的原始比例估计自然候选总体。')
p('主配置保留Tₚ和Tᵣ，提高Tₐ后补齐新增复核区间。验证结果用于解释工作点，公开test用于固定配置评价。测试语料曾用于前期研究，因此该扩展是既有测试语料上的固定方案复评，不作为新的外部独立验证。')
h('4.4 两类视觉对照')
h('4.4.1 同图三方案比较',3)
p('固定60张图像、1052个原始GT实例，对比常规YOLO、直接整图VLM和选择性YOLO＋VLM。公开test按来源占比分配48张，实验室test取12张；各层按固定哈希排序选取，清单不随识别结果改变。主结果对60张整体汇总，不以来源分层结果替代主要结论。')
tab('同图三方案的职责与共同评价',['方案','输入和输出','控制与评价'],[
 ['M0 常规YOLO','原图→掩膜和类别；conf＝0.25','固定模型C、640输入、NMS和候选上限'],
 ['M1 整图VLM','原图→全部可辨认目标的框与类别','共享10类描述；整图任务适配输出objects列表'],
 ['M2 选择性YOLO＋VLM','YOLO候选→按阈值直接接受、同类确认或待复核','掩膜始终来自YOLO；不修改类别；报告最终接受输出']])
p('VLM不生成掩膜，故三方案共同评价采用Box IoU≥0.50的一对一几何匹配，再核对类别。每个方法在最终输出集合上配对，适用于比较图像处理结果；不能用它替代YOLO标准Mask mAP。另在固定候选掩膜配对下统计复核造成的接受和拒绝，以区分重配对效应与实际语义筛选。')
p('目标级输入保持两张图：原图以洋红色轮廓定位目标，局部图在其边界框四周外扩30%，保留RGB纹理及部分背景。VLM不接收YOLO类别、分数或GT。模型为qwen3.8-max，temperature＝0，关闭思考模式；目标响应上限1536 token，整图响应上限16384 token。提示词及接口见附录A。')
h('4.4.2 候选级路由消融与测试',3)
p('验证阶段在同一700项及相同响应上比较：YOLO全部接受；R1逐目标全复核；R2按三阈值选择性确认；以及改变单个路由边界的参照。该实验检验调用规则，不重复进行整图识别。面板最高分小于0.90，因而Ta＝0.90时R1与R2的差别仅来自低分路由；高分直通的自然总体证据由完整val扫描提供。')
tm=load(ROOT/'artifacts/threshold_ta90_test600_20261019/manifest.json')
p(f'公开test从固定模型C的838张预测中，按六个置信层各取100项，共600项、{test["images"]}张图像。前四层沿用已有400项清单，新增0.80—0.85、0.85—0.90两层。选择依据为固定盐值、文件名和候选编号的SHA-256排序，不读取GT、类别正确性、尺寸或来源。全部样本按实际V3输入重新校验请求哈希，仅复用完全一致的响应。')
tab('公开测试复核区间的抽样清单',['置信层','总体候选Nₕ','抽样nₕ','纳入概率nₕ/Nₕ','扩展系数Nₕ/nₕ'],[[s['band'],s['population'],s['sample'],f'{s["sample"]}/{s["population"]}',f'{s["population"]/s["sample"]:.2f}'] for s in tm['strata']])
p('面板中包含定位失败、触边、小目标和细长物体；不存在调用前使用GT的掩膜合格筛选。离线定位有效子集仅用于解释语义能力。各层样本比例不同于总体比例，故完整测试系统结果通过分层扩展估计，并与直接接受分支的全集计数合并；该扩展只用于总体估计，不用于加权选择阈值。')
p('同图60张与公开测试600项中有34个目标请求输入相同。两者回答不同问题，但不是彼此独立的重复验证；结果分别报告，不合并样本量或累计显著性证据。')
h('4.5 知识状态实验设计')
p('知识状态实验回答三个具体问题：新证据推翻旧判断时能否撤销当前确认；再次确认后能否同时查询当前结论与旧依据；场景中目标移除后能否把任务状态变化连接到前后观测。视觉识别准确率与这些状态维护问题分别评价。')
h('4.5.1 连续事件输入与观测点',3)
p('固定一个物体身份，按四个场景输入八个处理步骤：Scene 0提出候选并得到同类确认；Scene 1产生新假设，随后出现分歧或无效响应，并安排重新观测；Scene 2产生新检测并重新确认；Scene 3输入目标移除观测。每一步记录候选类别、当前确认、识别状态、任务状态和可查询的事件来源。使用三组预设输入检验不同冲突，不将模拟响应计入VLM识别结果。')
tab('连续知识状态实验的三组输入',['序列','冲突情形','检验内容'],[['木材与金属','木材已确认，新观测提出金属但复核不支持；重新观测后确认木材','旧确认撤销，历史仍在，当前确认唯一'],['软硬塑料','已确认硬塑料，新YOLO提出软塑料，先分歧后获得同类确认','新确认只能对应当次假设，VLM不直接改旧类别'],['瓷砖与矿物骨料','新观测后出现无效复核响应，随后重新观测确认瓷砖','调用失败不能沿用过期确认，任务状态等待新证据']])
h('4.5.2 记录模型对照与查询',3)
p('模型A保存当前类别、确认状态、任务状态、场景和最新来源；模型B采用本文事件知识状态表示。两者执行相同的正确状态更新规则，输入顺序完全一致。首先比较每一步当前状态是否一致，再查询“此前为何接受、何时撤销、什么新证据支持当前确认”。A的单值字段可以保证当前状态正确；B的预期增量是保留完整来源链及显式关系约束。此对照评价信息保留方式，而非图数据库相对关系数据库的性能。')
h('4.5.3 真实观测与约束反例',3)
p('真实应用案例使用17组固定视角640×480 RGB前后帧，其中16组为人工移除一个指定目标、1组为出现方向对照。目标对应由目检指定，检查变化事件、任务状态和前后图像引用是否一致。另对错误关系端点、缺失必需关系、重复确认、迟到响应及场景链成环等输入进行软件测试，要求拒绝非法更新且不破坏已有状态。软件分支测试、模拟序列和真实RGB案例分别报告样本量。')
h('4.6 评价指标与计算口径')
tab('评价单位与分子分母',['问题','指标','分子与分母'],[['整图方案识别','输出精度T/D；正确识别召回T/G','D：最终输出实例数；T：匹配且同类数；G：GT总数'],['候选语义确认','接受精度a/(a+b)','a正确接受；b错误接受'],['正确结果保留','正确保留率a/(a+c)','c为被暂缓的原正确候选'],['错误拦截','错误拦截率d/(b+d)','d为被暂缓的原错误候选'],['选择性风险','风险b/(a+b)；覆盖率(a+b)/N','N＝a+b+c+d；无接受时风险未定义'],['知识状态','状态一致数/检查点数；历史证据可查询性','模拟、真实观测与软件反例分别计数']])
p('候选级评价先在C≥Tₚ的全候选池中进行类别无关Mask IoU≥0.50一对一匹配并固定配对。掩膜按320×320栅格计算。路由候选实验采用既有最大匹配数实现，整图实验的固定候选诊断进一步最大化IoU总和；各实验内部所有策略共享同一评价键，不跨实验相加正确数。定位失败的接受项在完整口径中记为错误。')
eq('R = b/(a+b)，Coverage = (a+b)/N，CorrectRetention = a/(a+c)，ErrorInterception = d/(b+d)')
p('风险—覆盖率图分别对纯YOLO按置信度排序，以及VLM确认后的候选按原置信度排序，扫描保留前缀。星号标记不附加新截断的实际确认结果。该图显示拒绝代价和语义筛选效果，不产生第四个部署阈值。相同正确保留数的YOLO参照仅是离线分析，不使用GT参与运行时选择。')
eq('â_review = Σₕ(Nₕ/nₕ)aₕ；b̂_review = Σₕ(Nₕ/nₕ)bₕ；P̂_system = (a_high+â_review)/(N_high+â_review+b̂_review)')
p('下标h表示置信层；aₕ、bₕ是样本内正确和错误接受数，Nₕ、nₕ是总体及样本数。a_high和N_high来自高置信分支全集。带帽量为抽样估计，不能写成已经逐个调用的整数计数。图像内候选相关，本文不把逐候选比例区间当成独立场景的不确定性。')
p('由于完整预测缓存已有离线GT配对，原正确总数和原错误总数可以直接统计。系统正确保留率用估计的正确接受数除以这一已知正确总数；暂缓正确数由总正确数减去正确接受估计得到。错误拦截同理，避免不同配置因分层估计波动而使用不同的原正确总数。')
p('资源指标报告每图调用次数、累计API请求耗时和输入/输出token均值及标准差，并列出接口有效率与usage覆盖数。请求耗时从发送到响应结束，包含网络与服务排队；多次请求耗时之和是串行等价成本，不是并发墙钟时间。复用缓存保留原请求时间与usage，复用本身不是零成本推理。')
h('5 结果',1)
block(174,179)
old[175].text='依据第4.2节的验证集选权重流程，固定A、B和C后在同一测试集评价。表中分别报告公开域与实验室域的实例分割指标。'
h('5.2 验证集阈值结果')
h('5.2.1 候选保留预算',3)
p('Tₚ从0.01提高到0.02时，公开val候选由40245降至35424，减少4821项；匹配GT由19272降至19133，减少139项。该损失为139/20608＝0.67个百分点的GT覆盖。0.03损失220项，超过206项预算；实验室在0.01和0.02均匹配90/92个GT。因此选择0.02。小物体、触边物体和细长目标仍保留在标注与候选评价中，被排除的预测不全是背景。')
tab('候选下限扫描及定位覆盖预算',[c.text for c in tables[14].rows[0].cells],[[c.text for c in r.cells] for r in tables[14].rows[1:]])
h('5.2.2 直接接受下限',3)
tab('公开val完整候选的直接接受结果',['Tₐ','接受数','正确数','错误数','接受精度'],[[r['ta'],r['N'],r['a'],r['b'],frac(r['a'],r['N'])] for r in val['census']])
p('在所测网格中，0.90是第一个使完整高置信输出精度达到95%目标的门槛。0.80对应12836/13905＝92.31%，0.90对应8652/8913＝97.07%；错误直接输出由1069降至261。提高门槛使4992项从直接接受转入复核，其中4184项原本正确、808项原本错误，因此最终收益仍取决于VLM能否拦截错误并保留正确项。0.95虽进一步提高精度，却只直接接受1831项，覆盖损失明显。')
fig(FIG/'ta_selection.png','直接接受下限的验证依据。左图为完整高置信输出精度及原始计数，右图为直接输出与错误数；虚线95%为开发目标，竖线标记0.90。')
h('5.2.3 复核下限及路由对照',3)
rs=[r for r in val['scans'] if r['ta']==.9 and r['scope']=='localized']
tab('Ta＝0.90时复核下界的条件诊断',['Tᵣ','定位有效数','正确/接受','正确保留','错误拦截'],[[r['tr'],r['N'],frac(r['a'],r['accepted']),frac(r['a'],r['a']+r['c']),frac(r['d'],r['b']+r['d'])] for r in rs])
p('本轮固定Tᵣ＝0.40。定位有效子集中，确认精度为263/272＝96.69%；Tᵣ＝0.30也达到283/294＝96.26%。因此数据支持0.40为可解释的固定工作点，但不支持它是新的唯一最优下界。0.30会增加100次面板调用并保留更多正确结果，应根据复核预算另行取舍；本文不依据test结果更改该值。')
fig(FIG/'tr_validation.png','同一验证面板上的复核下界敏感性。完整候选与定位有效诊断分别展示；右图显示提高下界也会减少正确接受数。')
names={'YOLO_all':'YOLO全部接受','R1_all_target':'R1全量目标复核','R2_three_threshold':'R2三阈值（0.40—0.90）','R2_lower_03':'下界0.30参照','R2_upper_08':'上界0.80参照'}
tab('验证700项上的路由消融',['策略','VLM调用','a/b/c/d','接受精度','覆盖率'],[[names[r['method']],r['calls'],f'{r["a"]}/{r["b"]}/{r["c"]}/{r["d"]}',frac(r['a'],r['accepted']),frac(r['accepted'],r['N'])] for r in val['ablation']])
p('后续同图与公开测试采用Tₚ＝0.02、Tᵣ＝0.40、Tₐ＝0.90。该组合是本轮固定评价配置；0.80作为上界对照保留，不将两种配置的响应数和输出数混写。')
p('R1与Ta＝0.90的R2在共同0.40—0.90区间逐项使用同一响应；差异仅来自0.30—0.40的100项被R2暂缓。因面板没有0.90以上目标，该表不能量化完整系统高置信直通的省调用比例。完整val扫描和公开test总体计数用于补足这一信息，而不将不同分母混合为一个精度。')
four('验证集实际复核区间的固定候选计数',[(('全部候选' if r['scope']=='all' else '离线定位有效'),r) for r in val['scans'] if r['ta']==.9 and r['tr']==.4])
rates('验证集复核区间的完整与条件指标',[(('全部候选' if r['scope']=='all' else '离线定位有效'),r) for r in val['scans'] if r['ta']==.9 and r['tr']==.4])
h('5.3 同图三方案比较')
tab('60张同图方案结果，统一Box IoU50',['方法','输出D','匹配M','正确T','精度T/D','召回T/1052'],[[name,sm[m]['D'],sm[m]['M'],sm[m]['T'],frac(sm[m]['T'],sm[m]['D']),frac(sm[m]['T'],1052)] for m,name in [('M0_0.25','YOLO conf＝0.25'),('M1_whole_VLM','整图VLM'),('M2_selective','三阈值YOLO＋VLM')]])
p(f'三阈值方法的正确输出为{z["T"]}个，纯YOLO为912个。精度变化反映输出筛选，而不是增加正确物体总数。整图VLM需要自行定位所有目标，其框召回与类别准确性共同影响结果；目标复核则沿用YOLO几何，只决定原类别是否采用。')
p('与Ta＝0.80的同图配置相比，提高到0.90新增219次目标复核，最终错误输出减少7个，正确输出减少37个；精度由95.07%提高到95.64%，正确识别召回由80.61%降到77.09%。因此0.90满足更严格的直接接受要求，但在这一面板上并非低代价的整体改进。')
fig(FIG/'same60_comparison.png','固定60张图像的输出精度与正确识别召回；同时呈现接受精度和遗漏代价。')
for iid,label in [('I001','CODD示例'),('I049','实验室示例')]:fig(FIG/f'example_{iid}.png',f'{label}的同图三方案输出。左为常规YOLO掩膜与类别，中为整图VLM框与类别，右为Ta＝0.90的最终接受结果。示例沿用原冻结清单，不按收益重新选图；全60张逐图结果另存。')
four('同图实验复核分支的固定掩膜配对计数',[(name,same['same_candidate_mask_results'][key]) for name,key in [('全部调用候选','all_medium'),('离线定位有效','all_medium_localized')]])
rates('同图复核分支的收益与拒绝代价',[(name,same['same_candidate_mask_results'][key]) for name,key in [('全部调用候选','all_medium'),('离线定位有效','all_medium_localized')]])
fig(FIG/'same60_risk_coverage.png','同图实验中VLM分支的风险—覆盖率。星号是实际确认规则，定位有效图只解释条件语义能力，不表示调用前使用GT筛选。')
p('在完整440项调用候选内，同样保留243项正确结果时，YOLO置信度前缀产生35项错误，VLM确认产生39项错误；后者没有占优。定位有效340项中，同样保留243项正确结果时，两者错误数为10与2。该差异表明语义确认的条件作用明确，但定位失败仍阻碍其在完整候选上的优势，不能只展示99.18%的条件精度。')
h('5.3.1 调用成本',3)
manifest=load(ROOT/'artifacts/whole_target_ta90_20261019/manifest.json');costrows=[]
for task,label in [('whole','整图VLM'),('target','目标级复核')]:
    per=[];responses=[]
    for im in load(ROOT/'artifacts/whole_target_ta90_20261019/evaluation_key.json')['images']:
        its=[i for i in manifest['items'] if i['task']==task and i['image_id']==im['id']]
        recs=[load(ROOT/'artifacts/whole_target_ta90_20261019/responses_qwen'/f'{i["id"]}.json') for i in its];responses+=recs
        per.append([len(recs),sum(r.get('seconds',0) for r in recs),sum(r.get('raw',{}).get('usage',{}).get('prompt_tokens',0) for r in recs)/1000,sum(r.get('raw',{}).get('usage',{}).get('completion_tokens',0) for r in recs)/1000])
    stats=[f'{statistics.mean(x):.2f} ± {statistics.stdev(x):.2f}' for x in zip(*per)]
    costrows.append([label,*stats]);cst=same['costs']['all'][task]
    p(f'{label}记录{cst["recorded_requests"]}次请求，接口有效{cst["completed"]}次，已记录usage为{cst["usage_coverage"]}次；缺失usage不按零计费。')
tab('同图实验每图资源开销，均值±标准差',['方法','调用/图','请求耗时s/图','输入千token/图','输出千token/图'],costrows)
p('纯YOLO本地batch＝1计时为28.78±5.16 ms/图，采用同图面板的已测记录。上表云端累计请求时间与本地模型时间属于不同执行阶段，不相加为并发端到端周期。低调用数不必然代表低token量：目标级复核每次发送原图和裁剪图，须同时报告调用、时间及token。')
h('5.4 固定阈值的公开测试候选结果')
four('公开test 600项的候选级确认', [('全部600项',test['scopes']['all']),('离线定位有效子集',test['scopes']['localized'])])
rates('公开test确认指标的完整计算', [('全部600项',test['scopes']['all']),('离线定位有效子集',test['scopes']['localized'])])
tab('六层测试结果的分子分母',['置信层','a/b/c/d','精度a/(a+b)','正确保留a/(a+c)','错误拦截d/(b+d)'],[[band,f'{r["a"]}/{r["b"]}/{r["c"]}/{r["d"]}',frac(r['a'],r['accepted']),frac(r['a'],r['a']+r['c']),frac(r['d'],r['b']+r['d'])] for band,r in test['strata'].items()])
fig(FIG/'test600_risk_coverage.png','公开测试候选的接受风险与覆盖。完整600项与定位有效子集分开；图为分层样本的描述性结果，非自然候选总体曲线。')
p('同样保留276项正确结果时，完整600项中的YOLO置信度前缀有62项错误，VLM确认有84项错误；VLM在这一完整集合上未优于置信度筛选。定位有效422项中，相同正确保留数下错误从20项减至10项。两种结果共同说明语义复核的条件作用与完整流程的定位限制，不支持总体性能全面优于纯YOLO。')
e=test['population_estimate']
tab('公开测试总体的分层扩展估计',['Tₐ','正确接受估计','错误接受估计','精度','覆盖率','复核候选数'],[[r['ta'],f'{r["a"]:.2f}',f'{r["b"]:.2f}',pct(r['precision']),pct(r['coverage']),r['calls']] for r in test['threshold_comparison']])
p(f'在C≥0.02的{e["n"]}项自然候选中，Ta＝0.90直接接受{e["direct"]}项，其中{e["direct_correct"]}项正确；需要复核{e["calls"]}项。本研究实际调用的是分层600项，而非完整复核总体。分层扩展后的接受精度估计为{e["a"]:.2f}/({e["a"]:.2f}+{e["b"]:.2f})＝{pct(e["precision"])}，覆盖率为{pct(e["coverage"])}。该估计与完整逐项调用结果有区别，不据此宣称总体收益已获统计稳定性证明。')
p('0.80参照与0.90配置使用相同提示词、同一预测缓存及同一批可用响应；改变的只是路由。比较因此检验提高自动接受下限造成的接受错误和覆盖变化，不把云端模型版本或重新抽样差异解释为阈值效果。')
p('总体估计中，Ta提高后精度由90.77%升至92.15%，覆盖率由55.17%降至52.86%；预计错误输出减少259.76项，正确输出减少373.83项。需要复核的候选由4108增至7835，增加90.72%。该结果支持更严格接受与更高成本之间的取舍，尚不足以把0.90称为成本最优配置。')
cst=test['cost'];p(f'600项测试响应中，接口有效{cst["completed"]}项；{cst["usage_coverage"]}项有usage，总输入{cst["known_input_tokens"]:,} token、输出{cst["known_output_tokens"]:,} token。单次请求耗时中位数{cst["seconds_median"]:.2f}s、P95为{cst["seconds_p95"]:.2f}s。失败响应按暂缓处理并保留在分母中。')
h('5.5 知识状态维护与应用结果')
h('5.5.1 真实响应和RGB变化',3)
p('一条有效同类响应和一条有效分歧响应分别生成accepted与review_required，并可回查检测类别、VLM答案及请求来源。它们验证输入到状态的映射，不另计为识别准确率样本。17组RGB变化中，16组变化方向符合参考，包含移除15/16与出现1/1。事件记录连接指定目标、前后场景和原图引用，支持查询任务状态变化的观测依据。')
for i in [257,258,268,269]:
    if old[i]._p.xpath('.//w:drawing'):put(old[i]._p)
    elif old[i].style.name=='Caption':p(old[i].text.replace('图9','图'+str(fc+1)).replace('图10','图'+str(fc+1)),'Caption');fc+=1
tab('真实场景快照支持的知识查询',[c.text for c in tables[30].rows[0].cells],[[c.text for c in r.cells] for r in tables[30].rows[1:]])
p('真实RGB实验采用人工单目标移除，没有机器人执行事件；目检提供跨帧目标对应，且未包含充分的保持存在负例。该结果检验给定对象的变化记录与状态查询，不等同于抓取成功率或自动移除误报率。')
h('5.5.2 连续冲突与重新确认',3)
fig(ROOT/'artifacts/selective_risk_kg_sequences_20261016/knowledge_state_timeline.png','三组连续事件序列的状态变化。每格依次显示当前确认类别、识别状态和任务状态；冲突时撤销当前确认，重新确认后建立新依据，历史事件继续保留。')
p('三个案例共24个处理检查点，A与B当前状态24/24一致，说明普通记录模型也能维护正确的当前状态。B同时保存24个事件，三组案例均能追溯最初确认、冲突来源与重新确认依据。其增量在于历史可查询和更新契约，而非把A设计成错误状态模型。')
tab('同输入记录模型对照',['查询或检查','当前记录A','事件知识状态B'],[['当前类别与任务状态','24个检查点可查询','24/24与A一致'],['当前确认唯一','单值字段及同样状态规则','当前关系数量与状态契约'],['冲突前的确认依据','覆盖后不再保存完整来源','三组均保留历史检测及复核事件'],['冲突为何导致撤销','只能见当前状态与最新来源','可查询新检测、分歧事件与目标'],['重新确认依据','保留最新来源','与对应Scene和DetectionEvent绑定'],['代价','记录较少','需保存事件、关系并执行完整性校验']])
h('5.5.3 关系契约与软件验证',3)
tab('知识状态验证结果',['验证内容','结果','检验单位'],[['连续案例状态一致','24/24','3案例×8检查点'],['历史确认保留、当前无冲突','3/3案例符合','连续输入场景'],['软件测试','83通过，0失败，0错误','测试函数，非物理试验'],['关系端点组合','3380组合，其中30合法','类型矩阵枚举'],['真实RGB变化','移除15/16；出现1/1','指定目标前后图像对']])
p('反例包括错误端点、缺失引用、重复当前确认、待复核状态残留确认、迟到及重复复核、缺少规划场景，以及线性场景链分支或成环。程序拒绝非法更新并保持既有状态。完整83项测试复查通过；原五类确定性场景的50次回放另保留为软件回归记录，不累加到真实案例样本量。')
p('这些结果支持“当前状态可用、旧证据可查、更新过程受约束”的设计目标。比较针对信息保留与接口契约，关系数据库加事件表及约束也能实现同类能力；本文未比较数据库查询速度，也未验证在线Neo4j并发事务或真实机械臂闭环。')
h('6 讨论',1)
h('6.1 语义确认提高的是接受可靠性')
p('只确认、不改类的VLM无法增加固定候选池中的正确实例总数，其价值是尽量拦截错误并保留正确判断。高精度必须与正确保留率和覆盖率共同解释。整图方案比较说明目标定位与语义判断的职责差别；同候选实验则控制YOLO输入，直接检查语义复核的筛选效果。二者互补，不能把整图VLM的发现不足当成目标复核一定有效的证明。')
p('完整候选与定位有效子集之间的差异说明定位仍是瓶颈。VLM同类确认不证明掩膜完整、纯净或可抓取，也不能修复漏检和错误边界。当前系统不增加GT依赖的运行时质量门槛；条件子集只用于归因，完整结果保留无效候选带来的代价。')
h('6.2 阈值对应不同的工程取舍')
p('Tₚ以可计数的目标覆盖损失约束候选规模；Tₐ以验证集高置信完整输出精度约束直接采用；Tᵣ控制进一步复核的投入。提高Tₐ扩大调用区间，但是否划算必须看原错误被拦截多少、原正确被误拒多少及API成本。有限网格和固定下界给出可复现配置，不构成连续参数空间的全局最优证明。')
h('6.3 知识图谱的应用意义与范围')
p('三层知识表示将类别处理先验、当前对象和事件证据分开。类别被接受后，程序仍需读取处理边界与任务状态；新观测造成冲突时，旧确认失效而历史仍可查询。真实RGB案例说明图像变化能进入该表示，连续案例和反例测试说明状态更新能遵守契约。其工程作用是为后续单目标决策提供可追溯的当前事实，而非通过存入图数据库再次提高视觉精度。')
p('结果受原始GT错误、重复物体、图像内相关、固定语料和云端接口变化影响。600项是分层候选数，不是600个独立场景；总体扩展估计需要后续新场景验证稳定性。RGB动作案例中的人工对应与单目标移除不代表自动跟踪、深度几何或机器人操作已经实现。下一步应在冻结方案下补充新的连续场景和真实执行反馈，而不是继续根据当前test选择阈值。')
h('7 结论',1)
p(f'本文建立了面向建筑废弃物的选择性视觉确认和事件知识状态流程。模型C在两个测试域保持可用的实例分割性能；在固定60张图像中，三阈值方案达到{pct(z["output_precision"]["value"])}的输出精度和{pct(z["correct_recognition_recall"]["value"])}的正确识别召回。该收益体现为可靠接受与暂缓处理的取舍，不是对YOLO类别和掩膜的直接修正。验证开发和固定测试候选实验分别报告阈值依据、错误拦截、正确保留及调用成本。三组连续知识状态案例和关系契约测试进一步验证当前确认撤销、重新确认与历史证据保留，为后续单目标操作提供可查询的状态依据。')
block(293,325)
block(332,347)
old[332].text='附录B 知识表示字段及实现范围'
for idx in [338,341,344]:old[idx].text=old[idx].text.replace('C.','B.',1)
# Preserve every previously reviewed illustration, with old configurations clearly separated.
h('附录C 已有图件与配置对照',1)
p('下列图件保留此前已绘制的可视化证据。含0.80数值、旧样本数量或11类标签的图只对应原配置，不作为本轮Ta＝0.90定量结果；正文更新图及表给出本轮结果。保留图件用于追溯展示内容，开发流水账与旧失败方案不进入主文论证。')
si=1
for idx,pp in enumerate(old):
    if pp._p.xpath('.//w:drawing') and id(pp._p) not in used:
        put(pp._p);si+=1
        caption=old[idx+1].text if idx+1<len(old) and old[idx+1].style.name=='Caption' else '此前保存的图形证据'
        p(f'补充图S{si} 原配置图件。'+re.sub(r'^(补充)?图\w+\s*','',caption),'Caption')
h('附录D 当前配置的补充同图展示',1)
for iid in ['I023','I046']:fig(FIG/f'example_{iid}.png',f'冻结示例{iid}的Ta＝0.90三方案对照。显示所有最终输出，不用人工筛选改善图面。')
# Repair references only inside retained original narrative.
for pp in oldparas:
    if pp._p.getparent() is None:continue
    for run in pp.runs:
        if run._r.xpath('.//w:drawing'):continue
        t=run.text
        t=re.sub(r'表(\d+)',lambda m:'表'+tablemap.get(m[1],m[1]),t)
        t=re.sub(r'图(\d+)',lambda m:'图'+figmap.get(m[1],m[1]),t)
        t=t.replace('第5.6.4节','第5.5.2—5.5.3节').replace('第5.6节','第5.5节').replace('第5.3—5.5节','第5.3—5.4节')
        t=t.replace('附录C','附录B')
        if t!=run.text:run.text=t
for pp in d.paragraphs:
    if pp.style.name.startswith('Heading'):pp.paragraph_format.keep_with_next=True
    if pp.style.name=='Caption' and pp.text.startswith('表'):pp.paragraph_format.keep_with_next=True
    if pp._p.xpath('.//w:drawing'):pp.paragraph_format.keep_with_next=True
newhash={hashlib.sha256(r.target_part.blob).hexdigest() for r in d.part.rels.values() if r.reltype.endswith('/image')}
assert oldhash<=newhash
assert kg['tests']==83 and kg['errors']==kg['failures']==0
text='\n'.join(p.text for p in d.paragraphs)
assert 'V1' not in text
d.save(OUT)
(ART/'manuscript_text.txt').write_text(text,encoding='utf-8')
(ART/'manuscript_audit.json').write_text(json.dumps(dict(source=str(SRC),output=str(OUT),tables=len(d.tables),inline_images=len(d.inline_shapes),old_image_blobs_retained=len(oldhash),equations=len(d.element.xpath('//m:oMath')),thresholds=dict(tp=.02,tr=.4,ta=.9),test_protocol='six confidence strata, 100 each; previously used test corpus',kg_recheck=kg),ensure_ascii=False,indent=2),encoding='utf-8')
print(OUT)
