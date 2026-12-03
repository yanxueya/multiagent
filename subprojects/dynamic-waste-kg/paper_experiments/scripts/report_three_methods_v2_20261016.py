"""Revise the current report around three complete image-processing methods."""
from pathlib import Path
import json,shutil
from docx import Document
from docx.shared import Cm,Pt,RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/'artifacts/whole_target_v3_same_images_20261016';V2=ART/'presentation_v3';FIG=V2/'figures'
DOCS=ROOT/'paper_experiments/docs';ORIGINAL_STEM='V3整图与目标确认同图消融实验结果_20261016'
STEM=ORIGINAL_STEM+'_阈值与风险覆盖校核版'
s=json.loads((V2/'summary.json').read_text(encoding='utf-8'))
raw=json.loads((ART/'result.json').read_text(encoding='utf-8'));manifest=json.loads((ART/'manifest.json').read_text(encoding='utf-8'))
examples=json.loads((FIG/'figure_contract.json').read_text(encoding='utf-8'))['example_ids']
timing=s['local_yolo_timing'];standard_timing=s['standard_yolo_timing'];assert timing and timing['same_count_and_classes_images']==60
backup=ART/'presentation_v2/report_before_threshold_metrics_revision';backup.mkdir(exist_ok=True)
for ext in ('docx','md'):
    old=DOCS/(ORIGINAL_STEM+'.'+ext)
    if old.exists() and not (backup/old.name).exists():shutil.copy2(old,backup/old.name)
d=Document();md=[];sec=d.sections[0]
sec.page_width=Cm(21);sec.page_height=Cm(29.7);sec.top_margin=sec.bottom_margin=Cm(2);sec.left_margin=sec.right_margin=Cm(2)
for name,size in [('Normal',10.5),('Title',17),('Subtitle',11),('Heading 1',14),('Heading 2',12),('Caption',9)]:
    style=d.styles[name];style.font.name='Times New Roman';style.font.size=Pt(size);style.font.color.rgb=RGBColor(0,0,0)
    style._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'宋体');style.paragraph_format.space_after=Pt(6);style.paragraph_format.line_spacing=1.2
    for border in list(style._element.xpath('./w:pPr/w:pBdr')):border.getparent().remove(border)
    if name.startswith('Heading'):style.paragraph_format.keep_with_next=True
d.styles['Subtitle'].font.italic=False;d.settings.element.append(OxmlElement('w:doNotAutoCompressPictures'))
f=OxmlElement('w:fldSimple');f.set(qn('w:instr'),'PAGE');sec.footer.paragraphs[0].alignment=1;sec.footer.paragraphs[0]._p.append(f)
def p(text,style=None):md.append(text+'\n');return d.add_paragraph(text,style)
def h(text,level=1):md.append('#'*(level+1)+' '+text+'\n');return d.add_heading(text,level)
def page(text):d.add_page_break();h(text)
def pct(v):return '未定义' if v is None else f'{100*v:.2f}%'
def ratio(v):return f"{v['numerator']}/{v['denominator']} = {pct(v['value'])}"
def table(title,headers,rows,widths):
    p(title,'Caption');t=d.add_table(rows=1,cols=len(headers));t.autofit=False
    for i,(head,width) in enumerate(zip(headers,widths)):t.columns[i].width=Cm(width);t.rows[0].cells[i].width=Cm(width);t.rows[0].cells[i].text=str(head)
    repeat=OxmlElement('w:tblHeader');t.rows[0]._tr.get_or_add_trPr().append(repeat)
    for row in rows:
        cells=t.add_row().cells
        for i,(value,width) in enumerate(zip(row,widths)):cells[i].width=Cm(width);cells[i].text=str(value)
    for ri,row in enumerate(t.rows):
        row._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
        for cell in row.cells:
            for para in cell.paragraphs:
                para.paragraph_format.space_after=Pt(3);para.paragraph_format.space_before=Pt(3);para.paragraph_format.line_spacing=1.05
                for run in para.runs:run.font.size=Pt(9);run.bold=ri==0
            sh=OxmlElement('w:shd');sh.set(qn('w:fill'),'E7EEF2' if ri==0 else ('F6F7F8' if ri%2 else 'FFFFFF'));cell._tc.get_or_add_tcPr().append(sh)
    md.append('| '+' | '.join(headers)+' |\n|'+'---|'*len(headers))
    md.extend('| '+' | '.join(str(v) for v in row)+' |' for row in rows);md.append('')
def eq(prefix,numerator,denominator):
    para=d.add_paragraph();para.alignment=1;om=OxmlElement('m:oMath')
    def run(parent,text):r=OxmlElement('m:r');t=OxmlElement('m:t');t.text=text;r.append(t);parent.append(r)
    run(om,prefix+' = ');frac=OxmlElement('m:f');a=OxmlElement('m:num');b=OxmlElement('m:den');run(a,numerator);run(b,denominator);frac.extend([a,b]);om.append(frac);para._p.append(om)
    md.append(f'`{prefix}=({numerator})/({denominator})`\n')
