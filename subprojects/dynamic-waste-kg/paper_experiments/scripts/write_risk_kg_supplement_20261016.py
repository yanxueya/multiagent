"""Author the evidence supplement from replay outputs (bundled Python required)."""
from pathlib import Path
import json
from docx import Document
from docx.shared import Cm,Pt,RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/'artifacts/selective_risk_kg_sequences_20261016'
DOCS=ROOT/'paper_experiments/docs'
STEM='选择性风险与连续知识状态验证_20261016'
r=json.loads((ART/'risk_summary.json').read_text(encoding='utf-8'))
s=json.loads((ART/'sequence_summary.json').read_text(encoding='utf-8'))
tests=json.loads((ART/'test_results.json').read_text(encoding='utf-8'))
cases=json.loads((ART/'knowledge_sequences.json').read_text(encoding='utf-8'))
o=r['results']['original'];e=r['results']['post_E_sensitivity']
assert tests['run']==83 and not tests['failures'] and not tests['errors']
d=Document();md=[]
sec=d.sections[0];sec.page_width=Cm(21);sec.page_height=Cm(29.7)
sec.top_margin=sec.bottom_margin=Cm(2);sec.left_margin=sec.right_margin=Cm(2)
for name in ('Normal','Title','Subtitle','Heading 1','Heading 2','Caption'):
    style=d.styles[name];style.font.name='Times New Roman';style._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'宋体')
    style.font.color.rgb=RGBColor(0,0,0)
    style.font.size=Pt(10.5 if name=='Normal' else {'Title':17,'Subtitle':11,'Heading 1':14,'Heading 2':12,'Caption':9}[name])
    style.paragraph_format.space_after=Pt(6)
    style.paragraph_format.line_spacing=1.2
    if name.startswith('Heading'):style.paragraph_format.keep_with_next=True
    for border in list(style._element.xpath('./w:pPr/w:pBdr')):
        border.getparent().remove(border)
d.styles['Subtitle'].font.italic=False
sec.footer.paragraphs[0].alignment=1
field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');sec.footer.paragraphs[0]._p.append(field)


def p(text,style=None):
    para=d.add_paragraph(text,style);md.append(text+'\n');return para
def h(text,level=1):
    d.add_heading(text,level);md.append('#'*level+' '+text+'\n')
def page(title):
    d.add_page_break();h(title)
def table(title,headers,rows,widths=None):
    p(title,'Caption').paragraph_format.keep_with_next=True
    t=d.add_table(rows=1,cols=len(headers));t.autofit=False
    widths=widths or [17/len(headers)]*len(headers)
    for col,w in zip(t.columns,widths):col.width=Cm(w)
    for idx,vals in enumerate([headers]+rows):
        row=t.rows[0] if idx==0 else t.add_row()
        rp=row._tr.get_or_add_trPr();rp.append(OxmlElement('w:cantSplit'))
        if idx==0:rp.append(OxmlElement('w:tblHeader'))
        for cell,value,w in zip(row.cells,vals,widths):
            cell.width=Cm(w);cell.text=str(value);cell.vertical_alignment=1
            sh=OxmlElement('w:shd');sh.set(qn('w:fill'),'E6EEF4' if idx==0 else ('F5F7F9' if idx%2 else 'FFFFFF'));cell._tc.get_or_add_tcPr().append(sh)
            for pp in cell.paragraphs:
                pp.paragraph_format.space_after=Pt(3);pp.paragraph_format.space_before=Pt(3);pp.paragraph_format.line_spacing=1.12
                for rr in pp.runs:rr.font.size=Pt(9);rr.bold=idx==0
    borders=OxmlElement('w:tblBorders')
    for side in ('top','left','bottom','right','insideH','insideV'):
        b=OxmlElement('w:'+side);b.set(qn('w:val'),'single');b.set(qn('w:sz'),'4');b.set(qn('w:color'),'D9D9D9');borders.append(b)
    t._tbl.tblPr.append(borders)
    md.append('| '+' | '.join(headers)+' |\n| '+' | '.join(['---']*len(headers))+' |\n'+'\n'.join('| '+' | '.join(map(str,row))+' |' for row in rows)+'\n')
