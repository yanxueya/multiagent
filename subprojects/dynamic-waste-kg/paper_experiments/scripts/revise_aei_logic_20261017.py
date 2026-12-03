"""Evidence-preserving paper revision, unified prompt exposition and claim audit."""
from pathlib import Path
import json,re,hashlib,sys
from docx import Document
from docx.shared import Pt,RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
sys.stdout.reconfigure(encoding='utf-8')
ROOT=Path(__file__).resolve().parents[2]
SRC=ROOT/'paper_experiments/docs/小论文1012_V3同图消融与效率分析整合稿_20261016.docx'
OUT=ROOT/'paper_experiments/docs/小论文_AEI逻辑复核与统一提示词稿_20261017.docx'
ART=ROOT/'artifacts/aei_full_review_20261017';ART.mkdir(exist_ok=True)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
source_hash=sha(SRC);d=Document(SRC);changes=[]
images=len(d.inline_shapes);tables=len(d.tables);eqs=d.element.xpath('//m:oMath')
image_hashes={hashlib.sha256(r.target_part.blob).hexdigest() for r in d.part.rels.values() if r.reltype.endswith('/image')}
original_numeric_tables=[[[c.text for c in r.cells] for r in t.rows] for t in d.tables]
def find(s):return next(p for p in d.paragraphs if p.text.startswith(s))
def replace(s,t):
    p=find(s);changes.append({'before':p.text,'after':t});p.text=t;return p
def put(t,anchor,style='Normal'):
    p=d.add_paragraph(t,style);anchor.addprevious(p._p);return p
def eqtext(el,text):
    for c in list(el):el.remove(c)
    r=OxmlElement('m:r');t=OxmlElement('m:t');t.text=text;r.append(t);el.append(r)

