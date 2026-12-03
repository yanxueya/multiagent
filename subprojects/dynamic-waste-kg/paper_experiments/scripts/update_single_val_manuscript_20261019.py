"""Unify the manuscript around the original val700 and frozen test400."""
from pathlib import Path
import json, hashlib, re
from docx import Document
from docx.shared import Inches, Pt
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/'artifacts/single_val_manuscript_20261019'
SRC=ROOT/'paper_experiments/docs/小论文_组合阈值与风险覆盖图更新稿_20261019.docx'
OUT=ROOT/'paper_experiments/docs/小论文_单一验证集开发与测试统一稿_20261019.docx'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
before=sha(SRC); d=Document(SRC); p=list(d.paragraphs); t=list(d.tables)
assert len(p)==375 and len(t)==48
v=json.loads((ART/'analysis.json').read_text(encoding='utf8'))
def change(i,text): p[i].text=text
def remove(i):
    el=p[i]._p
    if el.getparent() is not None:el.getparent().remove(el)
def table(n,rows):
    tb=t[n-1]
    assert len(rows[0])==len(tb.columns),(n,len(rows[0]))
    while len(tb.rows)>len(rows):tb._tbl.remove(tb.rows[-1]._tr)
    while len(tb.rows)<len(rows):tb.add_row()
    for ri,row in enumerate(rows):
        for cell,text in zip(tb.rows[ri].cells,row):
            cell.text=str(text)
            for para in cell.paragraphs:
                para.paragraph_format.keep_with_next=False
                for run in para.runs:run.font.size=Pt(8.5);run.bold=ri==0
    for row in tb.rows:
        pr=row._tr.get_or_add_trPr()
        if pr.find(qn('w:cantSplit')) is None:pr.append(OxmlElement('w:cantSplit'))
    return tb
def replace_image(caption_index,filename,width=6.25):
    el=p[caption_index]._p.getprevious();assert el.xpath('.//w:drawing')
    ip=Paragraph(el,d._body);ip.clear();ip.add_run().add_picture(str(filename),width=Inches(width))
    ip.paragraph_format.keep_with_next=True
    p[caption_index].paragraph_format.keep_with_next=False
    p[caption_index].paragraph_format.keep_together=True
def fraction(n,den):return f'{n}/{den}＝{100*n/den:.2f}%'

# Methods define rules; sampling and measurements belong to chapters 4 and 5.
change(40,'候选下限Tₚ控制定位覆盖损失；复核下限Tᵣ与直接接受下限Tₐ由同一批验证集候选及共同的分支可靠性准则确定。随后固定三阈值，在验证集上比较路由策略，并在公开测试集上评价错误筛选与调用开销。验证集用于开发，测试结果用于检验固定配置的表现。')
change(45,'3.3.2 同一验证样本的两个自动接受分支')
change(46,'在验证候选中，以离线GT配对定义定位有效诊断集合Ωᴸ。Cᵢ为YOLO类别置信度；Yᵢ＝1表示候选定位配对成功且类别正确；Aᵢ＝1表示有效VLM Top-1与YOLO同类。r和t分别为待比较的复核下界与直接接受下限。P_high(t)计算高分直通精度，P_review(r,t)计算中分同类确认精度。两分支共享候选来源、配对规则与类别标签。')
change(51,'设条件接受精度目标q＝0.95。在有限网格中枚举(r,t)，保留r<t、两个分母非零且P_high(t)≥q、P_review(r,t)≥q的组合。先取可行组合中最小的t，保留较大的高分直通分支；再在该t下取最小的r，保留较宽的复核区间。该顺序避免将精度与调用量合成为任意加权总分。')
change(54,'q是开发者设定的点估计目标，不是置信区间下限或实际任务的安全概率。有限网格上的准则交点与局部峰值用于说明取值依据；阈值选定后固定，不依据测试结果重新调参。')
change(57,'Uᵢ表示最终接受原YOLO类别。固定配置后，在包含定位失败候选的完整集合Ω统计正确接受a、错误接受b、正确暂缓c、错误暂缓d，并计算接受精度、正确保留率、错误拦截率及调用量。定位有效子集用于解释语义确认能力；完整集合用于反映实际运行中定位与分类共同造成的错误。')
remove(139)
change(140,'4.3 阈值开发与测试样本')
change(141,'模型C、640输入、NMS IoU＝0.70及max_det＝300保持固定。完整公开val含797张图像、20608个GT。以conf＝0.01记录低分预测，在0.01、0.02、0.03、0.04、0.05上扫描Tₚ；公开域额外定位损失预算为206个GT，实验室域预算为0。该步骤使用两域完整验证预测，不使用下述700项抽样结果决定候选下限。')
table(13,[['研究环节','研究问题','固定输入与变化因素','主要指标'],
 ['阈值开发','候选下限与复核上下界如何确定','两域完整val确定Tₚ；val 700项枚举Tᵣ、Tₐ','定位损失个数；两个分支的条件精度'],
 ['实验Ⅰ 整图三方案','完整图像处理方案的发现与分类表现','同一60张图；YOLO、整图VLM、选择性系统','输出精度、正确识别召回、每图资源'],
 ['实验Ⅱ 开发消融','路由保留和拦截什么，减少多少调用','复用阈值开发的同一700项；比较R0/R1/R2','四格计数、风险覆盖、调用成本'],
 ['实验Ⅱ 固定配置测试','所选配置在公开test上的表现','四层400项概率样本；冻结三阈值与确认规则','样本指标、条件诊断、总体扩展估计']])
