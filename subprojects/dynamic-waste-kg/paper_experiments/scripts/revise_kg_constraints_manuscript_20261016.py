"""Local manuscript-only correction of KG identifiers, triggers and constraints."""
from pathlib import Path
import hashlib,json,re
from docx import Document
from docx.shared import Cm,Pt
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT=Path(__file__).resolve().parents[2]
SRC=ROOT/'paper_experiments/docs/小论文1012_AEI科学问题与三层知识图谱修订稿_20261015.docx'
OUT=ROOT/'paper_experiments/docs/小论文1012_事件触发与关系约束修订稿_20261016.docx'
ART=ROOT/'artifacts/kg_constraints_manuscript_20261016'
ART.mkdir(parents=True,exist_ok=True)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
source_hash=sha(SRC)
d=Document(SRC)
original_tables=[[[c.text for c in r.cells] for r in t.rows] for t in d.tables]
images=len(d.inline_shapes); formulas=len(d.element.xpath('//m:oMath'))

def find(prefix):return next(p for p in d.paragraphs if p.text.startswith(prefix))
def put(text,anchor,style='Normal'):
 p=d.add_paragraph(text,style);anchor.addprevious(p._p);return p
def replace(prefix,text):find(prefix).text=text
def table(title,rows,anchor,widths):
 p=put('表NEW '+title,anchor,'Caption');p.paragraph_format.keep_with_next=True
 t=d.add_table(rows=1,cols=len(rows[0]));t.autofit=False
 for c,w in zip(t.columns,widths):c.width=Cm(w)
 for i,vals in enumerate(rows):
  row=t.rows[0] if i==0 else t.add_row()
  rp=row._tr.get_or_add_trPr();rp.append(OxmlElement('w:cantSplit'))
  if i==0:rp.append(OxmlElement('w:tblHeader'))
  for c,v,w in zip(row.cells,vals,widths):
   c.text=v;c.width=Cm(w);c.vertical_alignment=1
   sh=OxmlElement('w:shd');sh.set(qn('w:fill'),'DFEAF2' if i==0 else ('F6F8FA' if i%2 else 'FFFFFF'));c._tc.get_or_add_tcPr().append(sh)
   for p in c.paragraphs:
    p.paragraph_format.space_before=Pt(3);p.paragraph_format.space_after=Pt(3);p.paragraph_format.line_spacing=1.05
    for r in p.runs:r.font.size=Pt(9);r.bold=i==0
 borders=OxmlElement('w:tblBorders')
 for side in ('top','left','bottom','right','insideH','insideV'):
  b=OxmlElement('w:'+side);b.set(qn('w:val'),'single');b.set(qn('w:sz'),'4');b.set(qn('w:color'),'D9D9D9');borders.append(b)
 t._tbl.tblPr.append(borders);anchor.addprevious(t._tbl);return t

# Preserve the author's recent added seed table; supply its missing caption.
seed=next(t for t in d.tables if any(c.text=='Mineral_aggregate' for r in t.rows for c in r.cells))
put('表NEW 十类长期知识种子与默认处理边界',seed._tbl,'Caption')
for row in seed.rows:
 for c in row.cells:
  if c.text=='Mineral_aggregate':c.text='mineral_aggregate'
replace('下表给出当前建议的长期知识种子。','下表列出与当前代码种子一致的长期类别知识。取值为人工定义的工程先验，不是对当前实例的物理测量。')

# Clarify temporal semantics without claiming unimplemented snapshot versioning.
replace('这种表示保留了逐场景独立记录证据的要求',
 '本实现采用“当前实例状态＋逐次观测证据”。旧Scene与当前实例的连接用于追溯观测来源，不表示旧Scene中保存了该实例所有属性的冻结副本。因而，能够查询历史检测与复核依据，不等于已经实现任意时刻完整知识状态的重建。跨图像身份须由人工对应或上游明确提供的stable_track_id支持；帧内检测编号不能直接当作跨场景身份。')
a=find('表6 ')._p
put('场景观测顺序与知识更新顺序需要分开。同一张图像内，YOLO提出假设后获得VLM复核，会改变实例的识别状态，但不会产生一次新的相机观测；目标被移除后重新拍摄，才创建新的Scene。本文用scene_id标识观测，用NEXT_SCENE表达本次线性实验中的前后顺序，不要求增加scene_version。若扩展场景版本，其含义应固定为同一观测序列内的序号，不能兼作实例知识更新次数。',a)
put('state_version可用于标记同一实例的知识修订，trace_id可用于归组同一次处理流程，二者均不是本轮已验证的持久化字段。编号本身不保存状态差异或因果依据，也不能代替原图、响应和事件关系。track_id则用于物体对应，与流程追踪trace_id不同。当前论文以scene_id、instance_id、event_id及明确关系为基本标识；可选版本与追踪字段的职责见附录C.3。',a)