def equation(prefix,num=None,den=None,suffix=''):
    pp=d.add_paragraph();pp.alignment=1
    om=OxmlElement('m:oMath')
    def run(parent,txt):
        mr=OxmlElement('m:r');mt=OxmlElement('m:t');mt.text=txt;mr.append(mt);parent.append(mr)
    run(om,prefix)
    if num is not None:
        frac=OxmlElement('m:f')
        a=OxmlElement('m:num');b=OxmlElement('m:den');run(a,num);run(b,den);frac.extend([a,b]);om.append(frac)
    if suffix:run(om,suffix)
    pp._p.append(om);md.append('`'+prefix+(f'({num})/({den})' if num is not None else '')+suffix+'`\n')
def figure(name,caption):
    pp=d.add_paragraph();pp.alignment=1;pp.paragraph_format.keep_with_next=True
    pp.add_run().add_picture(str(ART/name),width=Cm(16.8))
    p(caption,'Caption');md.append(f'![{caption}](../../artifacts/selective_risk_kg_sequences_20261016/{name})\n')
def pct(x):return f'{x*100:.2f}%'


p('选择性视觉确认与连续知识状态验证','Title')
p('风险覆盖关系 事件溯源与状态契约补充实验','Subtitle')
p('本补充实验回答两个问题：VLM只确认YOLO时，是否能够以较小的正确结果损失拦截错误输出；同一物体持续出现新证据时，知识状态能否撤销过期确认并保留历史依据。视觉部分离线重放已有V3缓存，知识状态部分运行当前实现的受控模拟序列。两部分证据分别报告。')
h('1 主要评价目标与实现取舍')
p('建议将主要工程目标确定为“给定正确结果保留水平时，减少错误自动输出”。接受错误风险与覆盖率用于展示取舍，正确保留率和错误拦截率解释机制。这个目标与确认型VLM一致，不要求其修改类别、补检或修复掩膜，也不需要增加一套风险权重或新的学习器。')
table('表1 评价目标的选择',['备选目标','当前适配性','本轮处理'],[
 ['总体单点精度','少输出即可提高，无法区分信息增益与简单拒绝','保留为描述量，不单独支撑收益'],
 ['正确保留约束下减少错误','直接对应确认器功能；现有候选缓存即可复算','作为主评价目标'],
 ['材料风险敏感筛选','需明确危害标签、错误代价与执行情境','不引入主评价'],
 ['特定易混淆类别可靠性','需要足够的每类错误样本，易受小样本影响','作为后续分层诊断，不挑有利类别作主结论']
],[3.4,8.0,5.6])
p('风险—覆盖率是选择性预测的常见评价形式[1]。这里的风险采用0–1错误率，指自动接受结果中定位或分类错误的比例，不等同于机械臂伤害概率或材料危险度。本研究借用其评价形式，不采用SelectiveNet的网络结构或训练方法。')
p('当前最有力的结果来自条件语义子集：相同保留107个正确结果时，YOLO排序留下22个错误，VLM确认留下7个。对包含定位无效项的全部400个中置信候选，同样比较为100个对97个错误。由此，语义拦截作用明确，而自然候选总体的稳定工程增益仍不能据此确立。')

page('2 冻结数据与指标定义')
p('本轮使用EVALV3编号的700项公开validation诊断面板及冻结四字段V3响应。该面板来自597张图像，置信度0.30–0.90的七层各100项，经过预测掩膜去重和代理簇分散取样；不是700张图像，也不是自然候选总体的简单随机样本。没有加入尺寸或边缘筛选，没有重新调用API。历史PRB编号700项和CTEST编号400项属于另一批旧提示词证据，不与本面板混算。')
p('原冻结配对先在完整候选池中进行类别无关一对一mask IoU≥0.50匹配。L=1表示得到有效定位匹配；Y=1表示L=1且YOLO类别与匹配GT一致。GT只生成离线评价标签。定位有效子集是调用之后的分析分组，不是运行时可以用GT判断的调用前置条件。')
table('表2 同候选四格计数',['VLM结果','YOLO结果正确 Y=1','YOLO结果错误 Y=0'],[
 ['接受原类别','a：正确且接受','b：错误但接受'],['转入待复核','c：正确但未接受','d：错误且被拦截']
],[4.4,6.3,6.3])
p('N=a+b+c+d是固定评价池内候选总数；接受数K=a+b。无效响应和调用失败留在分母中，按未确认处理。下式中每个分母的候选范围均与分子相同。')
equation('覆盖率 φ = ','a + b','N')
p('在原来的N个候选中，有多少比例自动输出；不是相对于所有GT的检测召回。')
equation('接受错误风险 R = ','b','a + b')
p('自动输出中错误占多少；接受精度等于1−R。没有任何输出时R未定义，不能填为0。')
equation('正确保留率 Q = ','a','a + c')
p('原本正确的YOLO候选保留下来多少；不等同于完整图像上的mask recall。')
equation('错误拦截率 I = ','d','b + d')
p('原本错误的YOLO候选中，有多少被转入待复核。它必须与Q同时报告，因为全部拒绝也能得到I=100%。')