change(143,'4.3.1 同一批700项验证集候选')
change(144,'从公开val抽取700项候选，来自327张图像。按置信度划分七层：[0.30,0.40)、[0.40,0.50)、[0.50,0.60)、[0.60,0.70)、[0.70,0.80)、[0.80,0.85)、[0.85,0.90)，每层取100项。层内按固定盐值、图像名、候选编号及置信度的SHA-256排序。允许同图多个候选；不按尺寸、触边、类别正确性或GT匹配结果选样，也不增加预测掩膜去重。')
change(145,'在C≥0.02的完整预测池上，按类别无关Mask IoU≥0.50进行最大数量一对一匹配，再将配对结果固定到抽中的700项。由此得到408项定位有效候选，其中351项类别正确、57项错类；另外292项未获得有效配对。Tᵣ和Tₐ均用这408项做条件标定，而调用和完整路由评价仍保留全部700项。小目标、边缘碎片及细长金属或管材均未因尺寸被排除。')
change(146,'同一批700项同时用于阈值开发与R0/R1/R2路由消融。每项仅需已有的一次最终保存响应，共同调用的候选复用同一响应。该消融说明工作点在开发样本中的取舍，不承担独立验证功能。由于采用置信层等额抽样，其原始比例描述这批样本，不直接代表完整val自然分布；样本不含C≥0.90，不能据此计算Tₐ＝0.90的高分直通精度。')
change(147,'开发消融按有效Top-1同类确认规则重算存档响应，不使用其中的辅助decision字段。存档请求与附录A的四字段运行模板并非逐字相同；提示词及响应原文、请求哈希和成本记录保留于复现材料。本文不把复用缓存记作新调用，也不将接口整理当成重新完成的提示词实验。')
change(148,'4.3.2 数据使用与评价边界')
change(149,'阈值开发只使用验证集；固定配置随后用于公开test的400项概率样本。实验Ⅰ另以60张固定图像比较整图处理方案，其目的为评价目标发现与最终输出，不参与阈值选择。各实验的候选数、图像数和用途列于表14。')
remove(150)
change(151,'表14 开发与测试数据的使用方式')
table(14,[['集合','候选/图像','抽样或处理','离线定位有效','用途'],
 ['val开发样本','700 / 327','七个置信层各100项；不额外去重','408；复核分支203','确定Tᵣ、Tₐ；同批路由消融'],
 ['test复核样本','400 / 247','四个置信层各100项；不额外去重','237','固定配置测试与总体扩展'],
 ['整图比较','60张；1052个GT','固定来源配额与图像清单','目标复核221项中135项','三种完整图像方案比较']])