def lineeq(text):
    para=d.add_paragraph();para.alignment=1;om=OxmlElement('m:oMath');run=OxmlElement('m:r');value=OxmlElement('m:t');value.text=text;run.append(value);om.append(run);para._p.append(om);md.append('`'+text+'`\n')
def fig(name,caption):
    para=d.add_paragraph();para.alignment=1;para.paragraph_format.keep_with_next=True
    para.add_run().add_picture(str(FIG/name),width=Cm(16.8));p(caption,'Caption')
    md.append(f'![{caption}](../../artifacts/whole_target_v3_same_images_20261016/presentation_v3/figures/{name})\n')

names={'M0_standard025':'M0 常规YOLO整图输出','M1_whole_VLM':'M1 直接整图VLM','M2_selective':'M2 三阈值YOLO＋VLM'}
m=s['methods'];mid=s['selection']['medium'];loc=s['selection']['medium_localized'];whole=s['costs']['whole'];target=s['costs']['target']
p('V3整图识别与目标确认同图消融实验','Title');p('同一批六十张图像的三种完整视觉方法比较','Subtitle')
p('本修订比较常规YOLO整图输出、直接整图VLM、三阈值YOLO＋VLM三组。所有方法处理相同60张图，使用相同原GT评价。主结果统一汇总。常规YOLO采用默认预测输出门槛0.25；M2仍以0.02保留候选、0.40—0.80调用复核。原图、权重、提示词和响应不变；本次只重算展示工作点、补测本地耗时和完善指标，没有新增API调用。')
h('1 三组对照与研究问题')
table('表1 三种完整视觉方法',['组别','输入与处理','输出'],[
    ['M0 常规YOLO','固定十类C，整图推理，输出conf≥0.25','原类别、框和mask'],
    ['M1 直接VLM','同一整图，无YOLO标记、类别、置信度或GT','VLM独立输出框及类别'],
    ['M2 本文流程','C候选conf≥0.02；三阈值路由；中置信双图V3复核','高置信直通与同类确认项，保持YOLO类别和mask']
],[3.2,8.1,5.7])
p('0.25是所用Ultralytics版本的常规预测默认值，不是用这60张测试图调出的最优值。0.02是本文候选入口，两者用途不同。原预案conf≥0.02的YOLO计分保留到附录，完整1,566项候选及旧报告均保留；0.40、0.80是M2内部调用边界，不作为额外主方法。')
p('该对照检验完整输出与成本。M1承担目标发现和分类，M2筛选YOLO已有候选。M2的全部自动输出均来自conf≥0.40的候选，因此也是本轮M0≥0.25输出的子集；在固定标签下不能增加原本正确的总数。评价重点为错误拦截与正确保留的取舍。')
p(f"60张含1,052个原GT。M0输出精度{ratio(m['M0_standard025']['precision'])}、正确识别召回{ratio(m['M0_standard025']['correct_recognition_recall'])}；M1为{ratio(m['M1_whole_VLM']['precision'])}和{ratio(m['M1_whole_VLM']['correct_recognition_recall'])}；M2为{ratio(m['M2_selective']['precision'])}和{ratio(m['M2_selective']['correct_recognition_recall'])}。")

page('2 图像抽样与固定设置')
p('图片清单沿用原预案，公开test选48张，实验室test选12张。公开来源配额为CODD 22、InstSeg 23、GlassDebris 3；各来源内按固定盐值、来源和文件名计算SHA-256并排序取样。这里只说明抽样构成，后续结果统一按这60张报告。')
p('选图先于结果读取；不依据类别正确性、GT匹配、尺寸、边缘、mask质量或VLM响应挑图。没有新增人工审核、重新标注或删掉失败图片。实验室图片占比高于原总体，所以汇总值只代表这批固定混合样本，不解释为整个公开数据或未来部署环境的总体性能。')
table('表2 同一批输入的规模',['项目','数量或设置'],[
    ['图像与原GT','60张，1,052个GT'],['共享候选池与M0输出','候选池conf≥0.02有1,566项；M0≥0.25输出1,106项'],
    ['M2低置信待复核','低于Tr，不调用VLM'],['M2目标级VLM请求','221项；区间[0.40,0.80)'],
    ['M1整图VLM请求','60项；每图一次'],['原始调用记录','281条，256条严格有效、25条失败']
],[6.0,11.0])
p('模型C权重SHA-256为'+manifest['weights_sha256']+'。640输入，rect=False，half=False，类别相关NMS IoU=0.70，max_det=300。公开预测来自原冻结缓存，实验室预测来自同一C；没有额外mask NMS、尺寸或边缘过滤。')
p('GT取Ultralytics原test.cache中的类别、框及多边形，保留其原生重复行处理规则。GT只用于离线评价，不送入VLM，也不用于调用前选择。未匹配输出可能是误检、重复、不充分定位或原GT缺标，不能仅凭未匹配就断言真实物体不存在。')