# Shared method, not fabricated prompt-equivalence or pooled experiment estimates.
replace('图2 最终V3接口','图2 选择性语义确认流程。程序采用有效Top-1同类确认；参考标注仅用于离线评价。')
replace('对于第i个实例，YOLO输出','对于第i个实例，YOLO输出Dᵢ＝(Bᵢ,Mᵢ,cᵢʸ,Cᵢ)，分别为边界框、掩膜、Top-1类别和置信度。Cᵢ为模型分数，未经任务正确概率校准。实验固定原YOLO NMS，不增加类别无关掩膜NMS。')
put('本文统一呈现最终V3提示词，以有效Top-1同类确认定义采用规则。已有响应中的附加decision字段不参与接受判定。各批次的原始请求、完整返回和接口有效性记录保留于复现材料，按批次报告结果，不混合样本计算总体效应。',find('I为指示函数')._p)
replace('因此，本文保留0.80作为','因此，本文采用0.80作为验证开发后冻结的精度—调用折中工作点。该值达到开发条件子集的95%目标，但不构成全验证集精度保证。后续同图比较保持0.02/0.40/0.80不变，用于检验固定策略的筛选行为，而非在测试结果上重新选择阈值。')
replace('阈值开发基于公开val','阈值开发使用公开val 797张和实验室val 36张。Tₚ依据全验证集的定位召回保留预算选择；Tₐ和Tᵣ依据开发面板中的定位有效条件统计依次选择。95%为开发目标，未作为完整自然候选总体的性能保证。研究采用回顾性开发与冻结评估设计，而非预注册的阈值最优性试验。')
eqtext(eqs[3],'Sₜ₊₁ = U(Sₜ, 𝒦, eₜ₊₁)')
replace('Sₜ为第t次处理后的','Sₜ为第t次处理后的实例与任务状态，𝒦为固定长期类别知识，eₜ₊₁为新事件，U为确定性更新规则。t表示处理次序；记录新证据可以不改变状态。U保持语义确认、处理许可与动作完成三者分离。该式定义状态更新接口，当前验证覆盖受支持写入路径及给定事件序列。')
eqtext(eqs[9],'Tₚ = max{t ∈ 𝒢ₚ : Mpublic(0.01) − Mpublic(t) ≤ 206, Mlab(t) ≥ Mlab(0.01)}')
eqtext(eqs[10],'Tₐ = min{t ∈ 𝒢ₐ : Phigh(t) ≥ 0.95}')
eqtext(eqs[11],'Tᵣ = min{r ∈ 𝒢ᵣ : Pagree(r, Tₐ = 0.80) ≥ 0.95}')
put('𝒢ₚ、𝒢ₐ和𝒢ᵣ表示实际评估的有限扫描网格。以下最大值或最小值只在已测点中取值，并不表示连续区间内的数学最优解；若没有点满足开发条件，则该规则不产生可用阈值。选择预算、扫描范围和条件集合共同限定了阈值的含义。',find('4.2.1 候选下限')._p)
replace('在历史原冻结开发键中','在原开发评价键中，700项面板包含402个定位有效候选，置信度覆盖0.30≤C＜0.90。P_high(t)为该子集中C≥t的类别正确数除以保留数；选择已测网格中首次达到95%开发目标的点。该统计是等额分层面板的经验比例，并非自然候选频率下的校准概率。')
replace('本文的贡献在于给出','本文贡献包括两部分。首先，将目标级语义确认定义为固定候选上的选择性筛选，以错误拦截、正确保留、风险—覆盖率和调用成本检验其效用。其次，将原始假设、当前确认和历史事件分离为任务知识状态，明确新证据到来时的确认撤销、来源绑定与状态更新规则，并以受控案例验证。两部分通过实例身份和复核事件连接；前端适配为该方法提供稳定输入。第2节讨论相关研究，第3—4节说明方法与实验设计，第5节报告结果，第6节讨论工程含义和适用范围，第7节总结结论。')
replace('围绕上述问题，本文首先','研究采用计算实验与任务知识案例相结合的设计。首先建立统一10类实例分割前端，固定其候选以评价选择性语义确认；随后把确认结果、类别处理先验与场景变化组织为事件化知识状态。视觉实验检验可靠性与覆盖的取舍，知识实验检验当前事实和历史依据能否一致查询。A/B/C用于选择适配前端，不作为网络结构创新。')
replace('本文据此以YOLO实例掩膜', '本文据此以YOLO实例掩膜固定目标位置，再研究语义确认的作用。') if any(p.text.startswith('本文据此以YOLO实例掩膜') for p in d.paragraphs) else None

# Precision in comparisons: no causal explanation from a lone number.
replace('M0比M1多获得189个','M0比M1多获得189个正确匹配目标（912－723）。M2相对M0的输出精度提高12.61个百分点，正确匹配数由912减至848，正确识别召回下降6.08个百分点。三组定位召回M/1052依次为91.44%、78.52%和82.03%。因此，专用前端在本组图像上提供了较充分的目标发现，选择性确认则形成更准确但覆盖较低的输出。该比较同时改变定位来源、图像构图和输出任务，用于评价三种处理方案，不用于估计单一裁剪因素的因果贡献。')
replace('5.2 当前10类V3同图消融与资源开销','5.2 三种视觉处理方案的同图比较')
replace('4.3.2 V3同图比较及计算资源测量','4.3.2 同图比较与计算资源测量')
replace('5.3 V1验证同候选确认与调用取舍','5.3 同候选路由消融与调用取舍')
replace('5.4 V1公开test确认能力与总体边界','5.4 公开测试面板的语义确认与总体估计')
replace('5.4.1 V1资源记录与V3效率测量的边界','5.4.1 不同统计单位下的资源开销')
replace('V1验证和测试缓存的成本记录','验证与公开测试面板的请求成本见附录F，统计单位为目标请求；第5.2.3节的统计单位为全部60张图像，包括无请求图。两者分别描述单次请求开销和图像级资源需求，不能直接比较均值。云端累计请求时间与本地YOLO阶段计时分别报告。')
replace('本轮复用PRB0101和PRB0102','知识写入实验选取PRB0101和PRB0102两条保存的真实响应，核对预测、响应及哈希后，通过适配器重放至独立内存图谱。两例均以hard_plastic为YOLO假设，分别覆盖同类确认与分歧；图谱记录原始来源和当次重放事件。此实验验证数据到状态的映射，不增加API请求或视觉精度样本。')
replace('附录A 最终V3提示词、输出接口与版本边界','附录A 统一V3提示词与输出接口')
replace('以下System/User文本逐字取自','以下给出统一呈现的V3目标级提示词。输入为标记原图及外扩裁剪图，不提供YOLO类别、置信度或GT。程序检查响应有效性后，按Top-1是否与YOLO同类决定接受；附加状态字段不参与该判定。原始请求和响应随实验批次保存，本文不以编辑响应字段代替重新调用模型。')
replace('V3保持简短的任务约束','类别参考描述限定可能的可见外观，不把颜色、密度或刚度作为充分识别证据。支持与反对证据用于检查目标定位及类别混淆，不作为校准概率或自动判定真假的解释。Top-2不参与重分类，证据数量也不进入评分。四字段响应约束及合法类别集合构成可复现接口。')
replace('表34 V3类别参考的中文释义','表34 类别参考描述的中文释义')