change(152,'GT仅用于开发计算和离线诊断，不参与实际调用或接受规则。既有test曾参与探索性分析，因此此处报告固定配置在该测试语料上的结果，不将其称为新取得的外部独立验证。')
change(161,'实验Ⅱ在相同YOLO候选及固定候选—GT对应关系上，检验语义确认与路由分别改变哪些输出。模型、提示信息、确认规则和响应缓存保持固定，仅改变是否调用及是否直接接受。验证集先按第3.3节选定工作点，随后进行开发消融；公开test用于报告固定工作点的表现。')
change(162,'开发消融复用上述700项：R0接受全部YOLO候选，不调用VLM；R1复核全部700项，仅同类确认；R2将低于0.40的100项暂缓，复核[0.40,0.80)的400项，直接接受[0.80,0.90)的200项。R1与R2共同400项逐项使用相同响应。R0不是整图实验中的conf＝0.25基线，而是本抽样候选集合的全采用参照。')
change(163,'公开test含838张图像。模型C在C≥0.02入口产生27461项候选，其中[0.40,0.80)为4108项。将该区间分成四个0.10宽置信层，各取100项，共400项、247张图像；层内按固定盐值、图像名和候选编号的SHA-256排序。抽样不读取GT、类别正确性、来源、尺寸或触边信息，不增加预测掩膜去重。')
change(165,'400项原始整数用于描述分层样本；自然总体接受数量按各层Nₕ/nₕ扩展后，与高置信分支全集计数合并。扩展系数恢复原总体的置信层构成，不参与阈值选择。')
change(166,'实验Ⅰ以整图最终输出评价发现与分类，实验Ⅱ以固定候选评价路由及确认。两类实验分别报告，不合并样本量；调用失败作为暂缓保留在分母中。')
change(188,'资源指标包括每图API请求耗时总和、每次请求中位数与P95，以及输入、输出token。请求耗时包含网络与服务排队，其总和为串行等价耗时，不是并发端到端延迟。缓存成本按每个候选最终保存请求统计，缺失usage另报；重试历史未纳入该比较，因此不等同于账户总账单。')
change(195,'5.2 验证集阈值开发结果')
table(20,[['Tₚ','候选数','匹配GT数','相对0.01损失','206个预算'],
    ['0.01',40245,19272,0,'满足'],['0.02',35424,19133,139,'满足'],
    ['0.03',32982,19052,220,'超出'],['0.04',31481,18987,285,'超出'],
    ['0.05',30303,18916,356,'超出']])
change(198,'相较0.01，0.02减少4821项候选，少匹配139个GT，未超过206个损失预算；0.03损失220个GT，超出预算。实验室val在0.01与0.02均匹配90/92个GT，因此Tₚ取网格中最大合格值0.02。随后用同一批700项验证候选确定Tᵣ与Tₐ。')
change(200,'在700项中固定的408项定位有效候选内，两条自动接受分支均以95%为开发精度目标。先检查Tₐ：0.70时高分直通为221/239＝92.47%，未达标；0.80时为164/172＝95.35%，首次达标；0.85时为85/88＝96.59%，但会缩小直接接受分支。依据第3.3节的顺序准则，固定Tₐ＝0.80后再比较复核下界。')
change(204,'0.40同时是该离散曲线的局部峰值与首次越过95%准则线的位置。提高YOLO分数下界后，VLM同类确认精度不必单调增加：保留的类别构成、错误共识及样本量同时改变。因此选择依据是两个分支的共同准则，而非肉眼挑选曲线转折。0.10步长的扫描确定一个可复算工作点，未证明连续阈值空间的全局最优。')
change(207,'5.2.3 组合计数与调用范围')
change(210,'实际调用为700项中的400项，其中203项在离线评价中定位有效，其余197项仍须计入调用和完整结果。该配置的条件计数用于解释参数选择；包含定位失败的开发消融结果见第5.4.1节，固定配置的测试结果见第5.4.2节。')
for i in [211,212,213,214]:remove(i)

# Development ablation: every value below derives from the ORIGINAL sample.
change(239,'5.4 实验Ⅱ 同候选开发消融与固定配置测试')
change(240,'5.4.1 同一批700项的开发消融')
change(241,'表28 验证集700项的同候选路由结果')
rows=[['路径','调用','a/b/c/d','接受精度','正确保留','覆盖']]
for name,label,calls in [('R0','R0 YOLO全采用',0),('R1','R1 全量复核',700),('R2','R2 三阈值',400)]:
    z=v['strategies']['all'][name]
    rows.append([label,calls,'/'.join(str(z[k]) for k in 'abcd'),fraction(z['a'],z['accepted']),fraction(z['a'],351),fraction(z['accepted'],700)])
table(28,rows)
change(242,'700项中原YOLO正确351项、错误349项。R1全量复核接受260项正确和164项错误，暂缓91项正确并拦截185项错误；R2接受269项正确和143项错误，暂缓82项正确并拦截206项错误。相较R1，R2少调用300次，正确输出增加9项、错误输出减少21项。该比较来自选取阈值的同一开发样本，反映开发工作点的取舍。')
table(29,[['区间','候选数','R1正确/错误接受','R2正确/错误接受','R1/R2调用'],
 ['[0.30,0.40)',100,'13/32','0/0','100/0'],['[0.40,0.80)',400,'105/107','105/107','400/400'],
 ['[0.80,0.90)',200,'142/25','164/36','200/0'],['总计',700,'260/164','269/143','700/400']])
