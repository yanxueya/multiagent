"""Update the complete manuscript, retaining .02/.40/.80 and auditable counts."""
from pathlib import Path
from copy import deepcopy
import hashlib, json, re, statistics
from docx import Document
from docx.shared import Inches, Pt
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/'artifacts/ta80_revision_20261019';FIG=ART/'figures'
SRC=ROOT/'paper_experiments/docs/小论文_Ta090双实验与知识状态完善稿_20261019.docx'
OUT=ROOT/'paper_experiments/docs/小论文_040080阈值依据与知识图谱演化图完善稿_20261019.docx'
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def pct(x):return '—' if x is None else f'{100*x:.2f}%'
def frac(a,b):return f'{a}/{b}＝{pct(a/b if b else None)}'
val=load(ART/'validation.json');test=load(ART/'test400.json');same=load(ART/'result.json')
vmanifest=load(ROOT/'artifacts/v3_eligibility_validation_sample_20260928/manifest.json')
vsummary=load(ROOT/'artifacts/v3_eligibility_validation_sample_20260928/summary.json')
d=Document(SRC);original_paras=list(d.paragraphs)
original_caption={id(p._p):p.text for p in original_paras if p.style.name=='Caption'}
anchor=None
def place(el):
    if anchor is not None:anchor.addprevious(el)
def p(s,style=None):
    x=d.add_paragraph(s,style);place(x._p);return x
def h(s,n=2):return p(s,f'Heading {n}')
def eq(s):
    para=p('');m=OxmlElement('m:oMath');r=OxmlElement('m:r');t=OxmlElement('m:t');t.text=s;r.append(t);m.append(r);para._p.append(m)
def tab(title,headers,rows):
    p('表AUTO '+title,'Caption');t=d.add_table(rows=1,cols=len(headers));t.style='Table Grid';place(t._tbl)
    for c,s in zip(t.rows[0].cells,headers):c.text=str(s)
    for row in rows:
        for c,s in zip(t.add_row().cells,row):c.text=str(s)
    for i,row in enumerate(t.rows):
        for c in row.cells:
            pr=c._tc.get_or_add_tcPr();sh=OxmlElement('w:shd');sh.set(qn('w:fill'),'E7EDF3' if i==0 else 'FFFFFF');pr.append(sh)
            for pp in c.paragraphs:
                pp.paragraph_format.space_after=Pt(3)
                for r in pp.runs:r.font.size=Pt(9);r.font.bold=i==0
    head=OxmlElement('w:tblHeader');t.rows[0]._tr.get_or_add_trPr().append(head)
    return t
def fig(path,caption):
    x=d.add_picture(str(path),width=Inches(6.1));place(x._inline.getparent().getparent().getparent());p('图AUTO '+caption,'Caption')
def four(title,rs):tab(title,['分析集合','N','正确接受a','错误接受b','正确暂缓c','错误暂缓d'],[[name,z['N'],z['a'],z['b'],z['c'],z['d']] for name,z in rs])
def rates(title,rs):tab(title,['分析集合','接受精度','正确保留率','错误拦截率','接受覆盖率'],[[name,frac(z['a'],z['a']+z['b']),frac(z['a'],z['a']+z['c']),frac(z['d'],z['b']+z['d']),frac(z['accepted'],z['N'])] for name,z in rs])
def section(start,end,write):
    global anchor
    ps=d.paragraphs;a=next(p0._p for p0 in ps if p0.text==start);b=next(p0._p for p0 in ps if p0.text==end)
    el=a
    while el is not b:
        nxt=el.getnext();el.getparent().remove(el);el=nxt
    anchor=b;write();anchor=None

def methods():
    h('3.3 阈值依据与联合取舍')
    p('候选下限Tₚ决定哪些预测进入后续流程；复核下限Tᵣ与直接接受下限Tₐ共同决定哪些候选值得调用VLM。三个参数的选择目标不同：Tₚ限制额外遗漏；Tᵣ和Tₐ在错误输出、正确结果保留及调用量之间作出取舍。研究采用有限网格的经验工作点，不把某个累计比例越过95%写成数学最优条件。')
    h('3.3.1 候选下限的定位覆盖预算',3)
    p('以低分缓存入口t₀为参考，M_d(t)表示数据域d中采用候选门槛t时，类别无关一对一掩膜配对覆盖的GT物体数；δ_d为该域允许额外损失的物体个数。选择满足各域预算的最大已测t。')
    eq('Tₚ = max{t ∈ 𝒢ₚ : M_d(t₀) − M_d(t) ≤ δ_d，∀d}')
    p('𝒢ₚ为有限候选门槛集合，d为公开域或实验室域。预算由任务设定并用整数说明，不是模型自动学习的常数。Tₚ扫描时各候选池重新配对以计算定位覆盖；确定Tₚ后，后续策略共用固定候选与固定GT对应关系。')
    h('3.3.2 上下界的共同评价口径',3)
    p('在Tₚ以上的固定候选集合Ω中，候选i的YOLO最终置信度为Cᵢ。Yᵢ＝1表示该候选与GT有效配对且类别相同，否则Yᵢ＝0。Aᵢ＝1表示VLM接口输出有效且Top-1类别与YOLO相同；不同类、unknown或失败均令Aᵢ＝0。系统是否接受原YOLO类别用Uᵢ表示。')
    eq('Uᵢ(Tᵣ,Tₐ) = 1[Cᵢ ≥ Tₐ] + 1[Tᵣ ≤ Cᵢ < Tₐ] Aᵢ')
    p('两个指示项互斥，因此Uᵢ只能为0或1；1[条件]表示条件成立取1，否则取0。YOLO类别不因VLM答案被替换。对同一个Ω计算正确接受、错误接受、正确暂缓与错误暂缓，避免不同阈值各用一个不同的评价分母。')
    eq('a = ΣᵢYᵢUᵢ；b = Σᵢ(1−Yᵢ)Uᵢ；c = ΣᵢYᵢ(1−Uᵢ)；d = Σᵢ(1−Yᵢ)(1−Uᵢ)')
    eq('P = a/(a+b)；K = a/(a+c)；I = d/(b+d)；Q = Σᵢ1[Tᵣ ≤ Cᵢ < Tₐ]')
    p('P为接受精度，K为原正确结果保留率，I为错误拦截率，Q为所需调用数。同一固定集合下a+c和b+d不随策略改变。仅在复核区间内计算时，应另行声明分母为调用候选，不能把分支指标当成完整系统指标。')
    h('3.3.3 新增区间的边际分析',3)
    p('降低Tᵣ把原本暂缓的低分目标送入VLM；其收益是新增的正确接受，其代价是新增的错误接受和调用。新增区间中仍被暂缓的错误原本就未自动输出，不能再次计为扩展调用带来的新增错误拦截。提高Tₐ则把原本直接接受的目标转入复核；其收益是被拦截的原错误，其代价是被拒绝的原正确和额外调用。两个边界须按各自改变的决策解释。')
    p('选择时同时列出P、K、I、Q及整数计数，剔除被其他配置全面占优的方案，再根据任务对正确保留和成本的要求选取工作点。没有预先指定最低正确保留率或调用预算时，不强行推导唯一最优值，也不加入任意加权总分。本文保留已有工作点，并以相邻上下界作为验证敏感性对照；测试数据用于固定配置复评。')
    p('高置信直通精度P_high(t)也需要报告，但它只描述跳过VLM的分支。复核区间扩大后累计确认精度可能因加入较容易的高分目标而上升，不能据此认定低分区间同样可靠。95%不作为本研究上下界的硬选择条件。')