page('2.1 三阈值职责不同，取值依据分别报告')
p('候选阈值Tp回答“保留多少弱候选供后续处理”，复核下界Tr回答“从哪里开始为候选支付语义复核成本”，自动接受界限Ta回答“多高的YOLO置信度可直接输出”。因此Tp按定位保留与候选负担取舍，Tr、Ta按语义确认、直通可靠性、正确保留与调用量取舍，不能套用同一个95%精度判据。')
table('表2A 阈值、作用及证据来源',['阈值','评价对象与判据','当前解释'],[
 ['Tp=0.02','完整公开val＋实验室val；对照0.01缓存的GT匹配损失和候选数量','候选保留工作点；不是最终输出精度门槛'],
 ['Tr=0.40','历史置信分层开发数据；复核接受精度、正确保留及调用负担','调用下界；历史条件结果不等同完整候选性能'],
 ['Ta=0.80','高置信直通精度及改变边界带来的额外复核量','直通与成本的冻结取舍；不保证总体95%'],
],[2.5,8.4,6.1])
p('本轮运行规则：C<Tp不进入候选池；Tp≤C<Tr保留为待复核但不调用VLM；Tr≤C<Ta调用VLM；C≥Ta直接接受。C为YOLO原置信度。中置信响应严格有效且Top-1与YOLO同类才接受，否则进入review_required；不改类、不修mask、不新增尺寸或GT门控。')
h('Tp的整数计数与计算',2)
p('历史完整公开val为797张、20,608个GT；实验室val为36张、92个GT。以0.01缓存为参照，沿用研究者选择的1个百分点定位召回损失容忍预算：公开域最多少匹配floor(20,608×0.01)=206个，实验室最多floor(92×0.01)=0个。预算是经验设计选择，不是理论常数。')
table('表2B 公开val候选下限扫描 原始GT分母20608',['下限t','候选数','匹配GT数','少匹配数','是否≤206'],[
 ['0.01','40,245','19,272',0,'是'],['0.02','35,424','19,133',139,'是'],
 ['0.03','32,982','19,052',220,'否'],['0.04','31,481','18,987',285,'否'],['0.05','30,303','18,916',356,'否'],
],[2.1,3.1,3.1,4.4,4.3])
p('在实际扫描网格中选满足两个域预算的最大下限：0.02减少40,245−35,424=4,821个候选，减少11.98%；匹配损失139/20,608=0.675个百分点。0.03已损失220个并超过206预算；实验室0.01—0.05均匹配90/92。由于Tr固定为0.40，Tp从0.01升到0.02只减少极弱候选存储与待处理量，不能据此宣称减少VLM调用。')

page('2.2 Tr、Ta的历史依据及本轮检验边界')
p('Tr、Ta沿用历史开发工作点，不在本轮60张上重新优化。历史开发响应来自V1字段版本；有效Top-1同类确认的采用逻辑与当前一致，但不能把这些数据标成V3提示词的阈值学习结果。历史语义分析主要采用0.30≤C<0.90的定位有效分层子集。')
p('历史Tr=0.40对应103/108=95.37%的条件确认精度；Tr=0.30为116/124=93.55%。Ta=0.80历史直通结果为163/171=95.32%，只覆盖0.80≤C<0.90内定位有效样本，没有包括所有高置信候选。后续区间表现不单调，不能把0.40称为稳定唯一拐点，也不能用上述分母宣称自然总体达到95%。')
table('表2C 完整公开val直通分支重新配对结果',['直通下界Ta','输出数','定位且类别正确','直通输出精度'],[
 ['0.70','16,059','14,617','14,617/16,059 = 91.02%'],
 ['0.80','13,905','13,113','13,113/13,905 = 94.30%'],
 ['0.85','11,999','11,519','11,519/11,999 = 96.00%'],
 ['0.90','8,913','8,715','8,715/8,913 = 97.78%'],
 ['0.95','1,831','1,797','1,797/1,831 = 98.14%'],
],[3.0,3.1,4.3,6.6])
p('Ta=0.80具有保留更多直通输出、减少调用的理由，但完整公开val精度是94.30%，不是95%保证。若事先要求直通点精度至少95%，该网格中最小达标值是0.85；提高到0.85会把额外1,906项交给VLM，最终是否更好仍取决于这批对象被正确保留或误拒的结果。仅凭直通精度不能证明整条流程最优。')
p('因此正文把0.02/0.40/0.80称为“历史开发后冻结的比较工作点”。本轮用V3测量这一既定配置的实际效果，不声称重新找到V3独立测试最优阈值，不用测试结果反向调阈值。GT定位标签只用于离线结果解释，运行时未用GT预筛。')
p('计数来源：YOLO_VLM三阈值确定过程校核版_20260927.md第3—5节及三阈值重新确认与证据边界_20260927.md。保留历史开发与当前检验的差别，避免把条件子集的高精度当成完整流程精度。')

