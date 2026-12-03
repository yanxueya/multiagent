"""Integrate audited V3 results into the existing manuscript; preserve V1/KG evidence."""
from pathlib import Path
import hashlib, json, re, sys
from docx import Document
from docx.text.paragraph import Paragraph
from docx.table import Table
from docx.shared import Cm, Pt
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from lxml import etree

sys.stdout.reconfigure(encoding='utf-8')
ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/'artifacts/manuscript_efficiency_20261016'
SRC=ROOT/'paper_experiments/docs/小论文1012_事件触发与关系约束修订稿_20261016.docx'
OUT=ROOT/'paper_experiments/docs/小论文1012_V3同图消融与效率分析整合稿_20261016.docx'
BASE=ROOT/'artifacts/whole_target_v3_same_images_20261016'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
source_hash=sha(SRC)
audit=json.loads((ART/'efficiency_audit.json').read_text(encoding='utf-8'))
assert audit['source_sha256']==source_hash
eff=audit['efficiency'];d=Document(SRC);nodes=list(d.element.body)
original_images={sha1:part.blob for sha1,part in ((hashlib.sha256(r.target_part.blob).hexdigest(),r.target_part) for r in d.part.rels.values() if r.reltype.endswith('/image'))}
original_equations=[etree.tostring(e) for e in d.element.xpath('//m:oMath')]
changes=[]
def setp(i,text):
    p=Paragraph(nodes[i],d);changes.append({'body_index':i,'before':p.text,'after':text});p.text=text
def put(text,anchor,style='Normal'):
    p=d.add_paragraph(text,style);anchor.addprevious(p._p);return p
def tab(title,rows,anchor,widths):
    p=put('表NEW '+title,anchor,'Caption');p.paragraph_format.keep_with_next=True
    t=d.add_table(rows=1,cols=len(rows[0]));t.autofit=False
    for col,w in zip(t.columns,widths):col.width=Cm(w)
    for i,vals in enumerate(rows):
        row=t.rows[0] if i==0 else t.add_row()
        pr=row._tr.get_or_add_trPr();pr.append(OxmlElement('w:cantSplit'))
        if i==0:pr.append(OxmlElement('w:tblHeader'))
        for c,v,w in zip(row.cells,vals,widths):
            c.text=str(v);c.width=Cm(w);c.vertical_alignment=1
            sh=OxmlElement('w:shd');sh.set(qn('w:fill'),'DFEAF2' if i==0 else ('F6F8FA' if i%2 else 'FFFFFF'));c._tc.get_or_add_tcPr().append(sh)
            for p in c.paragraphs:
                p.paragraph_format.space_before=Pt(3);p.paragraph_format.space_after=Pt(3);p.paragraph_format.line_spacing=1.05
                for r in p.runs:r.font.size=Pt(9);r.bold=i==0
    borders=OxmlElement('w:tblBorders')
    for side in ('top','bottom','insideH'):
        b=OxmlElement('w:'+side);b.set(qn('w:val'),'single');b.set(qn('w:sz'),'4');b.set(qn('w:color'),'C7D2DC');borders.append(b)
    t._tbl.tblPr.append(borders);anchor.addprevious(t._tbl);return t
def fig(file,caption,anchor,width=16.8):
    p=put('',anchor);p.alignment=1;p.paragraph_format.keep_with_next=True
    p.add_run().add_picture(str(BASE/'presentation_v3/figures'/file),width=Cm(width))
    put('图NEW '+caption,anchor,'Caption')
def txt(i):return Paragraph(nodes[i],d).text

