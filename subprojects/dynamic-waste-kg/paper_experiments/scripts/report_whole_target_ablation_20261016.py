"""Build the completed ablation report with bundled python-docx and native math."""
from pathlib import Path
import json,csv
from docx import Document
from docx.shared import Cm,Pt,RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/'artifacts/whole_target_v3_same_images_20261016'
DOCS=ROOT/'paper_experiments/docs'
STEM='V3整图与目标确认同图消融实验结果_20261016'
data=json.loads((ART/'result.json').read_text(encoding='utf-8'));assert data['status']=='complete'
pre=json.loads((ART/'preflight.json').read_text(encoding='utf-8'))
manifest=json.loads((ART/'manifest.json').read_text(encoding='utf-8'))
figcontract=json.loads((ART/'figures/figure_contract.json').read_text(encoding='utf-8'))
d=Document();md=[]
sec=d.sections[0];sec.page_width=Cm(21);sec.page_height=Cm(29.7)
sec.top_margin=sec.bottom_margin=Cm(2);sec.left_margin=sec.right_margin=Cm(2)
for name,size in [('Normal',10.5),('Title',17),('Subtitle',11),('Heading 1',14),('Heading 2',12),('Caption',9)]:
    s=d.styles[name];s.font.name='Times New Roman';s.font.size=Pt(size);s.font.color.rgb=RGBColor(0,0,0)
    s._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'宋体')
    s.paragraph_format.space_after=Pt(6);s.paragraph_format.line_spacing=1.2
    for border in list(s._element.xpath('./w:pPr/w:pBdr')):border.getparent().remove(border)
    if name.startswith('Heading'):s.paragraph_format.keep_with_next=True
d.styles['Subtitle'].font.italic=False
compress=OxmlElement('w:doNotAutoCompressPictures');d.settings.element.append(compress)
footer=sec.footer.paragraphs[0];footer.alignment=1
field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');footer._p.append(field)

def p(text,style=None):md.append(text+'\n');return d.add_paragraph(text,style)
def h(text,level=1):md.append('#'*(level+1)+' '+text+'\n');return d.add_heading(text,level)
def page(text):d.add_page_break();h(text)
def pct(x):return '未定义' if x is None else f'{100*x:.2f}%'
def frac(x):return f"{x['numerator']}/{x['denominator']} = {pct(x['value'])}"
def table(title,headers,rows,widths):
    p(title,'Caption');t=d.add_table(rows=1, cols=len(headers));t.autofit=False
    for i,(head,width) in enumerate(zip(headers,widths)):
        t.columns[i].width=Cm(width);t.rows[0].cells[i].width=Cm(width);t.rows[0].cells[i].text=str(head)
    repeat=OxmlElement('w:tblHeader');t.rows[0]._tr.get_or_add_trPr().append(repeat)
    for row in rows:
        cells=t.add_row().cells
        for i,(value,width) in enumerate(zip(row,widths)):cells[i].width=Cm(width);cells[i].text=str(value)
    for ri,row in enumerate(t.rows):
        cant=OxmlElement('w:cantSplit');row._tr.get_or_add_trPr().append(cant)
        for cell in row.cells:
            for para in cell.paragraphs:
                para.paragraph_format.space_after=Pt(3);para.paragraph_format.space_before=Pt(3);para.paragraph_format.line_spacing=1.05
                for r in para.runs:r.font.size=Pt(9);r.bold=ri==0
            sh=OxmlElement('w:shd');sh.set(qn('w:fill'),'E7EEF2' if ri==0 else ('F6F7F8' if ri%2 else 'FFFFFF'));cell._tc.get_or_add_tcPr().append(sh)
    md.append('| '+' | '.join(headers)+' |\n|'+'---|'*len(headers))
    for row in rows:md.append('| '+' | '.join(str(v).replace('\n',' ') for v in row)+' |')
    md.append('')