page('3 共同评价与候选记账')
p('三组共同采用框评价。D是该方法输出数，G是相同图片的GT总数，M为类别无关Box IoU≥0.50一对一匹配数，T为匹配后类别一致数。配对先最大化数量，再最大化总IoU；不利用类别挑选更有利的匹配。')
eq('输出精度 P','T','D');eq('定位召回 Rloc','M','G');eq('正确识别召回 Rcls','T','G')
p('精度回答输出有多可信，定位召回回答目标找得多全，正确识别召回同时要求定位和类别正确。失败图的GT仍进入G；unknown进入输出分母但不算正确类别。M1无mask和置信度排序，因此不报告Mask AP或AP。这里不是模型C正式全test的mAP指标。')
p('M0/M2另在C≥0.02的共享候选池一次完成类别无关mask匹配（320×320栅格、IoU≥0.50）。随后固定每个候选的正确性标签，不因拒绝而重新分配GT。a=正确接受，b=错误接受，c=正确拒绝，d=错误拦截，N=a+b+c+d。')
eq('接受错误风险 R','b','a+b');eq('正确保留 Q','a','a+c');eq('错误拦截 I','d','b+d');eq('自动覆盖 φ','a+b','N')
eq('正确结果误拒 FNR','c','a+c')
p('I回答“原本错误的候选中拦住了多少”；Q回答“原本正确的候选中留下多少”；FNR=1−Q必须同时给出。R衡量已接受输出的错误风险，φ衡量自动承担了多少候选。拒绝指转入review_required，不等于永久删除。分母a+c是原本正确候选数，b+d是原本错误候选数，a+b是自动接受数，N是被评价候选池大小。')
p('正文以风险与正确保留的配对指标为主要机制评价，并以风险—覆盖率曲线展示完整取舍。这采用选择性预测的评价思想（Geifman与El-Yaniv，SelectiveNet，ICML 2019）；并非重新训练SelectiveNet或据此推导本研究三阈值。')
p('GT正确识别召回T/G与候选正确保留Q不同：前者还惩罚未发现GT，后者只衡量既有候选中的正确项损失；不能都简称“正确覆盖率”。GT定位匹配子集仅用于调用后的诊断；运行时没有GT过滤器。框重配对与固定候选mask记账不要求正确数量完全相同。')

page('4 三种完整方法的同图结果')
table('表3 全部60张的共同框评价 GT为1052',['方法','输出D','匹配M','正确T','输出精度','定位召回','正确识别召回'],[
    [names[k],z['D'],z['M'],z['T'],pct(z['precision']['value']),pct(z['localization_recall']['value']),pct(z['correct_recognition_recall']['value'])]
    for k,z in m.items()
],[4.0,1.6,1.6,1.6,2.5,2.5,3.2])
p('M0采用常规conf≥0.25输出1,106项，定位匹配962项、类别正确912项；输出精度912/1,106=82.46%，正确识别召回912/1,052=86.69%。这是本批图像在这一工作点的原GT计分，不是模型C正式全test的mAP。原候选入口0.02的结果保留在附录，不能再把该低门槛59.90%当成常规YOLO表现。')
p('M1从整图独立发现目标，输出926项，定位匹配826项、类别正确723项。输出精度723/926=78.08%，正确识别召回723/1,052=68.73%。M1输出的是框，未提供实例mask；它的整图发现与分类不能直接替代专用分割前端。')
p('M2输出892项，其中848项满足框定位与类别一致，精度848/892=95.07%，正确识别召回848/1,052=80.61%。相比常规M0少输出214项，框评价正确数量少64项；接受精度提高12.61个百分点，正确识别召回降低6.08个百分点。该取舍包含置信度路由贡献，不能全部归因于VLM。')
p('本节只保留三组完整结果。为区分语义复核和简单抬高置信门槛，辅助置信度工作点与同候选对照移入机制分析和附录，不再作为主结果分组。')