change(244,'R2在低分段比R1少接受13项正确和32项错误；高分直通则恢复22项正确，同时增加11项错误。两者合计为正确增加9项、错误减少21项。中间400项的响应和采用规则完全相同，故输出相同。低分暂缓造成的错误减少属于路由效果，不能全部归因于VLM的语义判断。')
change(245,'表30 验证集复核分支的四格计数')
change(246,'表31 验证集复核分支的计算过程')
table(30,[['分析集合','N','正确接受a','错误接受b','正确暂缓c','错误暂缓d']]+
 [[label,z['N'],z['a'],z['b'],z['c'],z['d']] for label,z in [('全部中区间400项',v['medium']['all']),('离线定位有效203项',v['medium']['localized'])]])
table(31,[['分析集合','接受精度','正确保留率','错误拦截率','接受覆盖率']]+
 [[label,fraction(z['a'],z['accepted']),fraction(z['a'],z['a']+z['c']),fraction(z['d'],z['b']+z['d']),fraction(z['accepted'],z['N'])]
 for label,z in [('全部中区间400项',v['medium']['all']),('离线定位有效203项',v['medium']['localized'])]])
change(247,'复核分支400项原正确166项、原错误234项。同类确认接受105项正确和107项错误，精度105/212＝49.53%；暂缓61项正确并拦截127项错误。203项离线定位有效子集中，同类确认仅接受5项错类，精度105/110＝95.45%，错误拦截32/37＝86.49%。两个集合均保留105/166＝63.25%的原正确结果；条件精度提高来自评价对象排除了定位失效，不能解释为运行时自动修复了掩膜。')
change(248,'补充图S7显示同一复核分支的风险—覆盖关系。完整400项的错误风险为107/212＝50.47%、覆盖为212/400＝53.00%；定位有效203项分别为5/110＝4.55%及110/203＝54.19%。星号表示所有同类确认输出，曲线前缀用于解释选择性筛选，不增加部署阈值。')
change(249,'在相同正确保留数105项下，取YOLO置信度从高到低首次达到该正确数的最短前缀，完整候选错误为114项，VLM为107项；定位有效子集分别为21项和5项。图中竖虚线连接同一正确保留率的两点。结果分别减少7项与16项错误，支持该开发样本中的错误筛选作用；其测试表现另见下节。')
change(250,'表32 验证集同候选路由的API资源')
table(32,[['策略','请求数','累计请求秒','输入token','输出token','usage覆盖']]+
 [[k,z['required_requests'],f"{z['summed_request_seconds_not_wall_time']:.2f}",z['known_input_tokens'],z['known_output_tokens'],f"{z['usage_coverage']}/{z['required_requests']}"] for k,z in v['costs'].items()])