def eq(prefix,num,den):
    para=d.add_paragraph();para.alignment=1;o=OxmlElement('m:oMath')
    def mr(parent,text):r=OxmlElement('m:r');t=OxmlElement('m:t');t.text=text;r.append(t);parent.append(r)
    mr(o,prefix+' = ');f=OxmlElement('m:f');a=OxmlElement('m:num');b=OxmlElement('m:den');mr(a,num);mr(b,den);f.extend([a,b]);o.append(f);para._p.append(o)
    md.append(f'`{prefix}=({num})/({den})`\n')
def figure(filename,caption):
    para=d.add_paragraph();para.alignment=1;para.paragraph_format.keep_with_next=True
    para.add_run().add_picture(str(ART/'figures'/filename),width=Cm(16.8));p(caption,'Caption')
    md.append(f'![{caption}](../../artifacts/whole_target_v3_same_images_20261016/figures/{filename})\n')

labels={'M0_Tp':'M0 YOLO ≥0.02','M0_0.40':'M0 YOLO ≥0.40','M0_0.80':'M0 YOLO ≥0.80',
        'M1_whole_VLM':'M1 整图VLM严格','M1_coordinate_sensitivity':'M1 坐标单位诊断','M2_selective':'M2 选择性确认'}
pub=data['common_box_results']['public'];lab=data['common_box_results']['lab']
mid=data['same_candidate_mask_results']['public_medium'];loc=data['same_candidate_mask_results']['public_medium_localized']

p('V3整图识别与目标确认同图消融实验','Title')
p('冻结十类模型C与真实Qwen响应的结果报告','Subtitle')
p('本实验检验整图VLM、专用分割前端与选择性语义确认的分工。按照预先冻结的60张图片清单，保持十类模型C及Tp=0.02、Tr=0.40、Ta=0.80，真实调用同一Qwen模型。VLM仅确认YOLO，不改类别或掩膜。以下结果均由原始响应和原GT计算，无新增人工校核。')
h('1 实验问题与逻辑校核')
p('整图对照回答“没有YOLO定位时，VLM能发现并正确命名多少标注实例”；目标复核回答“固定YOLO候选后，VLM能拦截多少错误，同时保留多少正确结果”。两项任务的输出几何和计算量不同，因此作为方法分工对照，并非只改变一个组件的严格单因素消融。')
table('表1 三种方法与控制工作点',['组别','输入与处理','自动输出'],[
    ['M0','固定C整图推理，conf≥0.02','全部候选类别及原掩膜'],
    ['M0附加工作点','同一预测缓存，分别取conf≥0.40与≥0.80','预定置信度筛选，无VLM'],
    ['M1','原始整图，无YOLO框、mask、类别或GT','独立输出目标框和类别'],
    ['M2','复用M0；[0.40,0.80)送双图V3；≥0.80直通','仅保留确认或直通项；类别与mask不改变']
],[3.2,8.0,5.8])
p('M2是M0候选子集，在固定候选正确性标签下不能靠确认增加正确总数。其工程目标是减少错误自动输出，并报告由此失去的正确结果。纯YOLO两个额外工作点用于检验仅提高置信门槛能否达到类似取舍。')
p(f"公开48张：M2输出精度{frac(pub['M2_selective']['output_precision'])}，正确识别召回{frac(pub['M2_selective']['correct_recognition_recall'])}。实验室12张相应为{frac(lab['M2_selective']['output_precision'])}和{frac(lab['M2_selective']['correct_recognition_recall'])}。这些是本冻结样本的框评价，不等同于YOLO正式Mask mAP。")