page('5 选择性复核实际保留和拦截了什么')
table('表4 同一批候选的固定mask记账',['评价池','N','正确接受a','错误接受b','正确拒绝c','错误拦截d','接受精度'],[
    [name,z['N'],z['a'],z['b'],z['c'],z['d'],pct(z['precision'])]
    for name,key in [('全部候选','full'),('全部中置信候选','medium'),('中置信且GT定位匹配','medium_localized')]
    for z in [s['selection'][key]]
],[4.5,1.6,2.1,2.1,2.1,2.1,2.5])
p(f"M2对221个中置信候选发起复核，自动确认107项：78项正确、29项错误；114项转入待复核，其中37项原本正确、77项原本错误。接受精度78/107={pct(mid['precision'])}；正确保留78/115={pct(mid['correct_retention'])}；错误拦截77/106={pct(mid['wrong_interception'])}；覆盖107/221={pct(mid['coverage'])}。")
p(f"在135项GT定位匹配的中置信候选上，VLM接受80项，78项正确、2项错误，精度78/80={pct(loc['precision'])}。这一条件结果不能替代全部221项的72.90%。另外27个被接受候选未达到固定mask匹配标准；这不自动证明它们都不是有效真实物体，仍受到原GT与mask阈值影响。")
p('三阈值最终保留892项。在固定mask标签下，835项正确、57项错误，接受精度835/892=93.61%；第4节框重新评价为848/892=95.07%。差别源于几何指标和GT重配对，不是VLM改类。尤其原实验室案例I051中，删掉候选后框配对会从2个变成3个类别一致匹配；不能据此声称VLM增加了原候选的正确数。')

page('5.1 错误拦截、正确保留及其代价')
p('在固定1,566项候选标签上，原正确937项、原错误629项。这里的“正确”同时要求固定mask匹配与类别正确；未匹配候选按原GT计为错误，因此全池错误不等同纯语义错类。四格计数可直接检查筛选得失，不依赖输出后重新分配GT。')
def counts_frac(n,den):return f'{n}/{den} = {pct(n/den if den else None)}'
def metric_row(name,z):
    return [name,counts_frac(z['d'],z['b']+z['d']),counts_frac(z['a'],z['a']+z['c']),
            counts_frac(z['c'],z['a']+z['c']),counts_frac(z['b'],z['a']+z['b']),counts_frac(z['a']+z['b'],z['N'])]
table('表4A 同一固定候选池的可靠性与覆盖取舍',['策略或评价池','错误拦截 I','正确保留 Q','正确误拒 FNR','接受风险 R','自动覆盖 φ'],[
 metric_row('常规YOLO≥0.25，全池',s['standard_yolo_fixed_pool']),
 metric_row('M2完整路由，全池',s['selection']['full']),
 metric_row('仅中置信VLM，221项',mid),
 metric_row('中置信GT定位匹配，135项',loc),
],[3.4,2.72,2.72,2.72,2.72,2.72])
p('全流程拦截572/629=90.94%的原错误，保留835/937=89.11%的原正确，误拒102/937=10.89%。与常规YOLO在同池的896个正确、210个错误相比，M2少接受61个正确和153个错误。两者都按同一固定mask标签计数；不能把61与框重配对中的64混用。')
p('90.94%是置信度路由和VLM的联合拦截率，包括低于Tr的待复核项，不是VLM独立拦截率。真正进入VLM的221项原正确115项、原错误106项：确认78个正确和29个错误，拦截77个错误，同时误拒37个正确。错误拦截率77/106=72.64%，正确保留率78/115=67.83%，正确误拒率37/115=32.17%。调用失败也按未确认记账，不能先剔除失败再计算。')
p('135项GT定位匹配子集上接受78/80=97.50%，拦截18/20=90.00%的语义错误，但仍误拒37/115=32.17%的正确项。该高精度是调用后的条件诊断，不代表实际筛入VLM的221项具有97.50%精度，也不证明运行时已识别出全部定位有效目标。')
p('因此本研究的主要收益表述为“减少未经确认的错误自动输出，并报告为此损失的正确覆盖”，不表述为新增正确分类。不能单独挑90%以上的比例证明方法有效；第6节在相同正确保留数下比较错误输出，检验VLM是否超出单纯提高YOLO门槛。')

page('6 复核信息与风险覆盖取舍')
fig('medium_risk_coverage.png','图1 全部60张中置信候选的风险覆盖关系。左为221项完整池，右为135项GT定位匹配诊断池；星号为冻结同类确认工作点，不新增运行时阈值。')
table('表5 保留相同正确数量时的YOLO排序对照',['评价池','共同正确数','YOLO错误','VLM错误','少输出错误数'],[
    [name,z['a'],z['equal_correct_yolo']['b'],z['b'],z['wrong_output_reduction']]
    for name,key in [('全部候选','full'),('全部中置信候选','medium'),('中置信且GT定位匹配','medium_localized')]
    for z in [s['selection'][key]]
],[5.0,3.0,3.0,3.0,3.0])
p('对照将相同池按YOLO置信度降序排列，同分按候选ID，保留达到a个正确结果所需的最短前缀。GT只用于离线比较点，不用于线上选阈值。合并60张后重新排序，结果不能简单加总原来源分层表。')
p('全部中置信候选保留相同78个正确结果时，YOLO留下48个错误，VLM留下29个，少19个。这支持本冻结混合样本中存在超出YOLO置信度排序的筛选信息；同时37个正确项被拒绝。条件子集更高精度不代表完整自然总体已有稳定增益。')