# Scientific discussion distinct from result reporting.
replace('5.6 主要限制与工程含义','6 讨论').style=d.styles['Heading 1']
a=find('当前VLM贡献集中')._p
put('6.1 语义确认的作用及定位条件',a,'Heading 2')
put('本研究将额外语义信息的价值定义为错误输出与正确保留之间的取舍。在60张同图面板上，保留同样78个正确中置信结果时，语义确认比置信度排序少输出19项错误；该结果支持其在固定候选上的筛选作用。公开测试面板中，条件确认精度较高，而自然总体增量区间跨越0，说明局部语义收益与总体效果并不等价。与施工安全VLM研究分别评价任务正确性和依据相关性的思路[19]相呼应，本文分开报告目标发现、语义采用及知识来源，避免用单一精度代表所有功能。',a)
replace('当前VLM贡献集中','同类确认以YOLO候选为作用对象，不能产生漏检目标，也不改变被保留掩膜的几何形状。它可以改变最终预测集合的精度和召回；因此，不能简单断言任何AP都不可能变化，也不能由接受精度提高推断Mask mAP提高。本文未对选择后预测集合报告新的标准Mask mAP，前端分割性能仍使用第5.1节的正式评估。对于GT掩膜IoU未达标的候选，类别一致只能作为语义信息，不能证明定位或抓取几何可用。')
a=find('完整序列隔离避免了')._p
put('6.2 知识表示的工程作用',a,'Heading 2')
put('与仅保存当前类别的记录相比，三层知识状态将长期处理先验、当次对象判断及其历史依据分离。其效用体现为可回答的工程问题：当前哪些对象被接受；接受来自高置信直通还是目标复核；新观测为何撤销旧确认；任务完成依据是哪一组前后图像。分层加工知识图谱研究同样通过状态表示、实例化与应用任务连接知识设计和工程用途[17]。本研究进一步以确认撤销和响应来源绑定处理视觉判断随观测变化的问题；这些能力来自表示与更新规则，不由图数据库名称或节点数量自动产生。',a)
put('普通当前记录A与事件知识状态B在24个检查点的状态相同，说明两者均可正确维护当前结果。B额外保留判断历史，使最终状态可追溯至原始假设、冲突及重新确认。关系数据库加入同等事件记录与约束也可实现这些功能，因此对照支持的是知识状态语义与来源契约，而非存储引擎的普遍优越性。',a)
put('6.3 有效性威胁与适用范围',a,'Heading 2')
replace('完整序列隔离避免了','数据划分按已知拍摄序列隔离，但尚未证明所有跨图像物体身份都已隔离。公开标注中的缺失或误类会影响候选正误，实验室数据也来自有限环境。60张面板包含多个来源并采用固定混合配额，其结果描述该比较集合，不代表自然测试总体的频率；400项分层样本的总体扩展需要正确的纳入概率。测试材料已用于多轮诊断，后续同图比较属于冻结协议的回顾性验证，不作为全新外部测试。')
put('模型A/B/C均为单种子训练，B/C的训练暴露量及模型选择过程不同，结果用于比较实际适配策略，不用于隔离单个算法因素。语义实验的多个实例共享图像，部分图像来自相邻帧，统计区间必须考虑这种相关性。API耗时受服务负载和网络影响，当前记录支持分项资源描述，不支持严格实时性结论。长期处理先验为人工定义，其操作安全性与抓取效用尚未独立标定。',find('知识状态采用“当前有效关系')._p)
replace('6 结论','7 结论')
replace('5 结果与讨论','5 结果')
a=find('7 结论')._p
put('6.4 后续验证重点',a,'Heading 2')
put('后续工作优先验证当前机制的可重复性与应用联系，而非继续增加模型模块。首先在冻结输入、同一候选池和固定阈值下，对已有逐图结果补充分组不确定性分析；若要主张跨场景稳定收益，再按预先固定的图像或拍摄组抽样开展未参与调参的评估。其次，将现有实验室前后图像、实际目标复核响应和图谱写入连接为完整案例，覆盖同类确认、语义分歧和场景变化，并设置目标仍存在的负对照。流程验证先基于现有资料完成，不以模拟响应替代真实视觉结果。',a)