# Compact relationship rules in the body, explicitly described as a design contract.
a=find('3.5 视觉确认')._p
put('3.4.5 关系模式与状态一致性要求',a,'Heading 3')
put('关系模式规定哪些节点可以相连，以及单次事件需要关联多少对象。它与事件触发条件共同构成表示契约：前者限定事实结构，后者限定状态何时改变。下表给出本研究单目标流程的核心要求，其中“每个源节点的出边数”明确计数方向；一个实例可以被多条历史事件引用，不应将其误写成一生只能复核一次。',a)
table('单目标流程的核心关系模式与约束',[
 ['源节点与关系','目标类型及每个源节点的出边数','语义约束'],
 ['DetectionEvent：IN_SCENE／DETECTED／PROPOSED','Scene／ObjectInstance／WasteCategory，各1条（当前10类有效候选）','同一检测事件保存同一观测中的目标与原类别；不将检测事件直接CONFIRMED_AS'],
 ['VLMReviewEvent：REVIEWS／CHECKS_AGAINST','ObjectInstance／WasteCategory，各1条','针对一个明确目标和当次YOLO假设；同一实例可有多次复核事件'],
 ['ObjectInstance：CONFIRMED_AS','WasteCategory；当前有效确认应为0或1条','accepted时应存在唯一当前确认；待复核时不得把旧确认无条件解释为当前接受'],
 ['SceneTransitionEvent：FROM_SCENE／TO_SCENE／UPDATES','Scene／Scene／ObjectInstance，各1条','前后Scene不同；具有观测顺序和目标对应依据；记录指定目标的变化'],
 ['SceneTransitionEvent：VALIDATES','ExecutionEvent；robot_action为1条，manual_removal为0条','机器人路径的执行目标与前Scene必须一致；人工移除不伪造执行事件'],
 ['Scene：NEXT_SCENE','Scene；本轮线性序列的直接后继至多1个','表达观测顺序，不证明物体身份或动作因果；本轮不建分支时间线']
],a,[5.4,5.7,6.3])
put('上述约束是需满足的设计要求，不能由关系名称自动得到。当前代码已检查关系名称，并在场景转移接口中检查前后场景、目标及关联执行事件；通用写入接口尚未全面校验关系端点类型和出边数量，多次观测下的旧确认关系也尚未统一失效或历史化。因此，本文将给定案例的关系检查结果与全局约束保障分开报告，不以局部回放证明全部模式约束已实现。',a)

# Replace the existing short transition table, keeping unrelated tables intact.
oldcap=find('表8 关键状态转移')._p
oldtbl=oldcap.getnext(); assert oldtbl.tag==qn('w:tbl')
from docx.table import Table
removed_table=[[c.text for c in r.cells] for r in Table(oldtbl,d).rows]
anchor=oldtbl.getnext()
oldtbl.getparent().remove(oldtbl);oldcap.getparent().remove(oldcap)
put('事件触发分为“发起处理的条件”与“可记录的结果”。中置信区间决定是否请求VLM，实际调用返回合法响应或可审计失败后才形成复核事件。检测事件先保存原预测，再由接受规则更新识别状态。任务进展和处理许可不随类别确认自动完成。下表同时列出状态效果及其所需证据。',anchor)
table('事件触发条件与核心状态转移',[
 ['事件或处理阶段','触发条件及必要证据','状态更新','不由此推出的结论'],
 ['检测与初始路由','Scene存在；YOLO候选C≥Tp；保留原框、掩膜及类别','创建实例和DetectionEvent；新实例pending、尝试数0；低置信待复核，高置信直接接受，中置信请求VLM','候选存在不等于类别正确或允许执行'],
 ['VLM同类确认','Tr≤C<Ta且实际调用；完整响应有效，Top-1与原YOLO类别一致','accepted；vlm_consistency=agree；建立当前确认依据','语义一致不证明定位正确；不直接授予动作许可'],
 ['VLM分歧或失败','实际调用后Top-1不同／unknown，或发生可审计调用、解析失败','review_required；分别记录disagree／unknown／invalid；不改原类别','暂缓不等于证明YOLO错误；接口失败不等于语义冲突'],
 ['规划目标','基于最新观测完成资格检查并选出目标','记录PlanningEvent；目标processing；尝试数不变','计划形成不等于机器人已运动'],
 ['机器人执行接口','唯一action_id；物理尝试已开始；记录控制器结果','attempt_count加1；反馈成功仍processing，失败为failed','控制器成功不等于已移除；当前仅软件回放'],
 ['场景转移','前后Scene与目标存在；对应有来源；按实验协议形成变化判定','removed设completed；机器人动作后仍存在设failed；人工路径仍存在设pending；不确定设processing','人工移除不计机器人次数；仅未检测到不能单独证明物理成功']
],anchor,[3.1,5.2,5.2,3.9])
put('对于新产生的中置信候选，复核分歧不建立CONFIRMED_AS。对于已有历史确认的同一目标，设计上还要求把过期确认与当前状态分离；当前通用写入代码尚未完整处理这一情况，不能仅凭新增review_required字段就声称旧确认已失效。当前E4人工单目标路径不创建ExecutionEvent，始终按观测协议解释completed。',anchor)
replace('Sₜ为当前实例与任务状态',
 'Sₜ为第t次处理后的当前实例与任务状态，K为固定的长期类别知识，eₜ₊₁为新记录的事件，U为确定性更新规则；t是处理次序，不是相机帧号或已实现的state_version字段。U允许记录新证据而状态不变，不要求每次事件都改变类别或任务状态。本轮不改变K。更新遵循三项原则：VLM分歧不自动改类；类别接受不越过处理边界；控制器完成不替代动作后观测。该式定义更新接口，不表示已实现完整事件重建或学得动力学模型。')