page('7 调用次数与token消耗')
h('7.1 三组方法的实际调用',2)
table('表6 调用单位和响应有效性',['方法','图片数','VLM调用数','平均调用每图','有效响应','失败响应'],[
    ['M0 原始YOLO',60,0,'0', '不适用','不适用'],
    ['M1 直接VLM',60,whole['requests'],f"{whole['requests_per_image']:.2f}",whole['completed'],whole['failed']],
    ['M2 三阈值YOLO＋VLM',60,target['requests'],f"{target['requests_per_image']:.2f}",target['completed'],target['failed']]
],[4.4,2.0,2.5,3.0,2.5,2.6])
p(f"M1每图一次请求。M2仅对中置信候选请求，因此26张不调用VLM，另外34张合计221次；平均221/60=3.68次/图，最多一张34次。不能把一次目标调用的耗时当成整张图耗时。相对于全1,566候选逐个复核，221次是14.11%的请求预算；该全候选方案未在本60张运行，只是路由数量对照。")
h('7.2 输入和输出token分别计量',2)
table('表7 实际返回的usage统计',['方法','输入token','输出token','已知总token','usage覆盖'],[
    ['M0 原始YOLO',0,0,0,'无API'],
    ['M1 直接VLM',f"{whole['input_tokens_known']:,}",f"{whole['output_tokens_known']:,}",f"{whole['total_tokens_known']:,}",'60/60'],
    ['M2 三阈值YOLO＋VLM',f"{target['input_tokens_known']:,}",f"{target['output_tokens_known']:,}",f"{target['total_tokens_known']:,}",'220/221']
],[4.4,3.0,3.0,3.6,2.0])
eq('每图已知token均值','已知输入token + 已知输出token','全部60张图')
p('M1：(92,020+127,781)/60=3,663.35 tokens/图。M2：(336,437+31,907)/60=6,139.07已知tokens/图。M2有一次data_inspection_failed请求无usage，未知量不记成零，因此368,344是已知总量，不是保证完整的计费总量。token计数沿用供应商返回值，不换算图像像素或猜测人民币费用。')
p('M2每次目标响应较短，但重复发送场景、裁剪和类别参照，已知总token高于直接整图VLM约67.58%。不能写成本文流程同时更省token；其开销优势仅能相对于全目标逐个复核的预算说明。')

page('7 调用时间与每张图等待量')
h('7.3 每次API请求的实际时间',2)
table('表8 已完成记录的API耗时 含失败',['方法','请求数','均值秒','中位秒','P95秒','累计请求秒'],[
    ['M1 直接VLM',whole['requests'],f"{whole['request_seconds_mean']:.2f}",f"{whole['request_seconds_median']:.2f}",f"{whole['request_seconds_p95']:.2f}",f"{whole['request_seconds_sum']:.2f}"],
    ['M2 目标复核',target['requests'],f"{target['request_seconds_mean']:.2f}",f"{target['request_seconds_median']:.2f}",f"{target['request_seconds_p95']:.2f}",f"{target['request_seconds_sum']:.2f}"]
],[4.4,2.0,2.5,2.5,2.5,3.1])
p('每条耗时从HTTP调用前计时至响应读取、解析完成或失败，包含网络和供应商处理等待。P95是请求耗时经验分位数，不是95%置信区间。M1中位19.35秒/请求，M2中位4.95秒/目标请求，不能据此直接推出一张图也只需4.95秒。')
h('7.4 把同一图内的请求加起来',2)
lineeq('Wᵢ = tᵢ₁ + tᵢ₂ + ⋯ + tᵢₙ')
p('tᵢⱼ表示第i张图第j次API请求耗时，n表示该图请求数；没有请求时Wᵢ=0。先把同图各目标请求加起来，再对全部图片求均值。')
eq('每图平均API等待量 Wmean','所有图请求耗时总和','60')
table('表9 同一图片内部请求耗时之和',['方法','每图均值秒','每图中位秒','每图P95秒','无需API图数'],[
    ['M0 原始YOLO','0','0','0',60],
    ['M1 直接VLM',f"{whole['image_api_seconds_mean']:.2f}",f"{whole['image_api_seconds_median']:.2f}",f"{whole['image_api_seconds_p95']:.2f}",0],
    ['M2 三阈值YOLO＋VLM',f"{target['image_api_seconds_mean']:.2f}",f"{target['image_api_seconds_median']:.2f}",f"{target['image_api_seconds_p95']:.2f}",26]
],[4.4,3.0,3.0,3.0,3.6])
p('M1：2,208.17/60=36.80秒/图；M2：1,155.11/60=19.25秒/图。它们是观测到的串行等价请求等待量，不是本轮两队列并发时的墙钟耗时，也不含裁剪编码和完整流水线开销。最大2个在途请求的执行条件已记录；不以这些值声称受控硬件下的严格端到端加速。')
h('7.5 YOLO本地时间单独补测',2)
p(f"固定C在RTX 5060 Laptop GPU上补测同60张，每图3次，2次预热不计；CUDA同步计时，含文件读取、predict及类别与mask多边形转换，不含加载模型。常规M0≥0.25每张3次中位数的平均为{standard_timing['seconds_mean_image_medians']*1000:.2f}毫秒，中位{standard_timing['seconds_median_image_medians']*1000:.2f}毫秒，P95 {standard_timing['seconds_p95_image_medians']*1000:.2f}毫秒。M2低门槛前端的均值为{timing['seconds_mean_image_medians']*1000:.2f}毫秒，中位{timing['seconds_median_image_medians']*1000:.2f}毫秒，P95 {timing['seconds_p95_image_medians']*1000:.2f}毫秒。两种设置60/60张候选数量和类别顺序均与对应冻结输出一致；API等待是额外成本。这是同机分别补测的描述性计时，不作为严格随机交叉基准。")