page('2 数据抽样与冻结配置')
table('表2 图像来源与实际请求量',['来源','原test图数','选中图数','GT数','YOLO候选','中置信调用'],[
    [src,total,data['common_box_results'][src if src!='lab' else 'lab']['M0_Tp']['images'],
     data['common_box_results'][src if src!='lab' else 'lab']['M0_Tp']['G'],
     data['common_box_results'][src if src!='lab' else 'lab']['M0_Tp']['D'],
     sum(r['source']==src and r['vlm_required'] for r in data['candidates'])]
    for src,total in [('codd',388),('instseg',398),('glassdebris',52),('lab',36)]
],[3.0,2.6,2.6,2.4,3.4,3.0])
p('公开48张按来源占比用最大余数分配为22、23、3张，实验室独立选12张。各来源内按SHA-256("whole_image_v3_comparison_20261015_v1|来源|文件名")升序取配额。先定图片，再读取预测和GT；不依据VLM表现、类别正确性、尺寸、边缘或mask质量挑样本。图像清单与原冻结指纹一致。')
p('公开与实验室分别报告，不把实验室过采样后的60张合计当自然总体。GlassDebris只有3张，实验室中置信只有5项，不支持稳定的分层统计推断。InstSeg存在同物体和连续帧关联，图像数不等于独立物体数；该test已多次查看，称冻结比较样本。')
p('模型C权重指纹为76511f0d3644726d0431428c1c7948791b24c847a4c2a823c7176c349faddd79。输入640，rect=False，half=False，类别相关NMS IoU=0.70，max_det=300；不添加mask NMS，不过滤小物体、细长物体或边缘目标。公开预测复用已核对图像、标签和权重指纹的缓存，实验室12张用同一C新推理；无训练。')
p('GT取Ultralytics原test.cache经过原生重复行处理后的类别、框与实例多边形，共1,052项。GT只用于离线评价，没有送入VLM或用于调用前选择；缺标和错标未事后修正。若以后修订GT，必须形成新版本并重评全部方法。')
p('本报告中的“错误”和“定位有效”均指相对于这版GT的评价标签。未匹配输出可能来自误检、重复或不充分定位，也可能对应缺标的真实物体；不能仅由未匹配就断言物体不存在或mask一定不正确。实例图保留原GT对照，避免把标注缺口归因于模型。')

page('3 指标定义与计算分母')
p('共同框评价中，D是该方法自动输出数量，G是所选图片的GT总数；M为Box IoU≥0.50的类别无关一对一匹配数，T为匹配后类别一致数量。先最大化匹配数，再最大化总IoU，输入索引保持确定性顺序；不利用类别来寻找更有利的匹配。')
eq('输出精度 P','T','D');p('自动输出中，有多少同时满足定位匹配和类别一致。D=0时精度未定义。unknown输出计入D，可匹配定位，但类别计错。')
eq('定位召回 Rloc','M','G');p('GT实例有多少被输出框有效覆盖；不要求分类正确。')
eq('正确识别召回 Rcls','T','G');p('GT实例有多少既定位匹配又类别一致。失败图的GT仍计入G。')
p('没有置信度排序的M1不计算AP，没有mask的M1不计算Mask AP；本表中的召回率不是Ultralytics在其置信度扫描下输出的正式Mask recall。')
p('固定候选mask评价中，在M0≥Tp的完整池一次完成类别无关mask配对（320×320栅格，IoU≥0.50），随后固定标签，避免拒绝一个候选后把GT转分给另一个候选。a为正确接受，b为错误接受，c为正确待复核，d为错误待复核；N=a+b+c+d。')
eq('接受风险 R','b','a+b');eq('正确保留 Q','a','a+c');eq('错误拦截 I','d','b+d');eq('自动覆盖 φ','a+b','N')
p('定位有效子集是调用之后的离线诊断，不是运行时可获得的GT过滤器。最终输出框重新配对与固定候选mask记账回答不同问题，数字不要求完全相同。')