page('3 相同正确保留率的计数结果')
labels=[('中置信全部候选','medium_vlm'),('中置信且定位有效','medium_localized_vlm'),('700项三阈值面板','all700_r2'),('面板中定位有效子集','localized_r2')]
table('表3 原冻结配对下的接受与拒绝',['评价范围','N','a','b','c','d'],[
 [label,o[key]['n'],o[key]['correct_accepted'],o[key]['wrong_accepted'],o[key]['correct_deferred'],o[key]['wrong_intercepted']] for label,key in labels
],[6.0,2.2,2.2,2.2,2.2,2.2])
table('表4 相同正确结果保留数量的YOLO对照',['评价范围','两方法保留正确数','YOLO错误数','VLM错误数','少输出错误数'],[
 [label,o[key]['correct_accepted'],o[key]['same_correct_retention_yolo']['wrong_accepted'],o[key]['wrong_accepted'],o[key]['wrong_output_reduction_at_same_correct_retention']] for label,key in labels
],[5.4,3.0,2.8,2.8,3.0])
p('对照构造：把同一评价池按YOLO置信度降序排列，同分按候选ID排序。沿该排序保留达到a个正确候选所需的最短前缀，读取其中错误数。这个前缀的终点用于离线等正确保留比较，不是利用GT选择线上阈值。它与同输出量Top-K对照回答不同问题，因此本表3个错误的差值不与历史“多2个正确结果”混称。')
h('3.1 条件语义收益的具体计算',2)
p('中置信且定位有效子集N=210，其中原YOLO正确169项、错误41项。VLM接受114项，正确107项、错误7项；其余96项中有62项原本正确、34项原本错误。')
p('接受精度=107/114=93.86%；接受错误风险=7/114=6.14%；覆盖率=114/210=54.29%；正确保留率=107/169=63.31%；错误拦截率=34/41=82.93%。同样保留107个正确结果时，YOLO排序需要接受129项，其中22项错误；VLM的错误输出减少15项，即15/22=68.18%。')
h('3.2 为什么不能直接推广到全部候选',2)
p('在全部400个中置信候选上，接受204项中有97项错误，接受错误风险为47.55%。其中90项是接受但定位无效的候选，另7项是定位有效但类别错误。相比同样保留107个正确结果的YOLO，错误数仅从100降至97。VLM对语义的确认不能代替实例几何有效性判断。')

page('4 风险与覆盖率的关系')
figure('risk_coverage_original.png','图1 原冻结配对下的风险覆盖关系与等正确保留对照。左列为全部400个中置信候选，右列为其中210个定位有效候选。星号是冻结同类确认规则的实际工作点。')
p('上排横轴为自动接受覆盖率，纵轴为接受错误风险，曲线越低表示该覆盖水平下错误越少。下排横轴为正确保留率，纵轴为错误输出个数；竖虚线连接相同正确保留率下的两方法结果。右列展示明确语义筛选作用，左列暴露定位无效候选带来的总体限制。')
p('曲线生成方式：在固定0.40≤p<0.80候选池内，YOLO按置信度形成嵌套接受集合；VLM先执行固定Top-1同类确认，再用相同置信度排序逐步保留其中候选。后者只画到其可达到的最大覆盖率，不把拒绝项补回以延长曲线。排序截点仅为离线诊断参数，未增加运行时第四阈值，也未修改Tp、Tr或Ta。')
p('这里没有用曲线重新选择参数，也没有计算不完整覆盖范围上的全域AURC。图展示该面板的经验关系，不附加“总体显著优于”的解释；多实例同图和连续帧关联仍限制统计外推。')