# Methods: distinct threshold criteria, version provenance and metric denominators.
setp(46,txt(46).replace('本稿的V1定量实验','本稿的V1历史实验与V3同图实验'))
setp(48,txt(48).replace('四字段，不程序','四字段。程序'))
setp(133,'主要评价目标是减少错误自动输出，同时尽量保留原本正确的结果。接受精度P＝a/(a＋b)、正确保留率Q＝a/(a＋c)、错误拦截率I＝d/(b＋d)和自动覆盖率COV＝(a＋b)/N分别回答“接受的有多准、原正确项留下多少、原错误项挡住多少、多少候选自动通过”。接受错误风险R＝b/(a＋b)＝1－P，正确项误拒率FNR＝c/(a＋c)＝1－Q。无接受项时P、R不定义；分母为零的其他指标同样不强行赋值。仅在L＝1子集上，错误拦截表示错类拦截；全候选还包括未匹配预测。调用失败和unknown计入未接受，不从分母删除。')
put('风险—覆盖率图在固定候选与固定正误标签上计算。纯YOLO按置信度降序逐步保留；YOLO＋VLM先执行同类确认，再对被确认项按原YOLO置信度排序。横轴是接受数/N，纵轴是错误接受数/接受数；VLM曲线只能到达实际确认覆盖率，不能外推至100%。另以相同正确保留数比较错误输出：取YOLO排序中最短前缀，使其正确数达到VLM的正确数，再比较两者错误数。这是离线诊断，不能据此在test反向选择部署阈值。',nodes[134])
put('Tₚ控制候选发现的保留预算，Tᵣ与Tₐ控制哪些候选调用VLM或直接接受，三者的判定依据不同。固定Tᵣ＝0.40、Tₐ＝0.80时，在Tᵣ以下调整Tₚ不会改变中置信VLM调用集合；它改变的是底层候选保留量。因此不能把0.02解释为语义可靠性阈值，也不能把候选减少量直接写成API调用节省。',nodes[150])
setp(160,txt(160).replace('补做V3时先固定三个阈值比较','本次V3同图实验固定三个阈值比较'))
put('4.3.1 V1历史分层候选实验',nodes[171],'Heading 3')
a=nodes[177]
put('4.3.2 V3同图比较及计算资源测量',a,'Heading 3')
put('当前10类同图实验固定60张图像：CODD 22张、InstSeg 23张、GlassDebris 3张及实验室12张。公开48张按来源总体比例分配名额，各来源以固定盐值和文件名的SHA-256排序抽取；实验室另给12张诊断配额。不按GT、预测正误、尺寸、触边或掩膜质量挑选，原始标注按原加载规范去重后共1052个实例。结果统一在这60张图上汇总，不作自然测试总体的比例估计。冻结清单、模型哈希、完整提示词和逐请求记录保留于配套复现材料。',a)
put('M0为纯YOLO常规显示工作点conf＝0.25，M1为原图直接输入Qwen识别全部可见目标，M2为YOLO候选经V3选择性确认。M2的候选下限仍为0.02，复核区间为[0.40, 0.80)，高置信直接接受。0.25是比较展示阶段补列的常规YOLO参照，不称为预注册阈值；同时保留0.02原候选池及0.40、0.80参照，防止仅以极低阈值的输出精度评价YOLO。所有YOLO推理固定640、NMS IoU＝0.70、max_det＝300及同一模型C，没有额外掩膜NMS。',a)
put('两类云端任务使用相同qwen3.8-max服务、temperature＝0和关闭thinking的配置；M1使用整图任务适配提示词及规范化框，M2使用附录A双图V3。两者共用10类视觉描述，输出上限分别为16384和1536 token，以容纳多目标与单目标任务；已返回choices的记录均为stop结束。M1发出60次请求，M2对全部221个中置信候选发出221次请求，不以GT定位有效性决定是否调用。严格接口有效响应分别为57/60和199/221；无效响应按规则不产生自动确认，耗时及已返回usage仍计入。',a)
put('效率报告参考工程VLM研究按每图延迟和token描述资源开销的方式[20]。对第i张图，调用数nᵢ为实际请求数；VLM请求耗时Tᵢ＝Σⱼtᵢⱼ，输入和输出token分别为Uᵢ＝Σⱼuᵢⱼ、Vᵢ＝Σⱼvᵢⱼ，j遍历该图请求。各指标均在全部60张图上报告均值±样本标准差，无请求图计0。标准差描述图像间开销差异，不是均值置信区间；失败请求不剔除，缺失usage单独标记，不当作零计费。输入token包括服务返回的文本与图像输入计量，不能用提示词字数替代。',a)
put('请求计时从构造并发送HTTP请求到返回解析及接口检查结束，包含网络与云端服务等待，不包含此前的裁剪和图像编码。历史记录采用最多两个并行请求队列，因此Σtᵢⱼ是每图累计请求耗时，不是并发流水线实测墙钟延迟，也不换算为系统FPS。YOLO另在RTX 5060 Laptop GPU上以batch＝1、FP32进行本地计时：预热2次，每图重复3次并同步CUDA，取每图中位数后汇总均值±标准差；包含读取文件、predict和掩膜多边形转换，不含模型加载。当前没有覆盖裁剪、云端调度和KG写入的端到端计时，本文据此分项报告。',a)