section('3.3 阈值选择与工作点复核','3.4 面向连续观测的三层知识表示',methods) if any(x.text=='3.4 面向连续观测的三层知识表示' for x in d.paragraphs) else None

# Locate actual 3.4 heading if its wording differs in the source manuscript.
if any(x.text=='3.3 阈值选择与工作点复核' for x in d.paragraphs):
    end=next(x.text for x in d.paragraphs if x.style.name.startswith('Heading') and x.text.startswith('3.4 '));section('3.3 阈值选择与工作点复核',end,methods)

def sampling():
    h('4.3 验证开发与样本构建')
    p('候选与高置信分支扫描使用公开val 797张图像的完整预测缓存，公开域共有20608个GT；实验室val用于检查候选损失是否增加。模型C权重、640输入、NMS IoU＝0.70、max_det＝300及软件配置固定。记录入口conf＝0.01用于缓存更多低分预测；正式候选下限Tₚ由离线扫描确定。此处conf是推理筛选参数，不是另一种视觉得分；Cᵢ是YOLO对每个预测实际输出的置信度。')
    p('Tₚ扫描0.01、0.02、0.03、0.05。公开域额外定位覆盖损失预算为206个GT物体，即20608×1%取整数；实验室域要求不增加损失。1%是研究采用的覆盖容忍预算，须连同139个等原始计数解释。直接接受分支另扫描0.70、0.75、0.80、0.85、0.90、0.95，报告完整候选上的正确数与错误数，不预设95%必达目标。')
    h('4.3.1 验证700项诊断面板',3)
    p('700指候选实例数，来自597张图像，而非700张图像。抽样前，在每张图C≥0.02预测中，按置信度从高到低执行类别无关的预测掩膜NMS，掩膜IoU阈值为0.50，以降低同物体重复候选。该步骤使用预测掩膜，不读取GT，不等于判断掩膜准确或单实例纯净；其处理与随后自然test样本不同。')
    p('按七个置信层各取100项：0.30—0.40、0.40—0.50、0.50—0.60、0.60—0.70、0.70—0.80、0.80—0.85、0.85—0.90。每层按固定盐值、图像名、候选编号及置信度的SHA-256排序。轮流为各层优先选取尚未使用的图像和代理簇，降低相邻帧重复实例的集中。')
    p('InstSeg代理簇按同一mix序列、帧差不超过12且归一化框IoU≥0.60建立连通组；其他来源按图像组织。严格图像唯一不足时允许同图另一个不同代理簇，清单记录103项这种回退，最终仍为700个不同代理簇。代理簇不是人工确认的真实物体身份，也不提供独立同分布保证。')
    p('未按尺寸、边缘、长宽比、GT定位或类别正误筛选；小目标、触边目标和细长金属或塑料管均可保留。该面板用于同响应的路由诊断与边际比较，不是自然候选总体的简单随机样本；不将每层等额100项合并比例当成总体精度。')
    tab('验证诊断面板的来源与用途',['层或处理','候选数','用途或限制'],[[s['stratum'],s['sample_candidates'],'等额置信分层，非总体占比'] for s in vmanifest['selection']['strata']]+[['图像去重复优先','597张图像','103项放宽同图限制，保持代理簇不同'],['主复核区间0.40—0.80','400项','700项中四层的固定子集'],['离线定位有效','210/400项','仅用于解释语义能力，不参与调用']])
    p('Tᵣ＝0.40、Tₐ＝0.80作为保留的工作点。0.30与0.50下界、0.85与0.90上界用于验证敏感性，比较同一个700项面板中的整数收益和拒绝代价。该设计支持经验取舍，不宣称700项推导出自然总体的唯一最优阈值。既有test已用于前期探索，本次复评不作为新的外部独立验证。')
section('4.3 参数开发与样本冻结','4.4 两类视觉对照',sampling)