page('5 固定去重后候选池的敏感性分析')
figure('risk_coverage_post_E_sensitivity.png','图2 去重后共同候选池重新配对的敏感性结果。响应、阈值、接受集合和图像未变，只改变固定配对所依据的候选池；不得选择较好口径覆盖原结果。')
p('去重后固定池口径下，中置信定位有效数为268，YOLO正确205项。VLM接受142项，其中130项正确、12项错误：接受精度130/142=91.55%，正确保留率130/205=63.41%，错误拦截率51/63=80.95%。同样保留130个正确结果时，YOLO留下30个错误，VLM留下12个，减少18项。')
p('同一口径的全部400项中，VLM接受204项，130项正确、74项错误；对应YOLO错误数为78，差值仅4项。两种配对口径都呈现相同结构：定位有效子集的语义筛选收益较强，全部候选的增量较小。完整700项三阈值面板的差值分别为3项和4项，不构成自然总体稳定收益证明。')
p('本轮没有增加API调用。700项面板内R2仅需400项VLM调用，较全部700项复核减少300项，约42.86%；该成本比较针对全复核方案，不能解释成比不调用VLM的纯YOLO更省算力。')

page('6 连续知识状态的更新契约')
p('知识状态采用“当前有效关系＋历史事件证据”。当前候选与当前确认分别至多一个，旧的类别判断通过历史检测和复核事件保留。新证据出现后，旧确认不能继续无条件代表当前状态。事件溯源的设计用于说明记录由哪些观测和处理活动产生，与PROV-DM的来源描述目的相容[2]，但本实现不是完整PROV本体实现。')
equation('当前确认集合 Γₜ(o)： |Γₜ(o)| ∈ {0, 1}')
equation('recognition_status = accepted ⇒ |Γₜ(o)| = 1')
p('待复核状态不保留当前有效确认，即|Γₜ(o)|=0。')
equation('Hₜ₊₁ = Hₜ ∪ {eₜ₊₁}')
p('o为同一物体实例，t为处理顺序，Γ是当前CONFIRMED_AS关系集合，H为历史事件集合。最后一式表达受支持写入接口下的追加式证据；当前关系可以撤销，历史事件不因此删除。它不表示已经实现任意时刻整个图谱的完整重建。')
table('表5 当前实现的核心写入契约',['对象或事件','约束及作用'],[
 ['ObjectInstance → 类别','当前CANDIDATE_OF与CONFIRMED_AS分别至多一条；确认必须匹配accepted状态和当前类'],
 ['DetectionEvent','关联一个Scene与实例；已知类别关联PROPOSED；保存前一状态和当次观察'],
 ['VLMReviewEvent','关联目标、当次类别、Scene及detection_event_id；不生成新Scene'],
 ['迟到或重复VLM响应','检测事件必须是目标最新检测；同一检测的响应不重复写入'],
 ['Scene → NEXT_SCENE','线性序列至多一个直接后继和前驱；拒绝环'],
 ['事件关系写入','先校验端点与必要关系再提交；已提交事件关系不可事后任意增添'],
 ['增量Neo4j导出','刷新本次实例的当前类别边，保留事件证据；避免MERGE留下旧确认']
],[5.0,12.0])
p('类别确认与任务状态分离。确认不使任务自动完成；人工移除按新观测创建SceneTransitionEvent并更新任务状态，不创建机器人ExecutionEvent，也不增加真实执行次数。跨图像身份由显式stable_track_id提供，本轮不是自动跟踪性能实验。')