# Preserve historical qualitative images intact in their own appendix.
end=d.element.body.sectPr
put('附录E 历史11类整图诊断与逐实例展示',end,'Heading 1')
put('本附录保留历史证据及原三方法实例图，用于说明目标定位与语义确认的分工；旧11类计数不与正文当前10类V3结果合并。',end)
for i in range(186,195):end.addprevious(nodes[i])
setp(185,'5.2 当前10类V3同图消融与资源开销')
nodes[195].getparent().remove(nodes[195])
a=nodes[196]
put('5.2.1 原图识别、整图VLM与选择性确认',a,'Heading 3')
put('三种方法使用相同60张原图和1052个参考GT。为比较不输出掩膜的整图VLM，主表统一采用类别无关Box IoU≥0.50的一对一匹配：D为输出数，M为匹配GT数，T为匹配且类别正确数。每种方法在自己的最终输出集合上重新配对；输出精度为T/D，正确识别召回为T/1052。这里的固定工作点比例不等同于第5.1节跨阈值的Mask mAP。',a)
tab('当前10类60张同图结果（统一Box IoU50口径）',[
 ['方法','输出D','匹配M','正确T','输出精度T/D','正确召回T/1052'],
 ['M0：YOLO，conf≥0.25','1106','962','912','82.46%','86.69%'],
 ['M1：整图Qwen','926','826','723','78.08%','68.73%'],
 ['M2：YOLO＋V3','892','863','848','95.07%','80.61%'],
 ],a,[4.0,1.5,1.5,1.5,4.2,4.7])
put('M0比M1多获得189个正确匹配目标（912－723），说明本组图像上专用检测前端提供了更充分的目标发现。M2相对M0将输出精度提高12.61个百分点，但正确匹配数由912减至848，正确识别召回下降6.08个百分点。因此，M2的作用是筛选可靠输出，不是新增目标或提高掩膜质量。三组定位召回M/1052依次为91.44%、78.52%和82.03%。M1与M2承担不同任务，差异包含定位来源、构图与输出要求，不能全部归因于单个提示词因素。',a)
fig('three_method_comparison.png','同一60张图像上三种方法的输出精度与正确识别召回。使用原始GT及统一Box匹配；精度与召回共同呈现选择性确认的收益和拒绝代价。',a)
put('5.2.2 错误拦截、正确保留与风险—覆盖率',a,'Heading 3')
put('为隔离VLM自身的作用，固定C≥0.02的1566个候选与GT掩膜配对，之后只改变接受决策，不重新分配GT。掩膜在320×320栅格上计算IoU，以0.50为匹配下限，先最大化匹配数量、再最大化IoU总和。定位且原类别正确记为正确，其余记为错误。下表首先报告实际调用的全部221项，再给出其中135项离线定位有效的条件诊断；135项不是调用前筛选的输入。',a)
tab('V3复核分支的固定候选四格计数',[
 ['分析集合','正确接受a','错误接受b','正确拒绝c','错误拦截d','候选N'],
 ['全部中置信候选','78','29','37','77','221'],
 ['其中定位有效','78','2','37','18','135'],
 ],a,[5.4,2.4,2.4,2.4,2.4,2.4])
tab('V3确认指标的分子、分母与结果',[
 ['指标','全部221项','定位有效135项'],
 ['接受精度P','78/107＝72.90%','78/80＝97.50%'],
 ['接受错误风险R','29/107＝27.10%','2/80＝2.50%'],
 ['正确保留率Q','78/115＝67.83%','78/115＝67.83%'],
 ['正确项误拒率FNR','37/115＝32.17%','37/115＝32.17%'],
 ['错误拦截率I','77/106＝72.64%','18/20＝90.00%'],
 ['自动覆盖率COV','107/221＝48.42%','80/135＝59.26%'],
 ],a,[6.0,5.7,5.7])