def candidate_design():
    h('4.4.2 同候选路由消融与公开测试',3)
    p('验证700项中，R0接受全部YOLO候选；R1对面板全部700项逐目标调用VLM并仅同类确认；R2按0.02、0.40、0.80路由，实际调用中间400项，低于0.40的100项暂缓，0.80以上的200项直通。该消融与整图VLM实验不同：输入候选及其GT评价键固定，改变的是调用和采用规则。')
    p('公开测试的抽样单位同样是候选。完整test有838张图像，C≥0.02后形成27461个预测候选；先保留全部尺寸、全部来源和定位失败预测，再按置信度路由。0.40—0.80共有4108项，四个置信层分别按固定盐值、文件名和候选编号的SHA-256排序取前100项，合计400项、247张图像。它们沿用已冻结的候选身份，复用与当前输入完全一致的四字段响应。')
    tab('公开test主复核区间的概率样本',['置信层','总体Nₕ','抽样nₕ','抽样比例nₕ/Nₕ','扩展系数Nₕ/nₕ'],[[s['band'],s['population'],s['sample'],frac(s['sample'],s['population']),f"{s['weight']:.2f}"] for s in test['strata']])
    p('抽样不使用GT、正确与否、来源、尺寸、触边或长宽比；没有验证面板的额外预测mask去重和代理簇分散。因此主test评价包含小目标、边缘碎片及重复场景，也保留长钢筋或管材。GT掩膜有效性在抽样和调用之后用于离线诊断，不能被解释为运行时先验门控。')
    p('600项为此前扩展评价清单：前400项对应主复核区间，另200项来自0.80—0.85、0.85—0.90，每层100项。本版主结果只使用前400项；新增200项用于上界敏感性，不能把600项都算作0.40—0.80的调用样本。四层总体共4108项，400不是400张图像，也不是整个公开test。')
    p('同图60张与候选概率面板可包含相同目标，回答的问题不同；不合并样本量或将其称为独立重复验证。当前版仅重算已保存响应，没有新增API请求。响应失败按暂缓处理，保留在抽样分母中。')
section('4.4.2 候选级路由消融与测试','4.5 知识状态实验设计',candidate_design)

def metrics():
    h('4.6 指标定义与计算步骤')
    p('首先区分三种评价集合：整图方案以固定图像内全部GT和最终输出为单位；调用分支以被送入VLM的候选为单位；完整系统以Tₚ以上全部自然候选为单位。同一公式在不同集合上有不同分母，表格须显式列出集合和数量。')
    tab('四格计数与评价指标',['符号或指标','分子含义','分母含义'],[['a 正确接受','原YOLO正确且最终接受','计数'],['b 错误接受','原YOLO错误或定位失败且最终接受','计数'],['c 正确暂缓','原YOLO正确但最终不自动接受','计数'],['d 错误暂缓','原YOLO错误且最终不自动接受','计数'],['接受精度P','a','a+b，实际自动接受数量'],['正确保留率K','a','a+c，该集合原本正确的数量'],['错误拦截率I','d','b+d，该集合原本错误的数量'],['接受覆盖率V','a+b','N＝a+b+c+d，评价集合总数'],['接受错误风险R','b','a+b，自动接受数量'],['整图精度与召回','T，几何配对且同类的最终输出数','精度除以输出D，召回除以GT总数G']])
    eq('P = a/(a+b)，K = a/(a+c)，I = d/(b+d)，V = (a+b)/N，R = 1−P')
    p('GT只提供离线标签：类别无关Mask IoU≥0.50一对一配对成功记为定位有效；再与GT类别相同才记为Yᵢ＝1。固定候选配对使用320×320掩膜栅格；路由面板采用最大配对数实现，同图候选诊断另以IoU总和打破同配对数量的平局。各实验内部共用同一评价键，定位有效不代表掩膜完整、纯净或能抓取。')
    p('整图VLM不生成掩膜，故同图三方案共同采用Box IoU≥0.50，按最大配对数、再最大总IoU进行类别无关一对一配对。每个最终输出集合重新配对，用于比较整张图的发现与类别；固定候选语义实验则始终沿用同一个掩膜评价键。两种正确数不可相加，也不等同于YOLO标准Mask mAP。')
    p('公开test四层各抽100项，但总体层数845、860、971、1432不同。样本面板直接报告原始四格整数；自然总体另以每层Nₕ/nₕ扩展复核接受计数，再加上高分直通的全集计数。下标h为置信层，带帽量为抽样估计。扩展系数用于恢复总体结构，不是阈值选择的主观权重。')
    eq('â_review = Σₕ(Nₕ/nₕ)aₕ；b̂_review = Σₕ(Nₕ/nₕ)bₕ')
    eq('â_system = a_high+â_review；b̂_system = b_high+b̂_review；P̂_system = â_system/(â_system+b̂_system)')
    eq('V̂_system = (â_system+b̂_system)/N；K̂_system = â_system/N_correct；Î_system = (N_wrong−b̂_system)/N_wrong')
    p('N为完整候选池大小；N_correct、N_wrong由完整GT配对直接统计。a_high、b_high为C≥Tₐ的正确和错误全集计数。ĉ＝N_correct−â_system，d̂＝N_wrong−b̂_system，保证不同配置的原正确和原错误分母一致。没有自动接受时精度和风险未定义，不填作100%或0%。')
    p('风险—覆盖率图分别对纯YOLO按置信度排序，以及VLM同类确认后按原置信度排序，改变保留前缀；星号为实际确认规则的完整接受集合，不新增部署阈值。同正确保留数的YOLO前缀参照仅用于离线归因，不使用GT参与实际采用。')
    p('调用时间报告每图API请求耗时总和及每次请求中位数、P95；token分别报告输入和输出，注明usage覆盖。请求耗时包括网络和服务排队，是串行等价成本，不是并发墙钟时间。缓存复用保留历史请求开销；本轮零新增调用不代表运行时零token。候选内相关和复用测试语料限制统计推论，不给出未经检验的显著性保证。')
section('4.6 评价指标与计算口径','5 结果',metrics)