page('4 公开数据的整图共同评价')
table('表3 公开48张共同框评价 GT为1017',['方法','D','M','T','输出精度','定位召回','正确识别召回'],[
    [labels[m],pub[m]['D'],pub[m]['M'],pub[m]['T'],pct(pub[m]['output_precision']['value']),
     pct(pub[m]['localization_recall']['value']),pct(pub[m]['correct_recognition_recall']['value'])] for m in labels
],[4.0,1.5,1.5,1.5,2.6,2.6,3.3])
p('M0≥0.02用于展示候选发现上限附近的输出，并非给纯YOLO故意设置低精度对手；≥0.40和≥0.80直接显示提高置信门槛的取舍。M2与三个固定YOLO工作点同时比较，不在test上重新选最优阈值。')
table('表4 原GT下按公开来源分层',['来源与方法','G','D','T','输出精度','正确识别召回'],[
    [src+' / '+labels[m],data['common_box_results'][src][m]['G'],data['common_box_results'][src][m]['D'],
     data['common_box_results'][src][m]['T'],pct(data['common_box_results'][src][m]['output_precision']['value']),
     pct(data['common_box_results'][src][m]['correct_recognition_recall']['value'])]
    for src in ('codd','instseg','glassdebris') for m in ('M0_0.40','M1_whole_VLM','M2_selective')
],[5.0,1.8,1.8,1.8,3.2,3.4])
p('来源差异反映图像密度、可见目标、类别覆盖及原标注条件的共同作用，不能据此单独归因于某种材料难度。尤其不能因整图VLM格式失败便断言该图所有物体都不可识别。坐标单位诊断与有效响应子集在后文单列。')

page('5 实验室数据与同候选复核')
table('表5 实验室12张共同框评价 GT为35',['方法','D','M','T','输出精度','正确识别召回'],[
    [labels[m],lab[m]['D'],lab[m]['M'],lab[m]['T'],pct(lab[m]['output_precision']['value']),
     pct(lab[m]['correct_recognition_recall']['value'])] for m in labels
],[4.3,1.7,1.7,1.7,3.6,4.0])
p('实验室图像通常物体少、堆叠较简单，且C已经包含实验室训练数据。高置信直通占比较高，中置信复核只有5项，因此该组主要检查域内系统行为，不能证明VLM跨环境或易混淆类别的一般改善。')
p('实验室框评价出现M2正确35项、M0≥0.40正确34项，并不表示VLM改正了一个类别：输出集合改变后，类别无关最优框配对重新分配了GT。固定mask标签下，M2仍只是保留34个原本正确候选，另接受1个未达mask匹配标准的候选。类别从未改写。几何重新计分与固定候选记账必须同时报告，不能据前者声称语义纠错或新增检测。')
table('表6 固定mask候选的确认与拒绝',['评价池','N','a','b','c','d','接受精度'],[
    [name,z['N'],z['a'],z['b'],z['c'],z['d'],pct(z['precision'])]
    for name,key in [('公开全部候选','public_full'),('公开中置信','public_medium'),
                     ('公开中置信且定位有效','public_medium_localized'),('实验室中置信','lab_medium')]
    for z in [data['same_candidate_mask_results'][key]]
],[5.0,1.6,1.6,1.6,1.6,1.6,3.0])
p(f"公开中置信复核接受{mid['a']+mid['b']}项，其中{mid['a']}项正确、{mid['b']}项错误；另有{mid['c']}项原本正确但未接受，{mid['d']}项错误被拦截。接受精度={mid['a']}/{mid['a']+mid['b']}={pct(mid['precision'])}；正确保留率={mid['a']}/{mid['a']+mid['c']}={pct(mid['correct_retention'])}；错误拦截率={mid['d']}/{mid['b']+mid['d']}={pct(mid['wrong_interception'])}。")
p(f"定位有效中置信诊断池为{loc['N']}项，接受精度{loc['a']}/{loc['a']+loc['b']}={pct(loc['precision'])}。这一条件结果不能替代全部{mid['N']}项中置信的结果。")