put('全部中置信候选原有115项正确、106项错误。V3保留78项正确并拦截77项错误，同时拒绝37项原本正确的结果。定位有效子集中的97.50%确认精度与90.00%错类拦截说明语义确认的条件作用，但不能替代全部221项的72.90%。两种口径的错误接受相差27项，来自未达固定掩膜匹配标准的确认候选；未匹配还可能涉及重复预测或GT缺标，不能直接认定全部是无物体或掩膜损坏。',a)
fig('medium_risk_coverage.png','V3复核分支的风险—覆盖率关系。左：全部221项；右：135项离线定位有效候选。蓝线为YOLO置信度排序，紫线为同类确认后再按原置信度排序；星号为不再附加置信度截断的实际V3确认结果。曲线采用固定候选正误标签，条件图不代表在线GT门控。',a)
put('在全部221项内，YOLO仅按置信度排序，需要保留前126项才能达到78项正确，其中48项错误；V3保留107项达到相同78项正确，其中29项错误。在相同正确保留数下少输出19项错误，提供了比单点精度更直接的筛选证据。这是本面板的实测差值，不将它写成新增19个正确目标，也不据此声称已证明自然候选总体的统计稳定增益。',a)
put('放回1566项完整候选池，M2接受835项正确、57项错误，拒绝102项正确、拦截572项错误：精度835/892＝93.61%，风险57/892＝6.39%，正确保留835/937＝89.11%，错误拦截572/629＝90.94%，覆盖892/1566＝56.96%。该完整流程的拦截包含低置信暂缓和VLM确认两部分，90.94%不能全部归因于VLM。相同固定配对下，常规YOLO接受896项正确、210项错误；M2减少153项错误，同时少保留61项正确。这里固定掩膜配对与前表最终集合Box配对不同，835不与848混用。',a)
put('5.2.3 每图计算开销与调用成本',a,'Heading 3')
def ms(name):return f"{eff[name]['mean_ms']:.2f} ± {eff[name]['sd_ms']:.2f}"
def stat(task,key,scale=1):
    q=eff[task][key];return f"{q['mean']/scale:.2f} ± {q['sd']/scale:.2f}"
tab('60张同图实验的计算开销（均值±标准差）',[
 ['方法','调用数\n次/图','本地YOLO\nms/图','VLM请求耗时\ns/图','输入token\n千token/图','输出token\n千token/图'],
 ['M0：YOLO','0',ms('standard_yolo'),'—','0','0'],
 ['M1：整图Qwen',stat('whole','requests_per_image'),'—',stat('whole','seconds_per_image'),stat('whole','input_tokens_per_image',1000),stat('whole','output_tokens_per_image',1000)],
 ['M2：YOLO＋V3',stat('target','requests_per_image'),ms('m2_frontend'),stat('target','seconds_per_image'),stat('target','input_tokens_per_image',1000)+'†',stat('target','output_tokens_per_image',1000)+'†'],
 ],a,[3.0,2.4,2.8,3.2,3.0,3.0])
put('注：全部列均按60张图汇总；M2中26张图无中置信请求，仍计入均值及标准差。VLM耗时是每图请求时长之和，包含失败请求，非完整流水线墙钟延迟；本地YOLO单独测量。† M1有60/60条usage，M2有220/221条；M2的token为已记录量，1条服务拒绝请求的usage缺失，故属于总开销的已知下界。token标准差也仅反映已记录量，不能解释为缺失请求实际免费。',a)
put('M1累计输入92020、输出127781 token，合计219801；M2已记录输入336437、输出31907 token，合计368344。均摊至60张图，总token分别为3.663和6.139千token/图，后者已知量高67.58%。M2虽然只处理部分候选，但每个目标请求重复携带类别描述及双图，输入开销抵消了较短输出的节省。因此，选择性调用相对于“所有候选都调用”节省请求，并不意味着它相对于“一张原图调用一次”也更省token。',a)
put('M1累计请求耗时为2208.17秒，M2为1155.11秒；每图分别为36.80±29.85秒和19.25±29.41秒。目标复核单次平均约5.23秒，但每图平均3.68次请求，不能把5.23秒报告为整图处理时间。整图枚举需要更长输出，目标请求则输出较短；加上云端排队及网络因素，这些值描述本轮实际服务开销，不构成严格受控的模型推理加速比。本文的工程收益是可靠输出与调用预算的取舍，而不是证明实时运行或全面降低token成本。',a)