# Explain the graph-evolution mechanism adjacent to the knowledge update method.
anchor=next(x._p for x in d.paragraphs if x.text=='4 实验设计')
h('3.5.5 观测序列与知识图谱增量构建',3)
p('以一个木材实例O1说明图谱如何随观测增量构建。图中Scene承接一次观测的时间和RGB引用，不将相机、图像与场景混写为同一实体。当前实现不单独建立Camera或Image节点；Scene.rgb_ref指向原始图像，DetectionEvent保存bbox_2d、mask_ref与crop_ref等局部证据，事件经IN_SCENE关联发生判断的场景。')
fig(FIG/'kg_observation_evolution_en.png','单实例观测与知识图谱增量构建示意。（a）Scene 0包含实例O1，检测事件D0记录其存在并提出wood假设；CANDIDATE_OF表示待确认类别。（b）同一Scene中R0复核当次检测假设，Top-1同类时建立CONFIRMED_AS并将recognition_status设为accepted，保留D0的PROPOSED及R0的CHECKS_AGAINST历史依据。（c）人工移除后创建Scene 1，以NEXT_SCENE连接前后观测；T01经FROM_SCENE、TO_SCENE与UPDATES连接变化来源和目标，task_status更新为completed。移除后不建立Scene 1到O1的CONTAINS；历史O1、D0、R0保留，D0和R0在（c）中省略重复绘制。箭头表示真实schema关系；图间粗箭头只表示处理顺序。此图为实际写入器验证的模式示例，不新增识别准确率或真机执行证据。')
p('这种表示分别回答“在哪次观测中看到目标”“当时提出什么类别”“哪条复核支持采用”“前后图像如何关联”和“目标处理状态为何改变”。类别确认只支持当前视觉判断，不能推出物理动作成功。人工移除案例的SceneTransitionEvent使用manual_removal和manual_correspondence，不创建ExecutionEvent，也不增加attempt_count。目标不再出现在新Scene时，保留其原类别身份与历史归属，不将旧场景中的CONTAINS误当成新场景可见。')
tab('图谱演化图中节点与来源的对应',['节点或引用','保存内容','追溯用途'],[['Scene 0与Scene 1','scene_id、captured_at、rgb_ref','原图证据与前后顺序'],['ObjectInstance O1','instance_id、recognition_status、task_status','同一身份的当前处理状态'],['WasteCategory wood','风险low、易碎性low、抓取先验medium、默认auto_allowed','类别处理先验，仍须任务资格校验'],['DetectionEvent D0','YOLO分数、框、mask_ref、crop_ref、状态依据','保留最初候选及其图像来源'],['VLMReviewEvent R0','Top-1、Top-2、短证据、detection_event_id','复核具体检测，分歧与失败可追溯'],['SceneTransitionEvent T01','变化类型、观测结果、匹配方法','连接前后场景并更新指定实例']])
anchor=None