page('7 三组连续事件示例与实际运行结果')
figure('knowledge_state_timeline.png','图3 三组受控模拟序列。每列为一次处理检查点；无当前确认时用none表示，历史确认依据仍保存在B的事件记录中。S3的移除改变任务状态，不改写已确认的类别历史。')
table('表6 三组模拟输入及恢复路径',['案例','首次确认','新证据与复核','重新观察后的结果'],[
 ['木材与金属','YOLO wood，VLM wood','新YOLO metal，VLM wood；分歧待复核','新YOLO wood，VLM wood；再次确认wood'],
 ['软硬塑料','YOLO hard_plastic，VLM同类','新YOLO soft_plastic，VLM hard_plastic；分歧','新YOLO soft_plastic，VLM同类；确认当前新假设'],
 ['瓷砖与骨料','YOLO tile，VLM tile','新YOLO mineral_aggregate；响应无效','重观测YOLO tile，VLM tile；再次确认tile']
],[3.0,3.9,5.0,5.1])
p(f'3组序列各包含4个Scene和8个处理状态，共{s["compared_states"]}个检查点。A/B当前状态一致{s["equal_current_states"]}/{s["compared_states"]}，B保留{s["events"]}条事件依据；每组当前确认始终至多一条，旧确认依据可查询，物理尝试数为0。')
p('软硬塑料案例中的类别变化来自新一轮YOLO提出的新假设，VLM只确认该假设，没有在旧观测上直接用VLM类别替换YOLO。无效响应案例保留invalid原因，与语义disagree区分。三例均使用SIMULATED_RESPONSE_NO_API标记，属于状态机制验证，不计入视觉精度或真实移除成功率。')

page('8 普通记录模型与知识状态模型对照')
p('A保存当前类别、当前确认、识别状态、任务状态、最新Scene及来源，按同样规则更新，采用单值字段保证当前确认唯一。B使用同一组输入和状态规则，额外保存事件及其关系并执行写入契约。A不是一个故意不做校验的错误基线；两者当前状态相同是预期结果。')
table('表7 同一序列和查询需求下的功能对照',['查询或能力','A 当前记录','B 知识状态记录'],[
 ['当前类别 识别状态 任务状态','24/24检查点可获得且与B一致','24/24检查点可获得且与A一致'],
 ['当前确认唯一','可由单值字段及状态校验保证','由单出边及状态一致性契约保证'],
 ['曾经由哪个事件确认哪个类别','更新后旧依据未保留','可追溯原DetectionEvent和VLMReviewEvent'],
 ['为什么在Scene 1变为待复核','后续更新会覆盖该轮信息','可查前状态 当次假设 agreement和响应有效性'],
 ['VLM响应究竟属于哪次观察','当前来源可保留，旧来源不可完整追溯','通过IN_SCENE与detection_event_id明确绑定'],
 ['关系端点和事件完整性','无图关系，采用其自身字段约束；不记为失败','执行明确的端点和关系数量契约'],
 ['历史误判是否被静默覆盖','当前记录不保留历史，无法在结束后回答','旧事件保留，新确认只替换当前有效关系']
],[5.0,5.5,6.5])
p('该对照验证保留历史依据和执行明确契约的作用，不评价数据库引擎优劣。关系数据库增加事件表、外键和对应约束，也可以实现B的语义能力。本文的贡献是面向视觉确认与场景变化的知识状态设计及其受控实现证据，而不是证明图数据库普遍优于普通数据库。')
p('例如第一组在最后重新确认为wood且移除后，A能回答当前任务completed；B还可回答最初确认wood、随后YOLO提出metal、VLM仍返回wood导致分歧、重观测又提出wood并确认这一完整依据链。该历史查询不是对当前记录做推测，而是读取已保存事件。')

page('9 软件契约验证与实现范围')
p(f'相关回归测试共{tests["run"]}项，通过{tests["run"]}项；其中新增19项针对本轮约束。端点矩阵枚举{tests["endpoint_matrix_combinations"]}个关系与节点类型组合，合法组合{tests["endpoint_allowed_pairs"]}个，其余被拒绝。矩阵组合数与测试函数数不同，均不作为统计独立样本量。')
table('表8 重点反例与预期结果',['反例或边界','验证结果'],[
 ['Scene错误连接CONFIRMED_AS或端点不存在','拒绝；原状态不变'],
 ['同实例第二个当前确认或待复核状态强加确认','拒绝；不形成相互冲突的当前类别'],
 ['新观测后旧VLM响应迟到','拒绝；不覆盖当前候选'],
 ['同一检测重复回写响应','拒绝；不重复形成复核依据'],
 ['事件缺少必需关系或已提交事件扩展错误关系','拒绝；不提交半成品事件'],
 ['NEXT_SCENE分叉或成环','拒绝；维持本轮线性序列契约'],
 ['无效Scene请求规划或非法场景转移','受测输入被拒绝，任务状态未改变'],
 ['增量导出撤销确认后再同步','生成仅刷新当前类别边的语句；事件证据保留']
],[8.1,8.9])
p('本轮检查的是Python内存写入器、已有接口适配和Cypher生成结果，没有连接并覆盖用户在线Neo4j实例。没有用数据库实时压测结果替代单元测试，也没有验证多进程并发、任意故障下事务回滚或真实机器人安全性。当前字段标识使用scene_id、instance_id、event_id及detection_event_id，不把未持久化的scene_version或trace_id写成实验能力。')
p('旧稿中“通用关系接口仅检查名称”“重复观测可能保留多个有效确认”已经由本轮受测实现修正。新的表述应限定为支持的写入接口和已验证用例；不能改成“所有输入下全局一致性已得到证明”。')