# Historical costs remain traceable, but do not overload the main efficiency table.
put('附录F V1历史请求成本与统计范围',end,'Heading 1').paragraph_format.page_break_before=True
setp(226,txt(226).replace('累计请求墙钟时间','累计请求耗时'))
for i in range(224,228):end.addprevious(nodes[i])
setp(223,'5.4.1 V1资源记录与V3效率测量的边界')
put('V1验证和测试缓存的成本记录保留于附录F。它们以单个目标请求为统计单位，不能直接与第5.2.3节“全部60张图、含无请求图”的每图均值比较；V1缓存子集也不是本次新增调用。V3效率主表统一列出本地前端时间、云端每图累计请求耗时及输入/输出token，避免将API时间、模型推理时间和流水线延迟混为同一指标。',nodes[228])
setp(230,txt(230).replace('不能据此声称完成了V3视觉实验','本节知识写入仍以V1为来源，与第5.2节新V3视觉调用分别计量'))
setp(252,txt(252).replace('输出量及同K对照','输出量、风险—覆盖率及相同正确保留数对照'))
setp(257,'对于RQ1，V1公开测试的237项定位有效候选中，同类确认拦截41/49个错类并保留129/188个正确项，确认精度为94.16%；完整400项的接受精度为62.32%。新增60张V3同图实验进一步表明，选择性系统的统一Box输出精度为95.07%，正确识别召回为80.61%，常规YOLO分别为82.46%和86.69%。在实际调用的221项中，V3保留78项正确、拦截77项错误；相同正确保留数下，比YOLO置信度排序少输出19项错误。收益体现为更可靠的接受子集，同时承担正确项误拒和更高的已记录token开销；该机制不增加正确目标或修复掩膜。')
setp(258,txt(258).replace('后续应以新的V3调用、保持存在的变化对照和真实执行反馈检验扩展场景','后续应以未见场景、保持存在的变化对照和真实执行反馈检验扩展场景'))
setp(3,'建筑废弃物分拣需要在视觉结果的可靠性与复核开销之间取舍，并在场景变化后保留可追溯的任务状态。本文提出选择性视觉语言确认与事件驱动知识图谱方法：YOLO11n-seg生成实例掩膜和类别假设，三个验证开发阈值控制候选保留、VLM复核及高置信直接接受；有效VLM Top-1与原类别一致时确认，不自动改类。长期类别知识、短期场景记忆及动作与观测事件分别表示处理先验、当前对象和变化依据。统一10类后，模型C在公开与实验室测试集的Mask mAP50–95分别为68.52%和92.37%。在固定60张V3同图比较中，选择性系统的统一Box输出精度为95.07%，高于常规YOLO的82.46%，正确识别召回则由86.69%降至80.61%。实际调用的221项中，VLM保留78项正确、拦截77项错误；相同正确保留数下，比YOLO置信度排序减少19项错误输出。资源统计显示，目标复核的累计请求耗时较低，但已记录token总量高于整图单次调用。知识应用通过真实响应写入、17组RGB变化和50次确定性软件回放检验来源追踪与给定分支的状态更新。研究将更可信的接受子集与可查询的任务知识关联，明确了语义确认的拒绝代价与应用边界。')
put('[20] Chen X, Zou Z. Are large pre-trained vision language models effective construction safety inspectors. Data-Centric Engineering, 2026, 7: e11. https://doi.org/10.1017/dce.2026.10044',nodes[279])