# Results and limitations: do not misrepresent old software tests as covering the new constraints.
a=find('图9展示已保存的E4知识快照')._p
put('360/360统计的是原S0用例规定的事件关系检查，并未覆盖所有节点类型组合、重复观测后的确认唯一性或历史状态重建。新增关系模式属于对表示契约的明确化；其余约束仍需专门的反例与重复观测测试，不将表中设计要求追溯计入原S0通过项。',a)
a=find('6 结论')._p
put('知识图谱当前采用可追溯证据与实例最新状态，未实现完整版本化快照。实现复核还发现，通用关系接口缺少全面的端点类型检查，同一目标重复观测时可能保留多个历史确认关系。这些问题限定了“一致更新”结论的范围：本文报告已测分支与案例，不宣称所有输入下均满足全局约束。下一步应补齐错误关系拒绝、当前确认唯一性和重新进入待复核状态后的旧确认处理，再扩展持续运行验证。',a)

a=find('附录D ')._p
put('C.3 标识 版本与追踪的语义边界',a,'Heading 2')
table('标识与可选版本字段的职责',[
 ['字段或机制','定义及变化条件','当前实现与本轮使用'],
 ['scene_id；NEXT_SCENE','一次场景观测的ID及前后顺序；重新采集产生新Scene','当前使用；不把同图VLM复核视为新观测'],
 ['instance_id；event_id','实例记录／单条事件的标识','当前使用；ID本身不证明物理身份或事件因果'],
 ['scene_version（可选）','同一观测序列内的顺序号；不能兼作知识修订次数','当前Scene无该持久化字段；NEXT_SCENE已表达本轮顺序'],
 ['state_version（可选）','同一实例知识状态的修订号；若采用，需明确有效更新和保存差异','旧回放脚本有同名编号；当前KG未形成完整持久化版本机制，不混用其结果'],
 ['stable_track_id／track_id','上游跟踪或人工提供的跨图像目标对应','输入接口支持；当前RGB案例为目检对应，未验证自动追踪性能'],
 ['trace_id（可选）','同一次任务流程的事件归组标识','本轮未使用；不能代替事件关联或证明物体对应'],
 ['action_id','关联同一次执行尝试并检查重复执行','当前执行接口使用；与事件ID的关联约定不等同于完整流程trace_id']
],a,[4.4,6.5,6.5])
put('关系契约与实现检查应分别记录。建议新增测试至少覆盖：错误类型的关系被拒绝；同一目标再次确认时仅保留一个当前确认；重新进入待复核后旧确认不会被当作当前接受；重复或不匹配的动作事件不能改变目标状态。这里列的是待补充的实现验证要求，不是本轮新增通过结果。',a)

# Update table labels; preserve all figures and native equations.
mapping={};n=0
for p in d.paragraphs:
 m=re.match(r'^表(\d+|NEW) ',p.text)
 if m:
  n+=1
  if m.group(1)!='NEW':mapping[m.group(1)]=str(n)
  p.text=re.sub(r'^表(?:\d+|NEW)',f'表{n}',p.text);p.paragraph_format.keep_with_next=True
for p in d.paragraphs:
 if not re.match(r'^表\d+ ',p.text):
  for r in p.runs:
   if re.search(r'(?<!代)表\d+',r.text):r.text=re.sub(r'(?<!代)表(\d+)',lambda m:'表'+mapping.get(m.group(1),m.group(1)),r.text)
 if p.style.name.startswith('Heading'):p.paragraph_format.keep_with_next=True
d.save(OUT)
check=Document(OUT)
tables=[[[c.text for c in r.cells] for r in t.rows] for t in check.tables]
for t in original_tables:
 if t==removed_table:continue
 normalized=[[c.replace('Mineral_aggregate','mineral_aggregate') for c in r] for r in t]
 assert normalized in tables,'Unexpected original table change'
assert len(check.inline_shapes)==images==11
assert len(check.element.xpath('//m:oMath'))==formulas==13
assert sha(SRC)==source_hash
assert n==len(check.tables)
audit={'source':str(SRC),'output':str(OUT),'source_sha256':source_hash,'source_unchanged':True,'tables':len(check.tables),'original_visual_experiment_tables_unchanged':True,'images':images,'formulas':formulas,'runtime_code_changed':False,'new_experiments':0,'table_number_map':mapping}
(ART/'audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
(ART/'revised_text.txt').write_text('\n'.join(p.text for p in check.paragraphs),encoding='utf-8')
print(json.dumps(audit,ensure_ascii=False,indent=2))