c1,c2=v['costs']['R1'],v['costs']['R2'];time_save=100*(1-c2['summed_request_seconds_not_wall_time']/c1['summed_request_seconds_not_wall_time']);token_save=100*(1-c2['known_total_tokens']/c1['known_total_tokens'])
change(252,f'图11 验证集开发消融的资源开销。R0、R1、R2共用700项，分别调用0、700、400次。R2相对R1请求数减少42.86%，累计请求时间减少{time_save:.2f}%，已记录token减少{token_save:.2f}%。时间是逐请求耗时之和；token按有usage的请求汇总。')
replace_image(252,ART/'figures/val_routing_cost.png')
change(253,f'R1有效响应693/700，R2有效394/400；失败均保留在分母。R1累计请求3521.35s，已记录1180072 token；R2分别为2003.01s和668078 token。节省量为300/700＝42.86%、(3521.35−2003.01)/3521.35＝{time_save:.2f}%和(1180072−668078)/1180072＝{token_save:.2f}%。单次请求中位数/P95：R1为4.93/6.64s，R2为4.92/6.62s。未返回usage分别7项和6项，token为已记录量；此处不计候选的历史重试开销。')
change(261,'图12 公开test复核样本的风险、覆盖与正确保留。（a、c）完整400项；（b、d）其中237项离线定位有效候选。上排星号为同类确认的最终接受集合；下排竖虚线比较同样保留122项正确结果时的错误输出。曲线描述等额分层样本，未扩展为自然总体。')
replace_image(261,ART/'figures/test_risk_coverage.png')
change(269,'5.4.4 测试调用成本')
change(270,'400次测试请求中，有效响应358项、失败42项；usage覆盖399/400，已记录输入625368 token、输出60250 token，共685618 token。单次请求中位数5.07s、P95为6.69s，累计请求耗时2142.93s。失败保留在400项及各置信层分母中；测试成本独立于验证集开发消融统计。')
remove(271);t[37]._tbl.getparent().remove(t[37]._tbl);remove(272)
change(295,'6.2 阈值开发与测试的关系')
change(296,'复核上下界使用同一验证样本、同一匹配键和双分支精度准则确定。0.40是在Tₐ＝0.80时最低合格的离散下界，亦为该扫描曲线的局部峰值。95%表达定位有效条件下的开发目标；实际调用仍包括定位失败，因此不能将该目标解释为完整候选接受精度或安全保证。')
change(297,'验证集700项既用于选择阈值，也用于说明路由机制，其消融结果会受到开发选择影响。公开test保持阈值固定，分别报告完整复核集合、定位有效子集和自然总体扩展结果。实验Ⅰ检验完整图像处理方案，实验Ⅱ检验固定候选的路由与确认；目标级复核相对全量目标复核减少调用，但相对整图VLM未减少所有资源维度。')
change(302,'本文建立了选择性视觉确认与事件知识状态流程。两域定位预算及同一验证样本的双分支精度准则确定0.02、0.40、0.80工作点。开发消融中，三阈值相对全量目标复核少调用42.86%；固定60张同图比较达到95.07%的输出精度与80.61%的正确识别召回。公开test的237项定位有效候选中，同类确认精度为93.85%，完整400项为62.89%；分层扩展得到90.77%的系统接受精度和55.17%的覆盖估计。结果表明选择性确认可提高条件子集的接受可靠性，但完整流程仍受定位失效限制。知识状态实验验证冲突撤销、重新确认、历史保留与关系约束，为后续单目标决策提供可查询依据。')

# Supplement: retain the requested S2 and current qualitative evidence; remove obsolete cohorts.
change(350,'附录C 补充图表')
change(351,'本附录的开发图均来自第4.3节同一批700项及其子集，测试图来自固定配置的400项；整图比较保持独立的60张清单。图中明确标出候选数、离线诊断范围和实际调用分母。')
change(353,'补充图S2 三阈值开发证据。（a）两域定位预算：公开域少匹配139个GT，预算206个；实验室仍匹配90/92。（b、c）同一验证700项的高分直通与同类确认，95%为条件开发目标，0.40为局部峰值和首次达标网格点。（d）组合共用408项定位有效分母：正确269/282，覆盖282/408；色条为实际调用数，主配置400次，其中203项定位有效。')
change(355,'补充图S1 选择性语义确认流程。程序采用有效Top-1同类确认；参考标注仅用于离线评价。')
# S1 already appears with the knowledge-query illustration in the main text.
change(357,'补充图S3 同一60张图像上的三方案精度与正确识别召回。原始GT与Box匹配规则统一，精度与召回分别体现可靠性及遗漏代价。')
change(359,'补充图S4 整图比较中的目标复核分支风险—覆盖关系。左为全部221项，右为135项离线定位有效候选；蓝线为YOLO置信度前缀，紫线为同类确认后按原置信度排序的前缀，星号为完整确认输出。')
change(361,'补充图S5 语义确认的离线条件四格计数。左为验证集203项，右为测试集237项定位有效候选；绿色为正确接受或错误拦截，浅橙为错误接受或正确暂缓。定位有效条件仅用于评价。')
replace_image(361,ART/'figures/conditional_counts.png')
for i in [362,363,364,365]:remove(i)
change(367,'补充图S6 视觉确认与知识状态流程。阈值由验证集确定；深度与机器人接口表示后续衔接，不计入当前验证范围。')
change(369,'补充图S7 验证集开发样本的风险、覆盖与正确保留。（a、c）700项中处于复核区间的400项；（b、d）其中203项离线定位有效候选。上排横轴为接受数/相应候选数，纵轴为错误接受数/接受数。下排横轴为正确接受数/原正确数，纵轴为错误输出个数；竖虚线连接同样保留105项正确结果的两方法。蓝线为YOLO置信度前缀，紫线为同类确认集合的原置信度前缀；星号为完整确认输出。')
replace_image(369,ART/'figures/val_risk_coverage.png')
for index,old,new in [(355,1,3),(357,3,4),(359,4,5),(361,5,6),(367,6,7),(369,7,8)]:
    p[index].text=p[index].text.replace(f'补充图S{old} ',f'补充图S{new} ',1)