page('8 三组方法的结果与成本图')
fig('three_method_comparison.png','图2 全部60张的三方法输出精度与正确识别召回。M0为常规conf≥0.25，M2为冻结三阈值路由；输出精度提高伴随正确识别召回下降。')
fig('api_cost_comparison.png','图3 三组方法的每图API等待量与已知token量。左为同一图内请求耗时之和的样本均值，不是完整端到端耗时；右的M2有1条usage缺失。本地YOLO的M0均值28.78毫秒、M2前端33.34毫秒另见第7节。')

page('9 同一图像的三方法实例展示')
fig(f'example_{examples[0]}.png',f'图4 固定示例{examples[0]}。左为常规YOLO≥0.25输出，中为直接整图VLM，右为三阈值YOLO＋VLM。')
fig(f'example_{examples[1]}.png',f'图5 固定示例{examples[1]}。三组均绘出各自输出；原尺寸图和逐候选表可另行放大核对。')
p('示例沿用原冻结清单，未因本次汇总方式重选。YOLO与M2仅画原mask和类别，M1只画真实返回框；M2不修mask或改类。完整60张已同步更新为这一三组形式。')

page('10 补充实例与接口诊断')
fig(f'example_{examples[2]}.png',f'图6 固定示例{examples[2]}，展示另一图像内容下的三组直接输出。')
fig(f'example_{examples[3]}.png',f'图7 固定示例{examples[3]}。如果没有中置信候选，M2由YOLO高置信直通，结果相同符合机制。')
p('整图60条响应中57条严格有效。两条使用0–1000整数坐标，另有一条证据字段类型错误；原严格结果保留，不重新调用。单位换算诊断仅修统一0–1000整数坐标，不修类别或框位置，其结果列于附录。不能把格式失败一概当成视觉识别失败。目标221条中199条严格有效、22条失败，失败仍按未确认进入分母。')

page('11 结果解释与已有路由消融')
p('本轮完整三方法比较显示：直接整图VLM在原GT上的正确识别召回低于YOLO前端；本文流程对YOLO输出进行筛选，自动精度提高并损失部分正确覆盖。M0使用常规输出门槛0.25，主表的全部精度变化仍包含阈值路由贡献；第6节同候选等正确保留对照用于辨别VLM额外筛选信息。')
p('对这一固定混合样本，可写为：三阈值YOLO＋VLM在892项自动输出中有848项满足框定位及类别一致，输出精度95.07%，正确识别召回80.61%；在221个中置信候选上，确认器保留78项正确并拦截77项错误，同时拒绝37项正确。在相同正确保留数下，错误输出由YOLO排序的48项降为29项。没有据此证明所有自然候选总体均有统计稳定增益。')
p('效率应按实际开销表述：本样本M2每图平均串行API等待量低于直接整图VLM，但已知token较高，也远慢于本地YOLO。其工程价值是用选择性调用获得更可信的自动分类结果，为后续场景状态与规划提供输入；不据此声称掩膜适合抓取、所有成本都减少或具备实时性。')
old=raw['historical_val700_R1_R2']['strategies']
table('表10 既有val700路由消融 独立于本轮60张',['策略','调用','接受','正确接受','错误接受','正确拒绝','错误拦截'],[
    [name,calls,z['a_correct_accepted']+z['b_wrong_accepted'],z['a_correct_accepted'],z['b_wrong_accepted'],z['c_correct_not_accepted'],z['d_wrong_not_accepted']]
    for name,key,calls in [('R1全调用','r1',700),('R2选择性','r2',400)] for z in [old[key]['all_700_E_candidates']]
],[3.0,2.0,2.0,2.5,2.5,2.5,2.5])
p('该表保留原EVALV3验证集缓存归属，不与本轮结果混合。其预测mask去重及分层抽样不同，不能把两者当同一总体。KG后续接收accepted或review_required及事件来源，本消融不证明图数据库增加视觉精度。')