def threshold_results():
    h('5.2 验证集工作点与敏感性')
    h('5.2.1 Tp对应的物体个数与候选压缩',3)
    tab('公开val候选下限扫描',['Tₚ','候选数','匹配GT数','相对0.01损失','是否满足206个预算'],[[.01,40245,19272,0,'是'],[.02,35424,19133,139,'是'],[.03,32982,19052,220,'否'],[.05,30303,18916,356,'否']])
    p('0.02相较0.01减少40245−35424＝4821项预测，同时少匹配19272−19133＝139个GT；139/20608＝0.67%，低于206个物体预算。0.03少匹配220个，超过预算。实验室val在0.01与0.02均匹配90/92个GT。故0.02是所测网格中满足两域预算的最大门槛。此选择减少低分输出，不将低分目标全部认作背景，也没有删除小物体标注。')
    h('5.2.2 Ta对应的直通分支与新增复核代价',3)
    tab('公开val高置信直通分支全集',['下限t','直接接受数','正确数','错误数','正确/接受'],[[r['ta'],r['N'],r['a'],r['b'],frac(r['a'],r['N'])] for r in val['census']])
    p('Tₐ＝0.80时，高分直通精度为12836/13905＝92.31%；0.90时为8652/8913＝97.07%。后者更高，但仅说明更严格直通分支的可靠性。0.80—0.90共有4992项，其中4184项正确、808项错误；把它们转入VLM意味着额外调用，而非808项错误必然全部被修复。本文没有把95%规定为上下界的硬条件。')
    fig(FIG/'ta_selection.png','公开val直通分支的精度与数量。竖线标记保留的0.80工作点；曲线描述分支取舍，不宣称存在唯一最优拐点，也不以95%作为选择条件。')
    p('在验证面板0.80—0.90的200项中，VLM保留156项正确、接受15项错误、暂缓20项正确、拦截9项错误。相较全部直接接受，增加200次调用换来9项错误减少，同时损失20项正确输出。其180项定位有效子集中，错误减少2项、正确损失20项。该边际结果不足以支持为提高累计确认精度而将主上界升至0.90，故保留0.80并报告较高上界的对照。')
    h('5.2.3 Tr对应的新增正确与新增错误',3)
    p('在固定Ta＝0.80下，Tr由0.40降至0.30，将原本暂缓的100项送入VLM。结果新增20项正确接受和27项错误接受，另8项正确与45项错误仍被暂缓。因为这45项错误原本就未输出，不能把它们全部算作降低下界的新增拦截收益。')
    p('新增100项中只有37项通过离线定位配对；其中同类确认20项正确、2项错误，20/22＝90.91%。这说明VLM能恢复部分原本暂缓的正确目标，但在全部调用对象中的定位失败代价明显。Tr＝0.50会比0.40少调用100项，同时失去14项可确认正确结果。0.40位于两者之间，保留部分较低分可用目标并限制更低分投入，属于经验折中，不对应精度在0.40处突然跃迁。')
    tab('新增区间的逐项计数',['区间','集合','N','正确接受a','错误接受b','正确暂缓c','错误暂缓d'],[[f"{r['lo']:.2f}—{r['hi']:.2f}",'全部' if r['scope']=='all' else '定位有效',r['N'],r['a'],r['b'],r['c'],r['d']] for r in val['incremental_bands'] if (r['lo'],r['hi']) in [(.3,.4),(.4,.5),(.8,.9)]])
    h('5.2.4 同一700项上的组合比较',3)
    selected=[r for r in val['joint_panel'] if (r['tr'],r['ta']) in [(.3,.8),(.4,.8),(.5,.8),(.4,.85),(.4,.9)]]
    tab('固定验证面板上的上下界取舍',['复核区间','调用','正确接受','错误接受','接受精度','正确保留'],[[f"{r['tr']:.2f}—{r['ta']:.2f}",r['calls'],r['a'],r['b'],frac(r['a'],r['accepted']),frac(r['a'],373)] for r in selected])
    p('700项面板原正确373项、原错误327项，分母固定。0.40—0.80正确接受283、错误接受121，精度283/404＝70.05%，正确保留283/373＝75.87%。改为0.40—0.90，正确接受263、错误接受112，精度263/375＝70.13%；多调用200次，错误减少9项，正确减少20项。完整系统取舍与“只看复核分支的累计精度”不同。')
    fig(FIG/'tr_validation.png','验证诊断中的边界取舍。左图仅描述调用区间；右图在固定700项分母下比较上界变化的正确与错误输出。高分样本加入会抬高累计确认精度，不能据此证明低分段可靠。')
    names={'YOLO_all':'R0 YOLO全部接受','R1_all_target':'R1 面板全部复核','R2_retained':'R2 主三阈值','lower_03':'下界0.30','lower_05':'下界0.50','upper_085':'上界0.85','upper_09':'上界0.90'}
    tab('验证700项的路由消融',['策略','调用','a/b/c/d','接受精度','接受覆盖'],[[names[r['method']],r['calls'],f"{r['a']}/{r['b']}/{r['c']}/{r['d']}",frac(r['a'],r['accepted']),frac(r['accepted'],700)] for r in val['ablation']])
    p('R2调用400/700＝57.14%，相对R1少300次，即42.86%；这些比例仅针对刻意分层面板。主复核区间400项中，169项原正确、231项原错误。VLM确认后正确107、错误97，正确暂缓62、错误暂缓134，以下给出完整分支与条件分支，二者不混用。')
    rs=[('全部调用400项',next(r for r in val['scans'] if r['ta']==.8 and r['tr']==.4 and r['scope']=='all')),('离线定位有效210项',next(r for r in val['scans'] if r['ta']==.8 and r['tr']==.4 and r['scope']=='localized'))]
    four('验证复核分支的四格计数',rs);rates('验证复核分支的指标计算',rs)
    p('定位有效条件下93.86%＝107/(107+7)，正确保留63.31%＝107/(107+62)，错误拦截82.93%＝34/(7+34)。这不是完整400项的接受精度52.45%＝107/(107+97)。累计加入0.80—0.90后条件精度升至96.69%，反映样本构成变化，不能回头保证0.30—0.40达到95%。')
    p('据上述开发诊断，保留Tp＝0.02、Tr＝0.40、Ta＝0.80：候选入口有定位损失预算，复核下界限制低分投入，复核上界兼顾正确保留与调用。该组合沿用既定配置并经过相邻方案复核；没有预先给定预算和正确保留约束，数据不产生唯一最优组合。测试只报告这一保留配置及明确标注的敏感性参照。')
section('5.2 验证集阈值结果','5.3 同图三方案比较',threshold_results)