page('6 错误筛选与风险覆盖关系')
figure('medium_risk_coverage.png','图1 相同公开中置信候选内的风险覆盖关系。左为完整中置信池，右为GT定位有效诊断子集；星号为冻结规则工作点。VLM曲线只到其实际可确认的最大覆盖率。')
table('表7 保留相同正确数量时的YOLO排序对照',['评价池','相同正确数','YOLO错误','VLM错误','减少错误数'],[
    [name,z['a'],z['same_correct_retention_yolo']['b'],z['b'],z['wrong_reduction_equal_correct']]
    for name,key in [('公开全部候选','public_full'),('公开中置信','public_medium'),('公开中置信且定位有效','public_medium_localized')]
    for z in [data['same_candidate_mask_results'][key]]
],[5.0,3.0,3.0,3.0,3.0])
p('对照将相同池按YOLO置信度降序排列，同分按候选ID，取达到VLM所保留a个正确结果的最短前缀，再比较错误数量。GT只用于离线确定等正确保留比较点；不据此选择线上新阈值。曲线的置信度排序截点同样只为诊断，不增加第四个运行时阈值。')
p('接受精度提高本身不足以证明语义信息增益：拒绝更多项也会改变精度。表7直接检验在相同正确保留水平下，VLM是否比YOLO置信度排序少输出错误；正负差值均完整报告，不强制预期方向。')
p('公开定位有效中置信池为132项，原本正确113项、错误19项；VLM接受78项，其中76项正确、2项错误，接受精度76/78=97.44%，正确保留率76/113=67.26%，错误拦截率17/19=89.47%。全216项中置信池的接受精度为76/104=73.08%；26个接受项未达到固定mask匹配标准，另2个已定位项类别错误。条件97.44%不能写成整个复核区间的精度。')

page('7 格式失败与实际调用成本')
unit=data['whole_coordinate_sensitivity']
table('表8 同一模型的实际请求与成本',['域与任务','请求 完成 失败','token已知条数','已知总token','延迟中位秒','P95秒'],[
    [domain+' / '+task,f"{z['required_requests']} / {z['completed']} / {z['failed']}",
     z['usage_coverage'],z['known_total_tokens'],f"{z['seconds_median']:.2f}" if z['seconds_median'] is not None else 'NA',
     f"{z['seconds_p95']:.2f}" if z['seconds_p95'] is not None else 'NA']
    for domain in ('public','lab') for task,z in data['costs'][domain].items()
],[3.2,4.0,2.4,3.0,2.4,2.0])
p('请求均记录实际返回模型；temperature=0，enable_thinking=False。目标级使用冻结1536-token上限，整图使用16384-token上限。目标输入为标记整图及30%扩边无标记裁剪，整图输入不含YOLO提示。3,557条缓存审计无完全相同请求命中，故本轮不存在用V1或val响应代替test。')
p('失败原因包括接口结构不符合约定和供应商拒绝输入。data_inspection_failed输入保留失败，不再次发送；其余未发送候选继续一次性处理。所有失败仍在目标确认的正确保留、错误拦截及调用计量分母内。逐项失败原因保存在result.json，不把接口失败一概称为语义误判。')
p('为避免密集整图任务阻塞目标复核，执行期间改用两个独立串行队列，最多2个在途请求。表中时延为该并发条件下单请求实际耗时；累计请求耗时不是墙钟端到端时间。失败响应计入请求数；usage缺失不记成零。')
p(f"严格整图协议失败不删除图片和GT。额外坐标诊断仅将一致的0–1000整数框除以1000，共适配{unit['count']}张：{', '.join(unit['adapted_image_ids']) or '无'}。不修其他字段、类别或框位置。单位解释属于明确假设，结果保持敏感性归属。")
valid=data['whole_valid_response_subset_diagnostic']['public']
p(f"在严格整图响应有效的公开{valid['M1_whole_VLM']['images']}张同图诊断子集中，M1输出精度{frac(valid['M1_whole_VLM']['output_precision'])}，正确识别召回{frac(valid['M1_whole_VLM']['correct_recognition_recall'])}；相同图片上M0≥0.40为{frac(valid['M0_0.40']['output_precision'])}和{frac(valid['M0_0.40']['correct_recognition_recall'])}。这组条件诊断用于解释发现与分类行为，主结果仍包含全部48张公开图。")
p(f"M2实际复核221/1566={221/1566:.2%}的候选。若所有目标均逐一复核，逻辑上需1,566个请求；该全调用数量是按路由计算的反事实预算，并未在本60张上执行。M1仅60次整图请求，因此不能声称M2调用次数少于直接整图VLM，也不能声称增加VLM比纯YOLO更省算力。")