page('12 冻结V3提示词')
p('V3只输出top_1_class、top_2_class、evidence_for_top_1、evidence_against_top_1。有效Top-1同类决定确认，证据用于解释而不参与评分，不新增decision分支。')
h('12.1 目标级System原文',2);p(manifest['prompts']['instance_system'])
h('12.2 目标级User输入',2);p('Identify the same marked target in both images. Category reference: 后接下一页共同类别描述JSON。第一张为标记目标轮廓的整图，第二张为向四周扩边30%的无标记裁剪；不提供YOLO类别、置信度或GT。')
h('12.3 整图任务System原文',2);p(manifest['prompts']['whole_image_system'])
h('12.4 整图User输入',2);p('Locate and classify the visible target objects in this image. Category reference: 后接同一类别描述JSON，只传无标记整图。目标token上限1536，整图16384；模型qwen3.8-max，temperature=0，enable_thinking=False。')

page('13 共同类别描述与复现材料')
reference=json.loads(manifest['prompts']['instance_user'].split('Category reference:\n',1)[1])
table('表11 两种VLM任务共用描述',['类别','描述原文'],[[k,' '.join(v)] for k,v in reference.items()],[4.1,12.9])
p('图像、类别描述、V3原文、真实响应和三阈值均未改变。本次补充60张本地YOLO计时，M0按常规0.25输出重算，M2和原响应不变；全部原始记录保留。每图请求、耗时及token明细见presentation_v3/per_image_cost.csv。')
p('逐图、逐候选、逐输出GT配对表继续保留；三方法图集同步采用M0≥0.25。由于GT可能缺标或错标，数值解释限定于原GT。若以后修订GT，须形成新版本并重评全部方法。')
p('评价思想参考：Geifman, Y., El-Yaniv, R. (2019). SelectiveNet: A Deep Neural Network with an Integrated Reject Option. Proceedings of ICML, PMLR 97:2151–2159. https://proceedings.mlr.press/v97/geifman19a.html。实现默认值参考：Ultralytics Predict文档，https://docs.ultralytics.com/modes/predict/，并已核对本机8.4.66预测器默认conf=0.25。两者不作为本研究阈值数值的证明。')

page('附录 辅助工作点与坐标单位诊断')
aux=s['appendix_workpoints']
table('表A1 全60张的辅助计分 不作为主方法分组',['辅助设置','输出D','正确T','输出精度','正确识别召回'],[
    [name,aux[k]['D'],aux[k]['T'],pct(aux[k]['precision']['value']),pct(aux[k]['correct_recognition_recall']['value'])]
    for k,name in [('M0_Tp','原预案YOLO候选≥0.02'),('M0_0.40','YOLO仅取conf≥0.40'),('M0_0.80','YOLO仅取conf≥0.80'),('M1_coordinate_sensitivity','整图VLM坐标单位诊断')]
],[5.0,2.0,2.0,4.0,4.0])
p('主文采用常规0.25工作点；原预案0.02候选结果与0.40、0.80工作点均保留为诊断，防止把阈值贡献全归给VLM。原0.02结果为59.90%精度、89.16%正确识别召回，不能与当前0.25行混用。坐标单位诊断为既有两条整数坐标响应除以1000，其他字段及几何不修复，不能替换严格主结果。')
p('原版本的按来源结果仍在历史原始result.json中，可审计但不在本修订主结果中分层。60张混合面板重新汇总后的19项错误减少量，与原公开48张的14项属于不同统计范围，不是更换了响应或修改了评价标签。')

d.save(DOCS/(STEM+'.docx'));(DOCS/(STEM+'.md')).write_text('\n'.join(md),encoding='utf-8')
(V2/'report_manifest.json').write_text(json.dumps({'document':str(DOCS/(STEM+'.docx')),'tables':len(d.tables),'figures':len(d.inline_shapes),
    'native_equations':len(d.element.xpath('//m:oMath')),'main_groups':list(names),'images':60,'new_api_calls':0,'original_version_backup':str(backup)},ensure_ascii=False,indent=2),encoding='utf-8')
print('Revised report written',len(d.tables),'tables',len(d.inline_shapes),'figures')