# Use one prompt designation in manuscript; cohort identities remain explicit.
replacements=[('V1历史实验与V3同图实验','各批次实验'),('历史V1分层样本','开发分层样本'),
 ('历史V1条件样本','开发条件样本'),('V1历史分层候选实验','分层候选实验'),
 ('V1验证','验证'),('V1测试','测试'),('V1公开','公开'),('V1中置信','中置信'),('V1共同','共同'),
 ('V1分层','分层'),('V1确认','同类确认'),('V1复核','语义复核'),('V1响应','保存响应'),
 ('真实V1','真实'),('历史V1','历史'),('既有V1','既有'),('V1缓存','响应缓存'),
 ('满足V1响应校验','满足当次接口校验'),('V1实际','已保存实际'),('V1 val','验证'),('V1 test','公开测试'),
 ('V1阈值','开发阈值'),('V1结果','冻结面板结果'),('V1归属','原始来源'),('V1历史请求','历史请求'),
 ('当前10类V3','当前10类'),('60张V3','60张'),('V3同图','同图'),('V3复核','VLM复核'),
 ('V3确认','同类确认'),('V3保留','VLM保留'),('V3选择性','选择性'),('M2：YOLO＋V3','M2：YOLO＋VLM'),
 ('同一C的conf','同一C的conf'),('历史数据V1、最终接口V3','逐批次原始请求与响应'),
 ('V1实验来源与V3接口分开','记录实际请求来源与接口契约')]
def clean(s):
    for a,b in replacements:s=s.replace(a,b)
    s=s.replace('V1','保存批次')
    s=s.replace('本轮','本研究').replace('本稿','本文').replace('本次文稿整合没有再次运行感知或API','本节采用保存的状态实验记录')
    s=s.replace('满足保存响应校验','满足当次接口校验').replace('结果来自既有保存记录，本节采用保存的状态实验记录。','结果来自保存的状态实验记录。')
    return s
for p in d.paragraphs:
    # Replace within runs to preserve native equations and images.
    for r in p.runs:
        v=clean(r.text)
        if v!=r.text:r.text=v
        if r.font.highlight_color is not None:r.font.highlight_color=None
        if r.font.color.rgb is not None:r.font.color.rgb=RGBColor(0,0,0)