page('10 可纳入论文的论证与后续重点')
h('10.1 方法表述',2)
p('本文将视觉语义确认建模为带拒绝选项的候选筛选。在固定候选与正确性标签下，VLM接收目标双图和类别参照，并独立输出Top-1类别；仅同类结果被确认，其他结果保留为待复核。评价采用接受错误风险、覆盖率、正确保留率与错误拦截率，并在相同正确保留数量下与YOLO置信度排序比较，从而区分语义复核信息与减少输出数量本身的作用。')
h('10.2 结果表述',2)
p('在冻结V3 validation面板的210个中置信且定位有效候选上，确认器接受114项，其中107项正确、7项错误。相同保留107个正确结果时，YOLO置信度排序输出22项错误，确认器减少15项错误输出。与此同时，62项原本正确的候选被转入待复核，表明错误拦截以正确覆盖损失为代价。包含定位无效项的全部400个中置信候选上，等正确保留的错误数仅由100降至97。上述结果支持有效定位条件下的语义筛选作用，不支持自然候选总体已有统计稳定增益的主张。')
p('连续知识状态实验使用三组固定身份的受控事件序列。当前记录与知识状态模型在24个检查点获得相同当前状态；知识状态模型同时保留24条事件依据，并通过显式关系契约避免过期确认与新判断同时作为当前事实。状态测试说明了撤销、重新确认和来源追溯的实现能力，不代表真实感知或机械臂操作成功率。')
h('10.3 科学问题和工程意义',2)
p('研究问题可收敛为：在实例定位已由专用视觉前端提供、语义判断仍存在不确定性的条件下，如何以可控调用量筛选可信自动输出，并使后续新证据能够更新当前事实而不丢失判断依据。视觉部分关注错误输出与正确保留之间的取舍，知识部分关注当前事实与历史依据的一致管理，两者通过候选身份和复核事件衔接。')
p('现阶段最有价值的补充是冻结协议下更完整的自然候选验证及定位失败原因分析，不是继续叠加评分公式。若后续要求“完整自然总体上同样稳定减少错误”，需补全该总体的复核结果，或采用纳入概率明确的事先抽样设计；同时保留全部失败和被拒绝的正确项。没有必要为了本轮受控知识状态演示追加真实机械臂或深度实验。')
h('参考资料',2)
p('[1] Geifman Y, El-Yaniv R. SelectiveNet: A Deep Neural Network with an Integrated Reject Option. ICML, PMLR 97:2151–2159, 2019. https://proceedings.mlr.press/v97/geifman19a.html')
p('[2] Moreau L, Missier P, eds. PROV-DM: The PROV Data Model. W3C Recommendation, 30 April 2013. https://www.w3.org/TR/prov-dm/')

# Preserve a reproducibility manifest separately from the manuscript-style text.
manifest={'document':STEM+'.docx','risk_sources':r['source_sha256'],
          'new_api_calls':0,'training_runs':0,'simulation_cases':3,'real_robot_runs':0,
          'tests':tests,'figures':['risk_coverage_original.png','risk_coverage_post_E_sensitivity.png','knowledge_state_timeline.png'],
          'old_manuscripts_modified':False}
(ART/'supplement_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
d.save(DOCS/(STEM+'.docx'))
(DOCS/(STEM+'.md')).write_text('\n'.join(md),encoding='utf-8')
print(json.dumps({'document':str(DOCS/(STEM+'.docx')),'tables':len(d.tables),'images':len(d.inline_shapes),'equations':len(d.element.xpath('//m:oMath'))},ensure_ascii=False))