def visual_results():
    h('5.3 同图三方案结果')
    sm=same['common_box_results']['all'];z=sm['M2_selective']
    tab('60张同图方案结果及计算',['方法','输出D','匹配M','正确T','精度T/D','召回T/G'],[[name,sm[m]['D'],sm[m]['M'],sm[m]['T'],frac(sm[m]['T'],sm[m]['D']),frac(sm[m]['T'],1052)] for m,name in [('M0_0.25','YOLO conf＝0.25'),('M1_whole_VLM','整图VLM'),('M2_selective','三阈值YOLO＋VLM')]])
    p('三方案共用1052个GT。YOLO输出1106项，其中912项匹配且同类，精度912/1106＝82.46%，正确识别召回912/1052＝86.69%。整图VLM分别为723/926＝78.08%与723/1052＝68.73%。选择性系统为848/892＝95.07%与848/1052＝80.61%。提高的是自动接受结果的可靠性，同时牺牲部分覆盖；不能说VLM新增了正确识别总数。')
    fig(FIG/'same60_comparison.png','60张同图三方案的接受精度与正确识别召回。主配置为0.02、0.40、0.80；同时展示精度与遗漏代价。')
    for iid,label in [('I001','CODD'),('I049','实验室')]:fig(FIG/f'example_{iid}.png',f'{label}同图示例。左为常规YOLO掩膜和类别，中为整图VLM框和类别，右为0.40—0.80复核后的接受结果。示例身份沿用冻结清单，未为本轮改善结果重新挑选。')
    rs=[('全部调用221项',same['same_candidate_mask_results']['all_medium']),('定位有效135项',same['same_candidate_mask_results']['all_medium_localized'])]
    four('同图实验VLM分支的固定掩膜计数',rs);rates('同图VLM分支的计算结果',rs)
    p('221项VLM输入中，115项原正确、106项原错误。接受78项正确和29项错误，暂缓37项正确、77项错误；接受精度78/107＝72.90%，错误拦截77/106＝72.64%，正确保留78/115＝67.83%。定位有效135项中78/80＝97.50%，18/20＝90.00%的错误被拦截，但正确保留仍为78/115＝67.83%。')
    fig(FIG/'same60_risk_coverage.png','同图复核分支的风险与覆盖。左为完整221项，右为135项离线定位有效候选；星号是实际同类确认输出。')
    p('同样保留78项正确结果时，完整221项中的YOLO置信度前缀有48项错误，VLM确认有29项；定位有效135项中，两者分别14与2。此结果支持该同图面板上的错误筛选作用，但不将其推广为所有自然候选上的优势。')
    p('整图Box评价在最终输出上重新配对，固定候选掩膜评价使用原配对。完整1566项候选中，系统固定掩膜计数为正确接受835、错误接受57，而共同Box评价正确数为848；几何标准及配对方式不同造成差异。VLM没有改类或改掩膜，不能把这13项差异算成语义纠错。')
    h('5.3.1 处理时间与token',3)
    manifest=load(ROOT/'artifacts/whole_target_v3_same_images_20261016/manifest.json');key=load(ROOT/'artifacts/whole_target_v3_same_images_20261016/evaluation_key.json')
    costrows=[]
    for task,label in [('whole','整图VLM'),('target','目标级复核')]:
        per=[]
        for im in key['images']:
            items=[i for i in manifest['items'] if i['task']==task and i['image_id']==im['id']]
            recs=[load(ROOT/'artifacts/whole_target_v3_same_images_20261016/responses_qwen'/f'{i["id"]}.json') for i in items]
            per.append([len(recs),sum(r.get('seconds',0) for r in recs),sum(r.get('raw',{}).get('usage',{}).get('prompt_tokens',0) for r in recs)/1000,sum(r.get('raw',{}).get('usage',{}).get('completion_tokens',0) for r in recs)/1000])
        costrows.append([label,*[f'{statistics.mean(x):.2f} ± {statistics.stdev(x):.2f}' for x in zip(*per)]])
    tab('60张同图每图资源开销均值与标准差',['方法','调用/图','累计请求秒/图','输入千token/图','输出千token/图'],costrows)
    for task,label in [('whole','整图VLM'),('target','目标级复核')]:
        c=same['costs']['all'][task]
        p(f'{label}：{c["completed"]}/{c["recorded_requests"]}次响应有效，{c["usage_coverage"]}次有usage；已知输入{c["known_input_tokens"]:,} token，输出{c["known_output_tokens"]:,} token，总量{c["known_total_tokens"]:,} token；单次请求中位数{c["seconds_median"]:.2f}s，P95为{c["seconds_p95"]:.2f}s。')
    p('本地YOLO batch＝1已测28.78±5.16 ms/图。API请求耗时与本地推理耗时分别列出，不相加为并发端到端延迟。整图60次、目标221次；目标复核每次发送双图，故调用更多并不代表token更少。目标级累计请求耗时1155.11s，低于整图2208.17s，但已知总token为368344，高于219801。输入token均值仅汇总已返回的usage，1项缺失使目标级数值为已知开销，未将缺失声称为零消耗。')
    h('5.4 固定阈值的公开test结果')
    h('5.4.1 主复核400项及定位条件诊断',3)
    rs=[('全部400项',test['scopes']['all']),('离线定位有效237项',test['scopes']['localized'])]
    four('公开test主复核样本的四格计数',rs);rates('公开test主复核指标及分子分母',rs)
    p('400项中188项原正确、212项原错误。VLM接受122项正确和72项错误，暂缓66项正确并拦截140项错误。因此接受精度122/194＝62.89%，正确保留122/188＝64.89%，错误拦截140/212＝66.04%，覆盖194/400＝48.50%。这些是实际样本整数，未按总体层数扩展。')
    p('237项定位有效候选包括同样188项原正确及49项原错类。VLM接受122项正确和8项错误，暂缓66项正确、41项错误；条件接受精度122/130＝93.85%，错误拦截41/49＝83.67%，覆盖130/237＝54.85%。其余163项定位无效，接受64项、暂缓99项。VLM确认同类并不能检验几何，因此完整精度与条件精度差异明显。')
    tab('四个测试置信层的计数与扩展',['置信层','a/b/c/d','接受精度','扩展系数','正确接受估计','错误接受估计'],[[s['band'],f"{s['a']}/{s['b']}/{s['c']}/{s['d']}",frac(s['a'],s['accepted']),f"{s['weight']:.2f}",f"{s['estimated_a']:.2f}",f"{s['estimated_b']:.2f}"] for s in test['strata']])
    fig(FIG/'test400_risk_coverage.png','公开test四层400项的风险—覆盖率。等额分层样本的描述性曲线与237项条件诊断分别给出，不代表自然总体曲线。')
    p('同样保留122项正确结果时，完整400项中YOLO置信度前缀产生69项错误，VLM确认产生72项错误；定位有效237项中，错误数分别18与8。完整集合未优于置信度筛选，条件子集减少10个错误。论文同时呈现两种结果，避免仅凭93.85%判断完整流程已获稳定提升。')
    h('5.4.2 从400项推算完整候选总体',3)
    e=test['population_estimate']
    tab('公开test候选总体与三条处理分支',['集合或分支','候选数','计数来源'],[['C≥0.02完整候选',27461,'838张预测缓存'],['0.02≤C<0.40暂缓',10273,'全量置信度路由'],['0.40≤C<0.80复核',4108,'四层845+860+971+1432'],['C≥0.80直接接受',13080,'全集计数，正确12376，错误704'],['原正确与原错误',15433,'原错误12028，均由固定GT配对统计']])
    p('四层各100项的扩展系数分别为845/100＝8.45、860/100＝8.60、971/100＝9.71、1432/100＝14.32。复核分支正确接受估计为14×8.45＋24×8.60＋33×9.71＋51×14.32＝1375.45；错误接受估计为25×8.45＋21×8.60＋15×9.71＋11×14.32＝695.02。')
    p('直通分支由全集得到正确12376、错误704，故系统正确接受估计12376＋1375.45＝13751.45，错误接受估计704＋695.02＝1399.02，总接受估计15150.47。暂缓正确估计15433−13751.45＝1681.55；暂缓错误估计12028−1399.02＝10628.98。小数表示抽样扩展估计，不是实际逐项处理得到的物体数。')
    tab('主配置完整系统估计的计算',['指标','分子/分母','结果'],[['接受精度','13751.45/15150.47',pct(e['precision'])],['接受错误风险','1399.02/15150.47',pct(1-e['precision'])],['接受覆盖率','15150.47/27461',pct(e['coverage'])],['正确保留率','13751.45/15433',pct(e['correct_retention'])],['错误拦截率','10628.98/12028',pct(e['wrong_interception'])],['VLM调用比例','4108/27461',pct(4108/27461)]])
    p('完整系统接受精度估计90.77%，其中包括高置信直通与抽样扩展的复核输出；它不是400项分支精度62.89%，也不是定位条件精度93.85%。400/4108＝9.74%为复核总体的抽样比例。主配置实际运行需复核4108项，本文验证调用400项，其余复核行为按分层估计推算；不声称对全部4108项均调用过API。')
    h('5.4.3 成本与较高上界参照',3)
    c=test['cost']
    p(f'400项缓存中有效响应{c["completed"]}项、失败{c["failed"]}项；usage覆盖{c["usage_coverage"]}/400，已知输入{c["known_input_tokens"]:,} token、输出{c["known_output_tokens"]:,} token、总计{c["known_total_tokens"]:,} token。单次请求中位数{c["seconds_median"]:.2f}s、P95为{c["seconds_p95"]:.2f}s，累计请求耗时{c["summed_request_seconds_not_wall_time"]:.2f}s。失败保留在400项及其所在层的分母内。本次重算没有新增API请求。')
    tab('相同缓存下较高上界的总体估计参照',['Ta','正确接受估计','错误接受估计','接受精度','接受覆盖','所需复核数'],[[r['ta'],f"{r['a']:.2f}",f"{r['b']:.2f}",pct(r['precision']),pct(r['coverage']),r['calls']] for r in test['threshold_comparison']])
    p('0.90参照增加0.80—0.90两层200项响应，用于估计更大复核区间，不进入0.80主结果。总体估计精度由90.77%升至92.15%，覆盖由55.17%降至52.86%，所需复核由4108增至7835。该测试参照说明取舍，不用于再次选择阈值；既有测试语料已被探索，当前结果不提供新的独立外部验证或总体显著增益证明。')