# Bring previously pending protocol appendix into line with completed work.
setp(321,'附录D 当前10类同图实验协议与补充工作点')
setp(322,'本附录记录第5.2节已完成实验的抽样与比较口径。固定C、三阈值及V3，区分YOLO定位、整图VLM定位与目标级确认的职责。没有依据VLM答案替换清单图像，也没有因接口失败删去困难图。')
Table(nodes[324],d).cell(4,3).text='固定混合比较面板的实验室配额'
setp(325,'各来源按固定盐值、来源和文件名的SHA-256排序选取；筛选过程不读取预测正确性、尺寸或GT匹配。60张是预算约束下的诊断规模，不是功效分析保证的充分样本量。同图及连续帧物体并不独立。本轮主结果按完整60张汇总，公开48张和实验室12张共同定义固定比较面板，不以混合比例代表全部测试总体。既有test已被查看，称冻结同图比较，不称新的外部独立测试。')
Table(nodes[327],d).cell(1,1).text='原图→conf≥0.25框/掩膜/类别；另报0.02候选池'
Table(nodes[327],d).cell(3,1).text='同一C的conf≥0.02候选；[0.40,0.80)双图确认；不改类/掩膜'
setp(329,'纯YOLO在相同60张上的补充参照为：conf≥0.02时D/M/T＝1566/1012/938，输出精度59.90%、正确召回89.16%；conf≥0.40为1006/923/887、88.17%和84.32%；conf≥0.80为785/775/764、97.32%和72.62%。这说明提高纯YOLO置信度也能提高精度，但会减少正确输出。主表采用0.25常规参照，另以固定候选错误拦截、正确保留和风险—覆盖率评价语义复核，不从这些测试结果重新择优确定部署阈值。')
setp(332,'实际60张中C≥0.02共有1566项，中置信221项（公开216、实验室5），其中34张图触发至少一次目标调用。M1实际请求60次，M2实际请求221次，本次正文整理复用这些冻结记录，没有再次请求VLM。严格有效响应共256/281；失败响应的请求时间及可获得usage保留。M1的2条坐标越界及1条证据字段问题、M2的19条证据列表问题、2条JSON问题及1条服务拒绝均按原接口处理。完整manifest、evaluation_key、responses_qwen及效率审计文件共同构成复现依据。')

# Synchronize later completed KG checks, without rerunning or reclassifying them.
kgart=ROOT/'artifacts/selective_risk_kg_sequences_20261016'
kgseq=json.loads((kgart/'sequence_summary.json').read_text(encoding='utf-8'))
kgtests=json.loads((kgart/'test_results.json').read_text(encoding='utf-8'))
assert kgseq['compared_states']==kgseq['equal_current_states']==24
assert kgtests['run']==83 and not kgtests['failures'] and not kgtests['errors']
setp(97,'上述关系模式由受支持的Python写入接口执行：校验关系端点及必需关系，限制当前CANDIDATE_OF和CONFIRMED_AS分别至多一条，并把复核事件绑定至目标最新检测。新观测或待复核状态撤销当前有效确认，历史检测及复核证据保留。迟到或重复响应不得覆盖当前候选。第5.5.4节报告新增反例及连续序列验证；这些检查限定于受测接口，不等同于任意并发和故障下的数据库事务保证。')
setp(111,'新产生的中置信候选若出现复核分歧，不建立当前CONFIRMED_AS。已有历史确认的目标产生新观测时，先撤销旧的当前确认，再由当次响应决定是否确认新假设；旧判断仍通过事件查询。当前E4人工单目标路径不创建ExecutionEvent，按观测协议解释completed；语义确认与任务完成保持分离。')
put('此外，补充三组固定物体身份的模拟连续序列，每组4个Scene、8个处理检查点。普通当前记录模型A与事件知识状态模型B接收相同输入并执行相同状态规则，比较当前状态、确认撤销及历史依据查询。模拟响应明确标记，不计入视觉精度；此实验检验表示与更新机制，不评价数据库引擎或真实机器人性能。',nodes[179])
setp(247,'360/360属于原S0用例的事件关系检查，不能追溯增加后来补充的约束。新增关系端点矩阵、确认唯一性及连续观测验证在下节单独报告，历史S0计数保持不变。')
a=nodes[251]
put('5.5.4 连续证据冲突、确认撤销与历史追溯',a,'Heading 3')
put('补充实验固定同一物体身份，使其依次经历YOLO候选、VLM同类确认、新观测冲突、待复核及重新确认。三例分别涉及wood/metal、hard_plastic/soft_plastic及tile/mineral_aggregate；最后一例包含无效响应。新类别变化由新一轮YOLO假设产生，VLM仍只确认当次类别，不修改旧观测。每组4个Scene、8个处理状态，共24个检查点，物理执行尝试为0。',a)
tab('连续知识状态的同输入对照及契约验证',[
 ['检查内容','普通当前记录A','事件知识状态B'],
 ['当前类别、识别与任务状态','24个检查点均可查询','24/24与A一致'],
 ['当前确认唯一性','单值字段和状态规则保证','当前关系数量及状态契约保证'],
 ['旧确认和冲突来源','更新后不完整保留旧依据','保留24条事件，三例旧依据均可查询'],
 ['响应属于哪次观察','保存当前来源','Scene与detection_event_id绑定'],
 ['写入与边界反例','使用对应字段约束，不记为图关系失败','相关回归测试83/83通过；端点矩阵3380组合，30种合法'],
 ],a,[5.2,5.8,6.4])