page('8 共同评价的直观比较')
figure('common_box_comparison.png','图2 公开与实验室分别报告的输出精度及正确识别召回。星号任务名称表示坐标单位敏感性。纯YOLO两个预定工作点与M2一起展示，防止只对比低门槛候选。')
p('输出精度衡量自动结果可信度，正确识别召回衡量标注目标的完整正确覆盖；两者需同时阅读。M2不补检或改类，失去部分召回是确认筛选的直接代价。框评价结果受原GT缺标、错标与几何配对影响，因此不将其替代模型C正式全test分割指标。')
p('后续实例图按原冻结清单的各来源第1张确定，未依据效果筛选；完整60张的三方法图及原GT、坐标单位诊断图均保留，可逐图核查。YOLO与M2只画原mask及类别，不增加框；M1只画其真实返回框及类别。M2保留掩膜的颜色与类别和M0一致，没有合成或人工改善分割。')

page('9 CODD与InstSeg实例展示')
figure('example_codd.png',f"图3 CODD固定示例{figcontract['examples'][0]}。三列依次为YOLO≥0.40、严格整图VLM、选择性确认。原尺寸图另存，不能只从该图推断该域总体表现。")
figure('example_instseg.png',f"图4 InstSeg固定示例{figcontract['examples'][1]}。密集目标和原GT不完备会同时影响定位与类别评价；图中差异必须结合逐候选计分表解读。")

page('10 玻璃与实验室实例展示')
figure('example_glassdebris.png',f"图5 GlassDebris固定示例{figcontract['examples'][2]}。该域仅3张，作为逐图诊断。")
figure('example_lab.png',f"图6 实验室固定示例{figcontract['examples'][3]}。若图中无中置信目标，M2与YOLO高置信输出相同是路由预期行为。")

page('11 与已有R1 R2消融的衔接')
old=data['historical_val700_R1_R2']['strategies']
table('表9 已完成val700路由消融 原冻结配对',['策略','调用数','接受数','正确接受','错误接受','正确拒绝','错误拦截'],[
    [name,calls,z['a_correct_accepted']+z['b_wrong_accepted'],z['a_correct_accepted'],z['b_wrong_accepted'],z['c_correct_not_accepted'],z['d_wrong_not_accepted']]
    for name,key,calls in [('R1 全调用','r1',700),('R2 三阈值','r2',400)]
    for z in [old[key]['all_700_E_candidates']]
],[3.0,2.0,2.0,2.5,2.5,2.5,2.5])
p('该表来自真实四字段V3的既有EVALV3 val700缓存，并非本轮60张结果。其样本在预测mask去重后按置信度分层并进行簇分散抽样，包含与本轮无额外mask NMS不同的抽样处理，因此不把两个样本的比例直接比较或汇总。旧V1的PRB样本另有归属，也没有改名为V3。')
p('R1与R2复用完全相同的响应，属于路由消融；本轮M0/M1/M2增加的是同图的整图发现与目标确认分工对照。两类实验互补，不再追加无描述提示词消融，不在test调参。')
h('11.1 可纳入论文的结果表述',2)
p(f"在预先冻结的48张公开和12张实验室图像上，本文比较专用分割前端、整图视觉语言模型及三阈值选择性确认。公开图像包含1,017个原GT，M0≥0.40输出{pub['M0_0.40']['D']}项，正确定位分类{pub['M0_0.40']['T']}项；M1严格输出{pub['M1_whole_VLM']['D']}项，正确{pub['M1_whole_VLM']['T']}项；M2输出{pub['M2_selective']['D']}项，正确{pub['M2_selective']['T']}项。M2的输出精度为{pct(pub['M2_selective']['output_precision']['value'])}，正确识别召回为{pct(pub['M2_selective']['correct_recognition_recall']['value'])}。")
p(f"在公开{mid['N']}个中置信候选中，VLM确认保留{mid['a']}个正确结果并拦截{mid['d']}个错误，同时将{mid['c']}个原本正确的候选转入待复核。与保留相同正确数的YOLO排序相比，错误输出数由{mid['same_correct_retention_yolo']['b']}变为{mid['b']}。该对照直接说明本冻结样本中的语义筛选与置信度排序差异，不能据一次样本差值声称自然总体具有统计稳定增益。")
p('知识图谱后续接收accepted或review_required状态及原始证据来源；该整图消融本身不证明知识图谱提高视觉精度。KG连续状态验证和关系约束证据应放在独立状态维护实验节，与本节视觉结果形成输入—状态衔接。')