section('5.3 同图三方案比较','5.5 知识状态维护与应用结果',visual_results)

def discussion():
    h('6.2 阈值的依据与适用范围')
    p('Tp＝0.02由物体个数损失预算支持；Tr＝0.40、Ta＝0.80由验证诊断中的正确保留、错误输出和调用量共同解释。保留这一工作点的理由是限制低分调用，并避免上界过高时投入大量复核却舍弃原本正确输出。该选择没有95%硬约束，也没有任意加权最优分数。其依据是已披露的经验取舍，尚不能声称自然总体唯一最优。')
    p('上下界须区别解释：降低Tr是在原暂缓分支增加采用机会，提高Ta是在原直通分支增加筛选。仅比较累计确认精度会受样本构成影响。后续若有明确的任务错误代价、正确保留要求或调用预算，可在新的验证数据上按约束选择，再冻结到新测试场景；当前test不继续承担调参职责。')
section('6.2 阈值对应不同的工程取舍','6.3 知识图谱的应用意义与范围',discussion)

# Update remaining narrative and qualitative figures in the retained manuscript.
for pp in d.paragraphs:
    t=pp.text
    if '另以接受状态Zᵢ' in t:
        pp.text=t.replace('另以接受状态Zᵢ','另以接受状态Uᵢ')
    elif t.startswith('I为指示函数'):
        pp.text='1[条件]为指示函数，条件成立取1；Aᵢ表示有效的VLM同类响应，Uᵢ表示最终自动接受。不一致、unknown或调用/解析失败均进入review_required，不自动改类或修掩膜。Aᵢ＝0不表示YOLO已被证明错误；两模型一致也不等于真值。'
    elif t.startswith('建筑废弃物分拣需要在识别可靠性'):
        pp.text=('建筑废弃物分拣需要在自动识别可靠性、语义复核开销和连续场景的知识维护之间取得平衡。本文提出选择性视觉语言确认与事件驱动知识图谱方法。YOLO11n-seg生成实例掩膜和类别假设，以候选下限0.02、复核区间0.40—0.80进行选择性同类确认，VLM不修改类别。知识图谱组织长期类别先验、短期实例状态和观测动作事件，在新证据到来时撤销过期确认并保存来源。统一10类后，模型C公开与实验室测试Mask mAP50–95分别为68.52%和92.37%。60张固定图像中，系统输出精度为848/892＝95.07%，正确识别召回为848/1052＝80.61%。公开test的400项概率样本中，VLM拦截140/212个原错误并保留122/188个原正确；237项离线定位有效子集接受精度为122/130＝93.85%。分层扩展的完整候选接受精度估计为90.77%，覆盖为55.17%。17组真实RGB变化、3组连续事件序列和83项软件测试验证当前状态更新与历史证据保留。结果支持有条件的错误筛选与可追溯状态管理，并揭示定位失效对完整语义复核的限制。')
    elif t.startswith('本文建立了面向建筑废弃物的选择性视觉确认'):
        pp.text=('本文建立了选择性视觉确认与事件知识状态流程。保留0.02、0.40、0.80工作点，分别以定位覆盖预算和上下界的错误输出、正确保留、调用量解释其依据。固定60张同图比较中，选择性系统达到95.07%的输出精度与80.61%的正确识别召回；公开test定位有效237项中，同类确认精度为93.85%，但完整400项只有62.89%，表明定位限制仍影响总体收益。四层抽样扩展得到90.77%的系统接受精度和55.17%的覆盖估计。知识状态实验进一步验证冲突撤销、重新确认、历史保留与关系约束，为后续单目标决策提供可查询依据。')
    elif t.startswith('结果受原始GT错误'):
        pp.text=t.replace('600项是分层候选数，不是600个独立场景','主测试400项是候选数，来自247张图像；不是400个独立场景')
    elif t.startswith('下列图件保留此前已绘制'):
        pp.text='下列图件保留已有的可视化证据。涉及旧条件子集、旧样本数量或11类标签的图只对应其原评价口径；正文以当前10类、0.02、0.40、0.80主配置与实际响应重算。旧图不与当前主结果合并计数，保留其原图注中的分析边界。'
    elif t.startswith('图14 冻结示例') or t.startswith('图15 冻结示例'):
        pp.text=t.replace('Ta＝0.90','Ta＝0.80')
    elif t.startswith('固定60张图像、1052个原始GT实例'):
        pp.text=t+'具体来源为CODD 22张、InstSeg 23张、GlassDebris 3张及实验室12张；来源配额保证覆盖各数据域，最终结果仍对60张整体汇总。'
    mt=pp._p.xpath('.//m:t')
    if mt:
        joined=''.join(x.text or '' for x in mt)
        if joined.startswith('Aᵢ = I('):
            mt[0].text='Aᵢ = 1[响应合法 ∧ cᵢⱽ = cᵢʸ]'
            for node in mt[1:]:node.text=''
        elif joined.startswith('Zᵢ = I['):
            mt[0].text=joined.replace('Zᵢ','Uᵢ').replace('I[','1[')
            for node in mt[1:]:node.text=''