put('A同样执行正确状态更新，不被故意设计为冲突基线；B的增量是保留事件来源并执行显式关系契约。三例中当前确认均至多一条，分歧或无效响应后不保留当前有效确认，历史依据仍可追溯。测试还覆盖错误端点、迟到及重复响应、必需关系缺失与线性场景链成环。83项为软件测试数，3380为端点类型组合数，均不是独立物理样本量。结果来自既有保存记录，本次文稿整合没有再次运行感知或API。',a)
put('这项对照支持当前事实与历史依据分离的设计价值，不证明图数据库普遍优于关系数据库；增加事件表、外键及相应校验也能实现同类能力。本轮验证Python内存写入、接口及Cypher生成，没有在线Neo4j并发压测，也没有完整历史状态重建或真机动作试验。',a)
setp(254,'知识状态采用“当前有效关系＋历史事件证据”。新增受控序列和软件反例已检验关系端点、确认唯一性、过期确认撤销及响应来源绑定；这些结果不等于完整版本化快照或任意时刻图谱重建，也未覆盖多进程并发和任意故障回滚。图谱提供的是可查询的状态与依据，不能仅凭事件记录推断真实动作成功。')
setp(320,'补充实现已验证错误端点拒绝、当前确认唯一性、待复核撤销当前确认、迟到与重复响应处理，以及线性场景关系约束。结果见第5.5.4节；历史检测与复核事件继续保存，当前确认被替换不等于删除历史。验证范围为受支持接口及保存的软件测试记录，不是在线数据库或机器人安全认证。')
setp(258,txt(258).replace('S0回放检验了预设状态更新约束','S0回放检验了预设状态更新约束，新增三组连续序列在24个检查点与普通记录保持相同当前状态，并保留历史确认与冲突依据'))

# Renumber all captions and existing references once after moving historical sections.
maps={'表':{},'图':{}};counts={'表':0,'图':0};caps=set()
for p in d.paragraphs:
    m=re.match(r'^(表|图)(\d+|NEW) ',p.text)
    if m:
        kind,old=m.groups();counts[kind]+=1
        if old!='NEW':maps[kind][old]=str(counts[kind])
        p.text=re.sub(r'^(表|图)(?:\d+|NEW)',kind+str(counts[kind]),p.text)
        if kind=='表':p.paragraph_format.keep_with_next=True
        caps.add(p._p)
for p in d.paragraphs:
    for run in p.runs:
        # Protect the caption's leading number but update embedded cross-references.
        s=run.text;lead=''
        if p._p in caps:
            m=re.match(r'^[表图]\d+ ',s)
            if m:lead=m.group();s=s[len(lead):]
        s=re.sub(r'([表图])(\d+)',lambda m:m[1]+maps[m[1]].get(m[2],m[2]),s)
        if lead+s!=run.text:run.text=lead+s

# Source evidence is preserved byte-for-byte where it carries images/equations.
assert len(d.inline_shapes)==audit['images']+2
assert [etree.tostring(e) for e in d.element.xpath('//m:oMath')]==original_equations
newimages={hashlib.sha256(r.target_part.blob).hexdigest() for r in d.part.rels.values() if r.reltype.endswith('/image')}
assert set(original_images)<=newimages
assert len(d.tables)==audit['tables']+5
text='\n'.join(p.text for p in d.paragraphs)
for stale in ['本轮仅完成清单与协议','新增比较尚未调用','本次新增HTTP请求为0','累计请求墙钟时间','不程序','附录D 当前10类同图对照的补充实验方案（待运行）']:
    assert stale not in text,stale
d.save(OUT)
assert sha(SRC)==source_hash
report={'source':str(SRC),'source_sha256':source_hash,'output':str(OUT),'output_sha256':sha(OUT),'tables':len(d.tables),'images':len(d.inline_shapes),'native_equations':len(original_equations),'all_source_images_preserved':True,'all_source_equations_preserved':True,'new_api_calls':0,'local_benchmark_conf':0.02,'changes':changes,'caption_mapping':maps}
(ART/'integration_audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
(ART/'integrated_text.txt').write_text(text,encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k not in ('changes','caption_mapping')},ensure_ascii=False,indent=2))