page('12 冻结提示词与证据字段')
p('目标级V3保持四字段，不输出decision或VLM自报置信度。Top-1参与同类确认；Top-2和最多三条正反可见证据用于检查混淆与解释，不参与加权评分。字段结构是否合法属于接口有效性条件，不能把证据文本长度当分类置信度。')
h('12.1 目标级System原文',2);p(manifest['prompts']['instance_system'])
h('12.2 目标级User结构',2)
p('Identify the same marked target in both images. Category reference: 后接下一页共同类别描述JSON。原文完整保存在frozen_prompts.json和运行manifest中，未加入YOLO类别、置信度、GT或匹配标记。')
h('12.3 整图任务System原文',2);p(manifest['prompts']['whole_image_system'])
h('12.4 整图User结构',2)
p('Locate and classify the visible target objects in this image. Category reference: 后接完全相同的类别描述JSON。系统仅调整整图目标发现和归一化框输出任务，不预告图中实例数、GT类别或YOLO候选。')

page('13 共同类别参照与复现材料')
reference=json.loads(manifest['prompts']['instance_user'].split('Category reference:\n',1)[1])
table('表10 V3与整图任务共用的可见视觉描述',['类别','完整描述'],[[name,' '.join(value)] for name,value in reference.items()],[4.1,12.9])
p('描述给出可能可见的特征，不规定每个实例必须具备全部特征；特别对石膏板、软硬塑料给出避免仅凭颜色、平板形或弯曲形状判断的约束。原型知识在此作为分类参照，不能据此声称KG数据库查询本身增加了视觉精度。')
p('复现材料包括冻结图像清单、原文提示词、模型及数据指纹、全部请求哈希、原始响应、usage与时延、逐图框评价、逐候选固定mask记账及60张原尺寸三方法图。原GT与坐标单位诊断另存，不在效果图中修改或补画。')
p('运行脚本：run_whole_target_ablation_20261016.py；计分：analyze_whole_target_ablation_20261016.py；绘图：plot_whole_target_ablation_20261016.py。代码测试覆盖最大匹配优先、总IoU次级目标、unknown处理、空集合、重复JSON键和坐标诊断边界。未进行训练、阈值重选、GT重标注或机器人动作。')

d.save(DOCS/(STEM+'.docx'))
(DOCS/(STEM+'.md')).write_text('\n'.join(md),encoding='utf-8')
(ART/'report_manifest.json').write_text(json.dumps({'document':str(DOCS/(STEM+'.docx')),
    'tables':len(d.tables),'figures':len(d.inline_shapes),'native_equations':len(d.element.xpath('//m:oMath')),
    'api_completed':data['progress'],'new_training':0,'old_manuscripts_modified':False},ensure_ascii=False,indent=2),encoding='utf-8')
print('REPORT',DOCS/(STEM+'.docx'),'tables',len(d.tables),'figures',len(d.inline_shapes))
