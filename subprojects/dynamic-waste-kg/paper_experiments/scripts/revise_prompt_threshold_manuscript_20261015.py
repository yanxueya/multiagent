"""Audit saved results and locally revise the manuscript. No API or training."""
from pathlib import Path
import sys, json, hashlib, csv, re, importlib.util
from collections import Counter
from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/'artifacts/manuscript_revision_20261015'
ART.mkdir(parents=True,exist_ok=True)
SRC=ROOT/'paper_experiments/docs/小论文1012_知识图谱方法论修订稿_20261014.docx'
OUT=ROOT/'paper_experiments/docs/小论文1012_V3提示词与V1证据分层修订稿_20261015.docx'
PROTOCOL=ROOT/'paper_experiments/docs/V3整图与目标复核同图消融预案_20261015.md'
def read(rel):return json.loads((ROOT/rel).read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
spec=importlib.util.spec_from_file_location('frozen_prompt',ROOT/'wastekg/llm/pure_qwen_prompt.py')
prompt=importlib.util.module_from_spec(spec);spec.loader.exec_module(prompt)
old=read('artifacts/manuscript_1012_audit_20261013/verified_evidence.json')
threshold=read('artifacts/threshold_reconfirmation_val_20260927/result.json')
test=read('artifacts/same_pool_val_test_20260928/result.json')
cache=read('artifacts/waste10_full_C_selective_qwen_independent_test_20260924/public_test_cache.json')

# Select images without looking at predictions, masks, category correctness or GT.
salt='whole_image_v3_comparison_20261015_v1'
public=ROOT/'datasets/waste10_public_full_seqsplit_20260922_v1'
lab=ROOT/'datasets/waste10_lab_mineral_20260921_v1'
quotas={'codd':22,'instseg':23,'glassdebris':3,'lab':12}
manifest=[]
for source,count in quotas.items():
    base=lab if source=='lab' else public
    files=[p for p in (base/'images/test').iterdir() if p.suffix.lower() in {'.jpg','.jpeg','.png'} and (source=='lab' or p.name.lower().startswith(source))]
    key=lambda p:hashlib.sha256(f'{salt}|{source}|{p.name}'.encode()).hexdigest()
    for p in sorted(files,key=key)[:count]:
        manifest.append({'image_id':f'{source}:{p.name}','source':source,'split':'test','image':str(p),'image_sha256':sha(p),'selection_hash':key(p)})
    assert len([r for r in manifest if r['source']==source])==count
assert len(manifest)==60
(ART/'images60_manifest.json').write_text(json.dumps({'status':'selected_not_called','selection_salt':salt,'quotas':quotas,'selection_uses_gt':False,'selection_uses_predictions':False,'records':manifest},ensure_ascii=False,indent=2),encoding='utf-8')
with (ART/'images60_manifest.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(manifest[0]));w.writeheader();w.writerows(manifest)
selected_public={Path(r['image']).name for r in manifest if r['source']!='lab'}
mid=sum(.4<=p['confidence']<.8 for r in cache['records'] if r['image'] in selected_public for p in r['predictions'])
retained=sum(p['confidence']>=.02 for r in cache['records'] if r['image'] in selected_public for p in r['predictions'])
# GT audit stays outside model request manifests.
gt_raw=Counter();gt_images=Counter()
for r in manifest:
    base=lab if r['source']=='lab' else public
    label=base/'labels/test'/f"{Path(r['image']).stem}.txt"
    if label.exists():
        rows=[x for x in label.read_text(encoding='utf-8').splitlines() if x.strip()]
        gt_images[r['source']]+=len(rows)
        gt_raw.update(int(x.split()[0]) for x in rows)
whole_system=(
    'You are a construction-waste visual detector. Inspect the entire image and locate every visible, individually distinguishable target object. '
    'Return a tight bounding box and one category from the supplied set or unknown for each object. Do not merge separate objects or repeat the same object. '
    'Do not omit a distinguishable object merely because it is small, slender, partially occluded, or near an image edge. Do not invent hidden objects. '
    'Use visible evidence, not surrounding-object categories. Category descriptions show possible appearances, not mandatory features. '
    'Do not infer invisible composition, density, stiffness, or mechanical properties. If category evidence is insufficient, use unknown. '
    'Return JSON only with a single key objects containing a list. Each object has exactly bbox_xyxy, top_1_class, top_2_class, '
    'evidence_for_top_1, evidence_against_top_1. bbox_xyxy is [xmin,ymin,xmax,ymax] in coordinates normalized to [0,1], '
    'with 0<=xmin<xmax<=1 and 0<=ymin<ymax<=1. Evidence lists contain at most three short visible observations. Do not output confidence.'
)
whole_user='Locate and classify the visible target objects in this image. Category reference:\n'+json.dumps(prompt.CATEGORY_REFERENCE,ensure_ascii=False)
prompts={'instance_version':prompt.RESPONSE_SCHEMA_VERSION,'instance_system':prompt.SYSTEM_PROMPT_V3,'instance_user':prompt.USER_PROMPT_V3,'whole_image_version':'whole_image_v3_task_adapter_20261015_v1','whole_image_system':whole_system,'whole_image_user':whole_user}
(ART/'frozen_prompts.json').write_text(json.dumps(prompts,ensure_ascii=False,indent=2),encoding='utf-8')
protocol=f'''# 当前10类整图与目标级确认的同图比较预案

状态：已冻结图片清单与待审提示词；本轮没有调用API，没有新增模型结果。旧V1缓存保留，不能将其结果改名为V3。

## 问题与三组比较

问题一：不用YOLO定位，整图VLM能发现多少已标注目标、输出多少正确类别？问题二：固定YOLO候选后，V3同类确认能拦截多少错误，又损失多少正确输出？不预设整图VLM必然表现较差。

M0：固定完整10类C，640、YOLO NMS IoU=0.70、max_det=300、conf=0.02；全部候选作为输出。
M1：同一原始整图，不提供YOLO输出、掩膜、框、类别和GT；调用整图任务适配提示词，输出框及类别。
M2：复用M0候选及掩膜；Tp/Tr/Ta=0.02/0.40/0.80；中置信调用冻结V3，Top-1同类且响应有效才确认，高置信直通，低置信及不一致待复核。无类别例外、额外掩膜NMS、尺寸或边缘过滤。

M1与M2共享10类描述和视觉证据约束，但任务和几何输出不同；因此称方法分工对照，不称仅改变一个字段的严格单因素消融。另保留同候选R1全调用与R2选择性调用作为路由消融。

为避免只把低候选阈值下的YOLO精度作为对手，M0还附报C>=0.40和C>=0.80两个预定无VLM工作点；不从test重新挑最优阈值。另在同一候选池附报同输出数量的YOLO置信度排序结果，作为选择信息的辅助对照，主结论仍同时报告错误拦截、正确保留与覆盖。以上均为缓存复算，不增加API调用。

## 图片抽样

公开test共838张，取48张：CODD 22/388、InstSeg 23/398、GlassDebris 3/52，配额由48乘来源占比后按最大余数分配。实验室test 36张取12张，独立成域报告。合计60张，不把实验室过采样后的合计当自然总体精度。

每来源按SHA-256("{salt}|来源|文件名")升序选前配额项。固定盐值只是复现机制，不代表统计功效证明。先定图片，再读取GT及预测估算工作量；不看识别结果挑图，不预先删除小、边缘、细长或不匹配实例。
清单：{ART/'images60_manifest.csv'}。

60张是覆盖四来源的可实施诊断规模，不由显著性功效反推。GlassDebris仅3张，只展示该组逐图结果，不能推断该域稳定性或声称覆盖所有类别。InstSeg可能含重复物体，图像数不等于独立物体数。既有test已被多次分析，称冻结比较样本，不称全新独立外部测试。

## 共同指标和GT职责

M0/M1/M2共同报告框评价：D为输出数，G为经原数据加载规范去除重复行后的GT数，M为类别无关Box IoU>=0.50的一对一匹配数，T为这些匹配中类别一致数。定位召回=M/G；正确识别召回=T/G；输出精度=T/D。Box匹配优先最大匹配数、再最大总IoU，同分用稳定索引；各方法采用同一算法。无检测置信分数的M1不报告AP，且没有Mask AP。

M0与M2另在M0的固定候选池按Mask IoU>=0.50匹配一次，依3.6报告接受精度、正确保留、错误拦截和覆盖率。固定配对用于逐候选因果记账，最终各输出集合重新配对的框评价是不同任务，分别标明。GT绝不送入VLM，不据GT排除难例；缺标、错标争议只列为诊断，不看结果后改分母。补标须形成独立版本并对三组全部重评。

## 调用、缓存和失败

所有VLM调用固定同一供应商、实际模型ID、参数、图像编码与token上限，并在运行manifest记下；既有模型标识为qwen3.8-max，须按本机可用端点确认，不能换模型后沿用旧实验名。建议temperature=0（若端点支持）、max_tokens=16384、串行请求；端点不支持参数时先记录修订再冻结。V3双图构造严格复用现有渲染代码和扩边比例，不由人工整理裁剪。

M1需60个整图请求；选中的48张公开图已有{retained}个C>=Tp候选，其中{mid}个落在复核区间。实验室12张的M2请求量待对相同固定C做推理后确定，不把val缓存当test。计算总费用前先列实际请求数。默认每请求一次；网络重试另记录，禁止挑最佳响应。截断、格式错误、服务失败分别统计，不删失败图；格式失败按该请求无有效自动输出计，GT仍在召回分母。

只复用模型、提示词全文、图像字节、预处理和参数哈希完全一致的缓存。V1五字段响应不能当新V3调用；旧11类整图缓存不能当10类新结果。相同M2输入已有合法V3响应则复用并保留原调用时间。计量报告请求数、有效率、延迟中位数/P95、输入/输出token及usage覆盖数；不将缺usage记零，不将累计请求耗时当并行端到端时间。

## 整图提示词（任务适配版，非冻结目标级V3原文）

System:
{whole_system}

User:
{whole_user}

目标级V3全文见同目录frozen_prompts.json；图像清单已固定。本预案不修改现有线上提示词，不启动训练，不生成假想比较图。
'''
PROTOCOL.write_text(protocol,encoding='utf-8')

d=Document(SRC);source_hash=sha(SRC);ps=list(d.paragraphs)
def find(prefix):return next(p for p in d.paragraphs if p.text.startswith(prefix))
def replace(prefix,text):find(prefix).text=text
def para(text,anchor,style='Normal'):
    p=d.add_paragraph(text,style);anchor.addprevious(p._p);return p
def table(rows,title,anchor,widths=None):
    p=para('表NEW '+title,anchor,'Caption');p.paragraph_format.keep_with_next=True
    t=d.add_table(rows=1,cols=len(rows[0]));t.autofit=False
    widths=widths or [17.4/len(rows[0])]*len(rows[0])
    for col,w in zip(t.columns,widths):col.width=Cm(w)
    for rowvals,row in [(rows[0],t.rows[0])]+[(v,t.add_row()) for v in rows[1:]]:
        for c,v,w in zip(row.cells,rowvals,widths):c.text=str(v);c.width=Cm(w)
    anchor.addprevious(t._tbl)
    pr=t._tbl.tblPr; borders=OxmlElement('w:tblBorders')
    for side in ['top','left','bottom','right','insideH','insideV']:
        x=OxmlElement('w:'+side);x.set(qn('w:val'),'single');x.set(qn('w:sz'),'4');x.set(qn('w:color'),'D9D9D9');borders.append(x)
    pr.append(borders)
    for i,row in enumerate(t.rows):
        trp=row._tr.get_or_add_trPr();trp.append(OxmlElement('w:cantSplit'))
        if not i:trp.append(OxmlElement('w:tblHeader'))
        for c in row.cells:
            c.vertical_alignment=1
            sh=OxmlElement('w:shd');sh.set(qn('w:fill'),'DFEAF2' if i==0 else ('F6F8FA' if i%2 else 'FFFFFF'));c._tc.get_or_add_tcPr().append(sh)
            for p in c.paragraphs:
                p.paragraph_format.space_after=Pt(4);p.paragraph_format.space_before=Pt(4)
                p.paragraph_format.line_spacing=1.10
                for r in p.runs:r.font.size=Pt(9);r.bold=(i==0)
    return t
def eq(text,anchor):
    p=para('',anchor);p.alignment=1
    e=OxmlElement('m:oMath')
    def run(parent,value):
        r=OxmlElement('m:r');t=OxmlElement('m:t');t.text=value;r.append(t);parent.append(r)
    for i,(base,sub,num,den) in enumerate([('P','box','T','D'),('R','loc','M','G'),('R','cls','T','G')]):
        if i:run(e,'；  ')
        s=OxmlElement('m:sSub');body=OxmlElement('m:e');run(body,base);s.append(body)
        subel=OxmlElement('m:sub');run(subel,sub);s.append(subel);e.append(s);run(e,' = ')
        f=OxmlElement('m:f');n=OxmlElement('m:num');run(n,num);de=OxmlElement('m:den');run(de,den);f.append(n);f.append(de);e.append(f)
    p._p.append(e)
def pct(x,y):return f'{x}/{y}＝{100*x/y:.2f}%'

# Preserve the existing methods, fields, figures and all measured V1 results.
replace('图2 V1实验对应','图2 最终V3接口的三阈值路由。V1历史实验采用相同的Top-1同类确认原则；响应版本分开记录。GT仅用于离线评价。')
replace('VLM接收洋红色标记目标',
    'VLM接收洋红色标记目标的原图和外扩裁剪图各一张。裁剪在框的每侧按宽/高的30%扩边，未触边时约为原框1.6倍宽、1.6倍高；裁剪来自原RGB，不是掩膜外背景清零。原图负责定位对应，裁剪提供局部细节，仍可能包含邻物。模型看不到YOLO类别、分数或GT，仅接收完整10类描述。最终运行接口V3输出top_1_class、top_2_class、evidence_for_top_1和evidence_against_top_1四字段，不再输出decision。程序先检查完整响应格式，再以Top-1是否与YOLO同类决定确认。')
replace('I为指示函数，条件成立取1；Aᵢ',
    'I为指示函数，条件成立取1；Aᵢ表示中置信同类确认，Zᵢ表示最终自动接受。不一致、unknown或调用/解析失败均进入review_required，不自动改类或修掩膜。Aᵢ＝0不表示YOLO已被证明错误；两模型一致也不等于真值。附录A给出最终V3原文及字段语义；第4.2节和第5.3—5.4节保留实际V1调用的结果，不将历史数据改名为V3实验。')
anchor=find('3.4 ')._p
para('Top-1是同类确认所必需的类别输出。Top-2及两类证据文本用于保存替代解释和可见观察，便于复查目标错指、邻物干扰或类别混淆；它们不参与加权评分，也不证明模型真实推理过程。每个证据列表至多三条，允许空列表，不要求编造反证。当前解析器仍校验四字段，因此证据字段缺失或格式错误会使整条响应无效；“不参与语义评分”不等于“完全不影响接口有效性”。保留这些字段是可审计性设计，本研究未以消融证据证明它们必然提高准确率。',anchor)
table([
    ['版本与用途','输出字段','实验归属'],
    ['V1：已完成历史调用','Top-1、Top-2、decision、支持/反对证据','阈值开发、val 700项、test 400项及已有成本'],
    ['V3：最终运行提示词','Top-1、Top-2、支持/反对证据；删decision','当前接口与拟补做的10类同图实验；不追溯替换V1结果'],
], '提示词版本与结果归属',anchor,[3.4,6.4,7.6])
replace('YOLO候选进入图谱后建立',find('YOLO候选进入图谱后建立').text.replace('V1提示词版本','实际提示词版本（历史调用为V1，最终接口为V3）'))
for t in d.tables:
    for row in t.rows:
        for c in row.cells:
            if '论文采用V1；提示词版本' in c.text:c.text=c.text.replace('论文采用V1；提示词版本','历史数据V1、最终接口V3；提示词版本')

# GT and metric numerators/denominators.
anchor=find('表7 ')._p
para('GT（ground truth）在此指数据集提供的参考类别和实例掩膜，不是YOLO或VLM的输出。先在每张图C≥Tp的完整候选池与GT之间匹配一次，并固定候选—GT关系；再判断各策略是否接受这些候选。没有匹配的预测在全候选口径中计为Y＝0；定位有效子集只包含L＝1。这里的“错误”均相对于现有标注，缺标或标错会影响计分。实际部署没有GT，因此L＝1不能作为已实现的在线调用条件。',anchor)
para('正确保留率的分母是原YOLO正确候选数，衡量复核器是否误拒绝；检测召回率的分母则是所有GT物体数，衡量有没有找到物体。两者回答不同问题。自动覆盖率是接受数占候选数，不是抓取成功率，也不是覆盖全部GT的比例。',find('主要指标为接受精度')._p)

# Supplement full validation Ta evidence without pretending to optimize on test.
anchor=find('4.2.3 ')._p
para('为检查历史条件统计之外的证据，进一步列出公开val全部797张的高置信输出。固定配对先在C≥0.02的候选池完成一次匹配，之后各阈值只取子集，适合追踪同一候选的正误；重新配对则在每个阈值下对保留预测重新分配GT，适合描述该输出集合。二者均使用同一IoU50准则，但重复候选竞争GT时结果会不同，不能混用正确数。',anchor)
rows=[['Ta','直接接受N','固定配对：正确/N','重新配对：正确/N','相对0.80新增复核']]
for r in threshold['variants']['public_original']['direct_curve']:
    n=r['candidates'];rows.append([f"{r['ta']:.2f}",str(n),pct(r['correct_fixed'],n),pct(r['correct'],n),f"{13905-n:+d}"])
table(rows,'公开val全图高置信输出及调用增量',anchor,[1.1,2.0,4.7,4.7,4.9])
para('上表最后一列固定Tr＝0.40，只改变Ta：正数表示原来直接接受的候选转为需要VLM复核；负数表示减少调用。0.80升至0.85增加1906项，升至0.90增加4992项，升至0.95增加12074项。这是候选数推算，不是已经完成这些新增调用。完整val固定配对下0.80精度为92.31%，重新配对为94.30%，均不能由条件样本的95.32%替代。若要求完整输出达到95%，当前表在重新配对口径下首次达到的是0.85，固定配对口径下是0.90。',anchor)
para('因此，本文保留0.80作为历史验证开发后冻结的精度—调用折中工作点，并不称其为全验证集95%保证、唯一最优解或V3最优阈值。改变提示词可能改变同类确认的保留与拒绝行为；补做V3时先固定三个阈值比较，不利用本次test结果再次调参。需要重新选择V3阈值时，应另用val完成并形成新协议版本。',anchor)

# A planned experiment must not masquerade as a new result.
replace('5.2 整图VLM诊断与前端职责','5.2 整图VLM历史诊断与当前版本的验证边界')
anchor=find('5.3 ')._p
para('现有整图对照证明的是旧11类开发条件下的定位职责差异，不能据此给出当前10类V3的定量消融结论。为补齐这一缺口，已固定60张同图比较样本与三组方法：纯YOLO、原图直接VLM、YOLO＋V3。公开域48张按来源比例分配，实验室12张单独成域；具体抽样、提示词与评价见附录D。本轮仅完成清单与协议，新增比较尚未调用，结果位置不填假定值。',anchor)

# 5.3 explains why 600 is an analytical intersection, not a fresh sample.
replace('在共同600项上，R1全部复核',
    '600项来自原700项扣除0.30≤C＜0.40的100项，即四个中置信层各100项，加0.80—0.85、0.85—0.90两个高置信层各100项，共4×100＋2×100＝600。它是相同哈希分层样本的分析子集，没有重新挑图、GT筛选或新增调用；按层等额抽样意味着该集合的原始比例不代表自然候选频率。')
anchor=find('图7 ')._p.getprevious()  # Insert before the figure paragraph.
table([
    ['共同区间','项数','R1：全部复核','R2：三阈值'],
    ['0.40≤C＜0.80','400','调用400项','调用400项；与R1逐项相同'],
    ['0.80≤C＜0.90','200','调用200项','直接接受200项'],
    ['合计','600','调用600项','调用400项，节省200项'],
], '600项共同区间及路由消融的实际差别',anchor,[3.8,1.3,5.8,6.5])
rows=[['策略','接受/正确/错误','接受精度','正确保留','错误拦截','覆盖率']]
for key,label in [('yolo','纯YOLO'),('R1','R1全复核'),('R2','R2选择性')]:
    v=old['common600'][key];a,b,c,e=v['a'],v['b'],v['c'],v['d'];rows.append([label,f"{a+b}/{a}/{b}",pct(a,a+b),pct(a,a+c),pct(e,b+e),pct(a+b,v['n'])])
table(rows,'V1共同600项的四项指标',anchor,[2.0,2.8,3.15,3.15,3.15,3.15])
para('共同区间对照区分两种效应：400项内评价VLM的错误拦截；600项比较高置信直通的调用与保留取舍。R2比R1少200/600＝33.33%的调用，多保留22个正确结果，同时多接受11个错误结果。其接受精度分别为269/412＝65.29%和247/379＝65.17%，错误拦截却从138/270降至127/270。因此它支持调用与拒绝代价的取舍，不支持“选择性路由在所有指标上优于全量复核”。两组在共同中置信400项上完全相同，不把这一相同结果当第二项独立增益。',anchor)

# Direct correspondence to 3.6, plus a clear GT accounting explanation.
anchor=find('表18 ')._p
rows=[['集合/方法','接受精度','正确保留率','错误拦截率','自动覆盖率']]
for pool, n,a,b,c,e in [('全部400项',400,129,78,59,134),('定位有效237项',237,129,8,59,41)]:
    rows.append([pool+'\n纯YOLO',pct(a+c,n),pct(a+c,a+c),pct(0,b+e),pct(n,n)])
    rows.append([pool+'\nV1确认',pct(a,a+b),pct(a,a+c),pct(e,b+e),pct(a+b,n)])
table(rows,'第3.6节四项指标在V1公开test中的逐项计算',anchor,[3.5,3.5,3.5,3.5,3.4])
para('这四项指标均在同一行所示的候选集合内比较。全部400项中原错误212＝49个已定位错类＋163个未匹配；VLM拦截134＝41个错类＋93个未匹配，仍放行78＝8＋70项。定位有效237项则把未匹配163项整体移出条件分析，正确项188不变，原错类只剩49。因此83.67%与63.21%不是模型改进前后两个数，而是不同分母下的错类拦截与全候选错误拦截。',anchor)
para('以条件集合为例，原YOLO有188项正确、49项错类；复核后129项正确被保留、8项错误仍被接受，59项正确被拒绝、41项错误被拦截。94.16%＝129/137描述留下来的结果有多可信，68.62%＝129/188描述为此保留了多少原正确结果。VLM没有把188变成更多正确物体。GT在这里提供“188与49如何区分”的评价依据，不参与VLM输入或接受规则。',anchor)

# Final appendix V3, archive exact V1 separately with its actual version.
replace('附录A 实测V1提示词与输出接口','附录A 最终V3提示词、输出接口与版本边界')
replace('以下文本逐字取自V1验证manifest',
    '以下System/User文本逐字取自当前冻结的pure_qwen_prompt.py（schema：pure_qwen_top1_v3）。每个目标输入标记原图与外扩裁剪图，不提供YOLO类别或GT。本文的V1阈值与val/test结果仍以当时五字段提示词为依据；删去decision后的提示词不保证产生相同Top-1，不能把旧响应删除字段后当作新V3实测。')
replace('You are a construction-waste visual verifier.',prompt.SYSTEM_PROMPT_V3)
replace('Identify the same marked target in both images.',prompt.USER_PROMPT_V3)
replace('表20 V1类别参考','表20 V3类别参考的中文释义（与保留的V1类别描述一致）')
replace('接口示例（非实验响应）',
    'V3接口示例（仅说明格式，非实验响应）：{"top_1_class":"wood","top_2_class":"paperboard","evidence_for_top_1":["visible linear grain"],"evidence_against_top_1":[]}。若YOLO原类别为wood且处于复核区间，该有效响应使候选被确认；若YOLO为paperboard，则转review_required，不改为wood。反证为空合法；证据句子数量不进入评分。')
anchor=find('附录B ')._p
table([
    ['字段','必要性与检查','程序用途'],
    ['top_1_class','10类之一或unknown；必填','有效响应内与YOLO原类别比较'],
    ['top_2_class','10类之一或unknown；必填','记录备选类别，不用于改类或分差'],
    ['evidence_for_top_1','字符串列表，0—3条','可见支持观察，留作审计，不计算证据比例'],
    ['evidence_against_top_1','字符串列表，0—3条，允许[]','记录可见矛盾或限制，不强制找到反证'],
], 'V3字段检查与采用规则',anchor,[4.5,6.0,6.9])
para('V3保持简短的任务约束和固定词表。类别描述是可能外观，不是必须满足的材料性质；禁止推测不可见的密度、刚度等属性。证据内容不是人工真值，当前程序只校验类型与长度，不自动判定理由是否真实。若后续希望仅输出Top-1以减少token，应定义新版本并在相同图片上比较，而不是继续沿用V3名称或假设无影响。历史V1原文及响应保留于本次审计包，接口schema的内部legacy命名不改变实验记录中的V1归属。',anchor)

append=d.element.body.sectPr
para('附录D 当前10类同图对照的补充实验方案（待运行）',append,'Heading 1')
para('本附录是已准备的实验设计，不作为第5节新增结果。固定C、三阈值与最终V3，比较YOLO定位、整图VLM定位及目标级VLM确认各自的职责。实验不预设整图VLM必然较差，也不以展示效果选图。',append)
table([
    ['图像来源','test图像总体','抽取图像','抽取依据'],
    ['CODD','388','22','公开48张按来源占比最大余数分配'],
    ['InstSeg','398','23','同上；不保证重复物体独立'],
    ['GlassDebris','52','3','同上；仅作小样本来源诊断'],
    ['实验室','36','12','独立域诊断配额，单独报告'],
], '已固定的60张比较图像',append,[3.2,2.3,2.3,9.6])
para('各来源按固定盐值、来源和文件名的SHA-256排序选取；筛选过程不读取预测正确性、尺寸或GT匹配。该设计覆盖四个来源，60张是预算约束下的诊断规模，并非功效分析保证的充分样本量。图像可含许多候选，但同图及连续帧物体并不独立。公开48张与实验室12张分域、分来源报告，不用简单混合比例代表全部测试总体。既有test已被查看，称冻结同图比较样本，不称新外部独立测试。',append)
table([
    ['方法','输入与输出','可检验问题'],
    ['M0：纯YOLO C','原图→C≥0.02全部框/掩膜/类别','原始目标发现与分类能力'],
    ['M1：整图VLM','原图与10类参考→所有可辨认实例的框/类别','没有YOLO定位时的全图识别'],
    ['M2：YOLO＋V3','复用M0候选；中置信双图复核；不改类/掩膜','减少自动输出错误及其保留代价'],
], '同图比较三组及其职责',append,[3.2,7.3,6.9])
para('M1需要定位多个物体，不能照搬“仅判断洋红色目标”的单实例V3指令。它采用明确标记的整图任务适配版：共享10类描述、可见证据约束和unknown规则，增加规范化框坐标与objects列表。M2仍使用附录A冻结V3。两者是任务级方法比较；R1/R2同候选对照另用于检验路由，不宣称整图比较只改变了一个因素。完整新提示词和逐图清单已写入配套实验预案。',append)
para('纯YOLO另附报C≥0.40和C≥0.80两个预定工作点，避免只用0.02低阈值输出的精度评价YOLO；这些参照不在test重新择优。同输出数量的YOLO置信度排序保留为辅助对照，错误拦截、正确保留和覆盖仍为确认机制的主指标。以上均可由固定预测缓存复算，不增加VLM调用。',append)
eq('P_box = T / D；R_loc = M / G；R_cls = T / G',append)
para('D为输出实例数，G为按原加载规范去重后的参考GT数，M为类别无关Box IoU≥0.50的一对一匹配数，T为M中类别正确数。三个方法均报告输出精度、定位召回、正确识别召回与原始个数；各自最终输出集合采用相同匹配算法。M1没有掩膜也不提供校准检测分数，不报告Mask AP或伪造置信度AP。M0/M2另沿用固定M0候选—GT掩膜匹配，报告3.6四项复核指标。这里最终集合框指标与固定候选复核指标分开列，不混合分母。',append)
para(f'已选48张公开图的既有C缓存中，C≥0.02候选共{retained}项，其中{mid}项在0.40≤C＜0.80；12张实验室图的调用量须用同一C推理后确定。M1计划60个原图请求。图像清单与提示词已冻结，本次新增HTTP请求为0。后续只复用模型、提示词、图像字节、构图及参数完全一致的缓存，V1结果不能替代V3调用。每组报告有效响应率、输入/输出token、延迟中位数和P95，并保留失败与截断，不通过删除困难图提高结果。',append)

# Replace the two method schematics if regenerated from the native Python source.
for caption,name in [('图1 ','framework_v3'),('图2 ','routing_v3')]:
    p=find(caption)._p.getprevious()
    while p is not None and not p.xpath('.//w:drawing'):p=p.getprevious()
    assert p is not None
    file=ART/'figures'/f'{name}.png'
    if file.exists():
        blip=p.xpath('.//a:blip')[0]
        rid=blip.get(qn('r:embed'));d.part.related_parts[rid]._blob=file.read_bytes()

# Keep caption cross references coherent after new tables.
mapping={};i=0
for p in d.paragraphs:
    m=re.match(r'^表(\d+|NEW)\s*(.*)',p.text)
    if m:
        i+=1
        if m.group(1)!='NEW':mapping[m.group(1)]=str(i)
        p.text=f'表{i} {m.group(2)}';p.paragraph_format.keep_with_next=True
for p in d.paragraphs:
    if p.style.name!='Caption':
        for r in p.runs:
            if re.search(r'(?<!代)表\d+',r.text):r.text=re.sub(r'(?<!代)表(\d+)',lambda m:'表'+mapping.get(m.group(1),m.group(1)),r.text)
    if p.style.name.startswith('Heading') or p.style.name=='Title':
        for r in p.runs:r.font.color.rgb=RGBColor(0,0,0)
for p in list(d.paragraphs)+[p for t in d.tables for row in t.rows for c in row.cells for p in c.paragraphs]:
    for r in p.runs:
        rp=r._element.get_or_add_rPr();fonts=rp.rFonts
        if fonts is None:fonts=OxmlElement('w:rFonts');rp.insert(0,fonts)
        fonts.set(qn('w:eastAsia'),'宋体')
d.save(OUT)
assert sha(SRC)==source_hash
check=Document(OUT);assert len(check.inline_shapes)==len(Document(SRC).inline_shapes)
assert any('分别代表8.45、8.60、9.71和14.32' in p.text for p in check.paragraphs)
(ART/'V1_original_prompts.json').write_text(json.dumps({'system':old['v1_system'],'user':old['v1_user']},ensure_ascii=False,indent=2),encoding='utf-8')
audit={'source':str(SRC),'source_sha256':source_hash,'output':str(OUT),'images':len(check.inline_shapes),'tables':len(check.tables),'api_calls':0,'new_training':False,'v1_results_preserved':True,'v3_prompt_sha256':hashlib.sha256((prompt.SYSTEM_PROMPT_V3+'\n'+prompt.USER_PROMPT_V3).encode()).hexdigest(),'selected_images':60,'selected_public_mid_candidates':mid,'selected_public_retained_candidates':retained,'selected_gt_raw_rows_by_source':gt_images,'selected_gt_raw_rows_by_class':gt_raw,'full_validation_ta':threshold['variants']['public_original']['direct_curve'],'common600':old['common600'],'test_main_groups':test['test']['groups'][:2]}
(ART/'audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
(ART/'revised_text.txt').write_text('\n'.join(p.text for p in check.paragraphs),encoding='utf-8')
print(json.dumps({k:v for k,v in audit.items() if k not in {'full_validation_ta','common600','test_main_groups'}},ensure_ascii=False))