p[248].text=p[248].text.replace('补充图S7','补充图S8')

# Remove development-log phrasing without erasing evidence boundaries.
for para in d.paragraphs:
    if para.style.name=='Caption':
        for run in para.runs:run.font.size=Pt(9)
        para.paragraph_format.keep_together=True
    if para.text.startswith('图7 ') or para.text.startswith('图8 '):
        para.text=para.text.replace('示例身份沿用冻结清单，未为本轮改善结果重新挑选。','示例取自固定60张图像清单，展示各方法全部最终输出。')
    if '本文统一展示' in para.text and para.text.startswith('以下给出'):
        para.text='附录给出V3目标级运行提示词。输入为标记原图和外扩裁剪图，不提供YOLO类别、置信度或GT。程序校验响应后，以Top-1是否与YOLO同类决定接受；各实验保留实际请求与响应，缓存重算口径见第4.3节。'

# One removed table; regenerate captions and all explicit table references in one pass.
for para in d.paragraphs:
    if not re.search(r'表(?:3[89]|4[0-8])(?!\d)',para.text):continue
    for run in para.runs:
        run.text=re.sub(r'表(\d+)',lambda m:'表'+str(int(m[1])-1) if int(m[1])>=39 else m[0],run.text)
for tb in d.tables:
    for row in tb.rows:
        for cell in row.cells:
            for para in cell.paragraphs:
                for run in para.runs:
                    run.text=re.sub(r'表(\d+)',lambda m:'表'+str(int(m[1])-1) if int(m[1])>=39 else m[0],run.text)

# Short evidence tables should stay together instead of leaving a single data row on a page.
for number in [14,35,36]:
    tb=t[number-1]
    for ri,row in enumerate(tb.rows):
        for cell in row.cells:
            for para in cell.paragraphs:para.paragraph_format.keep_with_next=ri<len(tb.rows)-1
    previous=tb._tbl.getprevious()
    if previous is not None and previous.tag==qn('w:p'):
        Paragraph(previous,d._body).paragraph_format.keep_with_next=True

text='\n'.join(x.text for x in d.paragraphs)+'\n'+'\n'.join(c.text for tb in d.tables for r in tb.rows for c in r.cells)
for forbidden in ['D_cal','D_check','另700','597张','107/114','107/204','1278493','716397','3166.55','1828.94','原370','历史11类']:
    assert forbidden not in text,forbidden
assert len(d.tables)==47 and len(d.inline_shapes)==25,(len(d.tables),len(d.inline_shapes))
for prefix in ('图','表'):
    nums=[int(m[1]) for para in d.paragraphs if para.style.name=='Caption' and (m:=re.match(prefix+r'(\d+) ',para.text))]
    assert nums==list(range(1,len(nums)+1)),(prefix,nums)
supp_nums=[int(m[1]) for para in d.paragraphs if para.style.name=='Caption' and (m:=re.match(r'补充图S(\d+) ',para.text))]
assert supp_nums==list(range(1,9)),supp_nums
d.save(OUT)
assert sha(SRC)==before
audit={'document':str(OUT),'source_document':str(SRC),'source_sha256':before,'document_sha256':sha(OUT),
 'source_unchanged':True,'tables':len(d.tables),'images':len(d.inline_shapes),'new_api_calls':0,
 'sample':v['sample'],'thresholds':{'tp':.02,'tr':.4,'ta':.8},'visual_review':'pending',
 'removed_from_new_manuscript':['second val700 descriptions and results','test Ta=.90 sensitivity table',
     'historical 370-item and 11-class supplemental figures'],
 'kept':['same60 three-method figures','KG architecture and state validation','current threshold S2'],
 'updated_figures':['val route cost','test four-panel risk','conditional four-cell counts','val four-panel risk']}
(ART/'document_qa.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf8')
(ART/'revised_paragraphs.txt').write_text('\n'.join(f'{i} [{x.style.name}] {x.text}' for i,x in enumerate(d.paragraphs)),encoding='utf8')
print(json.dumps(audit,ensure_ascii=False,indent=2))