# Replace the remaining two Ta .90 appendix comparison pictures by .80 versions.
for pp in list(d.paragraphs):
    if pp.text.startswith('图14 冻结示例I023') or pp.text.startswith('图15 冻结示例I046'):
        iid='I023' if 'I023' in pp.text else 'I046';prev=pp._p.getprevious()
        if prev is not None and prev.xpath('.//w:drawing'):
            prev.getparent().remove(prev)
            image=d.add_picture(str(FIG/f'example_{iid}.png'),width=Inches(6.1));pp._p.addprevious(image._inline.getparent().getparent().getparent())

# Renumber all retained and inserted captions; remap references in retained prose.
maps={'表':{},'图':{}};counts={'表':0,'图':0}
for pp in d.paragraphs:
    if pp.style.name!='Caption':continue
    m=re.match(r'^(表|图)(AUTO|\d+)\s*(.*)',pp.text)
    if not m:continue
    kind,num,title=m.groups();counts[kind]+=1
    old=original_caption.get(id(pp._p),'');om=re.match(r'^(表|图)(\d+)',old)
    if om:maps[kind][om[2]]=str(counts[kind])
    pp.text=f'{kind}{counts[kind]} {title}'
for pp in original_paras:
    if pp._p.getparent() is None or pp.style.name=='Caption':continue
    for run in pp.runs:
        if run._r.xpath('.//w:drawing'):continue
        t=run.text
        for kind in ['表','图']:t=re.sub(kind+r'(\d+)',lambda m:kind+maps[kind].get(m[1],m[1]),t)
        if t!=run.text:run.text=t
for pp in d.paragraphs:
    if pp.style.name.startswith('Heading'):pp.paragraph_format.keep_with_next=True
    if pp.style.name=='Caption' and pp.text.startswith('表'):pp.paragraph_format.keep_with_next=True
    if pp._p.xpath('.//w:drawing'):pp.paragraph_format.keep_with_next=True
for tbl in d.tables:
    for row in tbl.rows:
        pr=row._tr.get_or_add_trPr()
        if not pr.xpath('w:cantSplit'):pr.append(OxmlElement('w:cantSplit'))

old_doc=Document(ROOT/'paper_experiments/docs/小论文_方法实验结果结构修订稿_20261018.docx')
oldhash={hashlib.sha256(r.target_part.blob).hexdigest() for r in old_doc.part.rels.values() if r.reltype.endswith('/image')}
newhash={hashlib.sha256(r.target_part.blob).hexdigest() for r in d.part.rels.values() if r.reltype.endswith('/image')}
assert oldhash<=newhash
assert all(el.tag in {qn('w:p'),qn('w:tbl'),qn('w:sectPr')} for el in d.element.body)
alltext='\n'.join(pp.text for pp in d.paragraphs)+'\n'+'\n'.join(c.text for t in d.tables for r in t.rows for c in r.cells)
assert '0.40—0.80' in alltext and '13751.45' in alltext
assert '以95%作为直接接受的开发目标' not in alltext
assert '后续同图与公开测试采用Tₚ＝0.02、Tᵣ＝0.40、Tₐ＝0.90' not in alltext
assert 'V1' not in alltext
d.save(OUT)
(ART/'manuscript_text.txt').write_text(alltext,encoding='utf-8')
(ART/'manuscript_audit.json').write_text(json.dumps(dict(source=str(SRC),output=str(OUT),source_sha256=hashlib.sha256(SRC.read_bytes()).hexdigest(),sha256=hashlib.sha256(OUT.read_bytes()).hexdigest(),tables=len(d.tables),inline_images=len(d.inline_shapes),old_image_blobs_retained=len(oldhash),equations=len(d.element.xpath('//m:oMath')),thresholds=dict(tp=.02,tr=.4,ta=.8),new_http_attempts=0,primary_test_candidates=400,primary_test_images=test['images'],sensitivity_candidates=200,captions=counts),ensure_ascii=False,indent=2),encoding='utf-8')
print(OUT)