for table in d.tables:
    for row in table.rows:
        for cell in row.cells:
            for p in cell.paragraphs:
                for r in p.runs:
                    v=clean(r.text)
                    if v!=r.text:r.text=v
                    if r.font.highlight_color is not None:r.font.highlight_color=None

# Remove remaining version-comparison statements, keep the historical data identity.
replace('以下给出统一呈现的V3目标级提示词','以下给出统一呈现的V3目标级提示词。输入为标记原图及外扩裁剪图，不提供YOLO类别、置信度或GT。程序检查响应有效性后，按Top-1是否与YOLO同类决定接受。各批次保留其原始请求和返回记录，实验计数不因本文统一展示提示词而改写。')
replace('本文统一呈现最终V3提示词','本文统一采用V3说明目标级语义确认接口。附加decision字段不参与接受判定；程序仅在响应通过其接口校验且Top-1与YOLO同类时确认。开发、测试和同图比较各自保留原始请求与返回记录，按批次报告，不合并为同一总体效应。')
replace('表34 类别参考描述的中文释义','表34 类别参考描述的中文释义')
schema=json.loads((ART/'schema_sensitivity.json').read_text(encoding='utf-8'))
assert schema['strict']==schema['top1_only_diagnostic'] and schema['changes']==0
put('接口失败诊断进一步区分格式问题与类别分歧。221个目标请求中，19条未通过完整接口校验的响应仍可解析出合法Top-1，但这些Top-1均不与YOLO同类。仅在离线诊断中放宽至Top-1解析，四格计数仍为78、29、37、77，没有增加接受项。因此，本组主要结论不由这19条证据格式失败所驱动；正式接口和主结果保持不变。',find('5.2.3 每图计算开销')._p)

# Add a clear evidence-level statement without inventing missing end-to-end trials.
put('上述视觉、知识写入与场景变化分别构成组件实验及应用案例。当前尚未在同一个真实移除序列中，对低置信目标的实际VLM请求、图谱更新和后帧状态逐环节联合评价；所以本文报告可衔接的模块与已执行案例，不把分开的试验计为完整真机闭环。',find('6 讨论')._p)

assert len(d.inline_shapes)==images and len(d.tables)==tables
assert len(d.element.xpath('//m:oMath'))==13
newhashes={hashlib.sha256(r.target_part.blob).hexdigest() for r in d.part.rels.values() if r.reltype.endswith('/image')}
assert image_hashes==newhashes
table_digits=lambda rows:[re.findall(r'(?<![A-Za-z])\d+(?:\.\d+)?',v) for row in rows for v in row]
new_tables=[[[c.text for c in r.cells] for r in t.rows] for t in d.tables]
# Ignore version numerals only; exact numeric evidence is checked separately in audit notes.
alltext='\n'.join([p.text for p in d.paragraphs]+[c.text for t in d.tables for r in t.rows for c in r.cells])
assert 'V1' not in alltext
for token in ['129/137','94.16%','78/107','72.90%','95.07%','82.46%','20608','17684','83/83','0.02/0.40/0.80']:
    assert token in alltext,token
heading_nums=[re.match(r'^(\d+(?:\.\d+)*) ',p.text).group(1) for p in d.paragraphs if p.style.name.startswith('Heading') and re.match(r'^\d',p.text)]
assert len(heading_nums)==len(set(heading_nums)),heading_nums
d.save(OUT);assert sha(SRC)==source_hash
(ART/'manuscript_text.txt').write_text(alltext,encoding='utf-8')
(ART/'revision_audit.json').write_text(json.dumps({'source':str(SRC),'source_sha256':source_hash,'output':str(OUT),'output_sha256':sha(OUT),
 'images_preserved':images,'tables_preserved':tables,'native_equations':13,'new_api_calls':0,'new_training':False,
 'schema_diagnostic':schema,'changes':changes,'unified_prompt_exposition':'V3 only; original requests and numerical results unchanged'},ensure_ascii=False,indent=2),encoding='utf-8')
print(str(OUT))
