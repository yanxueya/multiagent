"""Assemble a source-preserving manuscript-figure archive. No inference or API calls."""
from pathlib import Path
import ast,csv,hashlib,json,shutil,sys

ROOT=Path(__file__).resolve().parents[1]
PACKAGES=ROOT.parent
PROJECT=PACKAGES.parent.parent
LEGACY=Path('C:/Users/12279/Documents/literature review/aei_figures_20261030')
MODULES=ROOT/'modules';MODULES.mkdir(exist_ok=True)
COPIED=[]

def copy(src,dst):
    dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
    COPIED.append({'source':str(src),'destination':str(dst.relative_to(ROOT)),
                   'source_sha256':hashlib.sha256(src.read_bytes()).hexdigest()})
def tree(src,dst):
    for p in src.rglob('*'):
        if p.is_file() and not any(x in p.parts for x in ['__pycache__','mplconfig','python_deps']):
            if p.suffix.lower() in {'.py','.json','.csv','.md','.txt','.png','.jpg','.jpeg','.svg','.pdf','.tiff'}:
                copy(p,dst/p.relative_to(src))
def write(p,text):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text,encoding='utf-8')

modules=[
 ('01_framework','reference_layout_svg_20261103',['build_figures.py'],'最新参考构图：总体框架、YOLO机制'),
 ('02_thresholds','F4_comparison_design_20261103',['draw_figures.py'],'三阈值开发、组合比较与计数解释'),
 ('03_quantitative','AEI_results_20261030',['scripts/draw_figures.py'],'ABC、测试风险、同图对比、归因和资源；部分版式已被后续版本替代'),
 ('04_selected','selected_figures_20261103',['draw_figures.py','draw_kg_history_compact.py'],'最新历史节点、双轴阈值、同图对比、API资源'),
 ('05_color_masks','color_mask_comparison_20261102',['draw_color_masks.py'],'I026、I045真实几何与三方法彩色对照'),
 ('06_execution_contract','mechanism_svg_20261103',[],'事件驱动执行扩展；图1/2为旧版式，图3为已校核扩展图'),
 ('07_manuscript_support',None,['make_figures.py'],'原稿支持图：221项风险、RGB案例、界面及状态序列'),
 ('08_risk_retention',None,['draw_risk_retention.py'],'同一批val开发与冻结Test400四联风险图'),
]
for ident,src,scripts,desc in modules:
    if src:tree(PACKAGES/src,MODULES/ident)

# Execute only the audited event diagram, not its now superseded Figure 1 and 2.
contract=MODULES/'06_execution_contract'
p=contract/'draw_mechanisms.py';code=p.read_text(encoding='utf-8')
code=code[:code.index("if __name__=='__main__':")]
code+='\nif __name__ == "__main__":\n    event_flow()\n'
write(p,code)
modules[5][2].append('draw_mechanisms.py')
write(contract/'PORTABILITY_NOTE.md','归档副本仅移除绘图脚本末尾依赖项目运行库的审计入口，默认只生成已校核图3；图件内容未改。原 source_audit.json 保留了当时的代码摘要与阈值检查。\n')

support=MODULES/'07_manuscript_support'
tree(LEGACY/'data',support/'data')
tree(LEGACY/'figures',support/'figures')
copy(LEGACY/'make_figures.py',support/'make_figures.py')
support_code=(support/'make_figures.py').read_text(encoding='utf-8')
support_code=support_code.replace("labels=['a  正确接受','b  错误暂缓','c  正确暂缓','d  错误接受']", "decision_labels={(True,True):'正确接受',(True,False):'错误暂缓',(False,True):'错误接受',(False,False):'正确暂缓'}\nlabels=[f\"{chr(97+k)}  {decision_labels[(bool(r['correct']),bool(r['accepted']))]}\" for k,r in enumerate(cases)]")
write(support/'make_figures.py',support_code)
for name in ['image10.png','image12.png']:copy(LEGACY/'original_media'/name,support/'original_media'/name)
for name in ['requirements.txt','figure_contract.md']:copy(LEGACY/name,support/name)
write(support/'STATUS.md','这些是原稿的支持图与可复现素材，不全部代表最新版式。状态序列与界面图作为附录/历史资料保留；不作为新增真机或新性能证据。make_figures.py 无需下载依赖，缺省使用当前解释器已安装库；python_deps 路径未打包且非必需。\n')

risk=MODULES/'08_risk_retention';risk.mkdir(exist_ok=True)
copy(PROJECT/'artifacts/single_val_manuscript_20261019/analysis.json',risk/'data/val700_analysis.json')
copy(PROJECT/'artifacts/ta80_revision_20261019/test400.json',risk/'data/test400.json')
for name in ['val700_candidates.csv','test_risk_coverage_curves.csv','val_risk_coverage_curves.csv']:
    copy(PROJECT/'artifacts/single_val_manuscript_20261019'/name,risk/'data'/name)
src=PROJECT/'paper_experiments/scripts/plot_single_val_manuscript_20261019.py'
copy(src,risk/'original_plot_source.py')
code=src.read_text(encoding='utf-8').replace('from analyze_whole_target_ablation_20261016 import matched_retention','from metric_helpers import matched_retention')
start=code.index('ROOT=Path(__file__)');end=code.index('plt.rcParams.update')
code=code[:start]+"OUT=Path(__file__).resolve().parent\nFIG=OUT/'figures'; FIG.mkdir(exist_ok=True)\nval=json.loads((OUT/'data/val700_analysis.json').read_text(encoding='utf8'))\ntest=json.loads((OUT/'data/test400.json').read_text(encoding='utf8'))\n"+code[end:]
write(risk/'draw_risk_retention.py',code)
helpers=[]
for file,name in [('wastekg/paper/whole_target_ablation.py','selective_counts'),
                 ('paper_experiments/scripts/analyze_whole_target_ablation_20261016.py','matched_retention')]:
    source=(PROJECT/file).read_text(encoding='utf-8');parsed=ast.parse(source)
    node=next(n for n in parsed.body if isinstance(n,ast.FunctionDef) and n.name==name)
    helpers.append(ast.get_source_segment(source,node))
write(risk/'metric_helpers.py','"""Original arithmetic helpers, isolated from inference/API modules."""\n\n'+'\n\n'.join(helpers)+'\n')
write(risk/'PORTABILITY_NOTE.md','从原绘图程序保留全部计算与排序规则，只替换文件入口为包内相对路径，并抽取两个纯计数函数，取消对项目模型/API模块的导入。没有改阈值、正误标签或接受结果。val700与Test400分别画图，不使用已淘汰的D_check第二批700项。\n')

# Retain the requested earlier threshold view as an alternative, not the default.
tree(PACKAGES/'F4_clean_public_20261102',ROOT/'alternatives/public_threshold_old_layout')

jobs=[{'id':i,'scripts':ss,'description':d} for i,s,ss,d in modules]
write(ROOT/'modules.json',json.dumps(jobs,ensure_ascii=False,indent=2))
write(ROOT/'source_copy_manifest.json',json.dumps(COPIED,ensure_ascii=False,indent=2))

# Readable paths to the latest figure versions; IDs here are archive IDs, not manuscript renumbering.
catalog=[
('P01','总体框架','图1','最新构图','01_framework','figures/01_选择性复核与知识图谱_原构图_zh','build_figures.py','assets/before.jpg; assets/after.jpg','机制示意，无定量性能分母'),
('P02','YOLO候选与三阈值路由','图2','最新构图','01_framework','figures/02_YOLO机制与三阈值_原构图','build_figures.py','assets/before.jpg','冻结阈值0.02/0.40/0.80；特征和掩膜原型为示意'),
('P03','知识状态演化与历史节点','图3','最新小历史框','04_selected','figures/01c_KG历史节点缩小版','draw_kg_history_compact.py','data/graph_replay.json','示意回放；非新增物理执行实验'),
('P04','三阈值开发依据四联图','图4及阈值小节','当前推荐','02_thresholds','A_三阈值依据四联图','draw_figures.py','public_source.csv; calibration.json; plot_data.csv','Tp公开val GT20608；语义开发700/定位有效408'),
('P04b','组合阈值精度覆盖','图4d放大/备选','备选','02_thresholds','B_组合阈值精度覆盖图','draw_figures.py','calibration.json; plot_data.csv','269/282正确接受；覆盖282/408'),
('P04c','复核下界计数与调用','阈值补充图','补充','02_thresholds','C_复核下界计数与调用对照','draw_figures.py','calibration.json; plot_data.csv','条件确认分母与700项调用分母分开'),
('P04d','双轴阈值与路由条','阈值备选图','备选','04_selected','figures/02_阈值双轴与路由','draw_figures.py','data/public_source.csv; data/calibration.json','灰线是数量，不是第二种准确率'),
('P05','Test400风险覆盖与同正确保留','图5','对应当前文内四联风险图','08_risk_retention','figures/test_risk_coverage','draw_risk_retention.py','data/test400.json','400/定位有效237；接受194；正确122'),
('P05v','Val400复核分支风险覆盖','补充','开发结果','08_risk_retention','figures/val_risk_coverage','draw_risk_retention.py','data/val700_analysis.json','原700开发面板的400复核项；非独立test'),
('P06','同图221候选风险覆盖','图6','当前口径','07_manuscript_support','figures/figD1_same60_risk','make_figures.py','data/same60_candidates.csv','221/定位有效135；固定Mask配对'),
('P07','同60图五方案精度与错误构成','整图定量对比','最新增强版式','04_selected','figures/03_整图精度与错误构成','draw_figures.py','data/aggregate_values.json','60图/GT1052；最终输出Box匹配'),
('P08','I026三方法彩色掩膜及局部放大','图8/三方法案例','最新彩色版','05_color_masks','I026_三方法_彩色掩膜与局部放大','draw_color_masks.py','source_records.json; I026_original.png; I026_candidate_audit.csv','既有60图中的机制案例；不独立；不自动改类'),
('P08b','I045三方法彩色掩膜及局部放大','三方法案例备选','备选','05_color_masks','I045_三方法_彩色掩膜与局部放大','draw_color_masks.py','source_records.json; I045_original.png; I045_candidate_audit.csv','冻结真实几何及类别输出'),
('P08c','两场景三方法彩色总览','三方法总览备选','备选','05_color_masks','两场景三方法_彩色掩膜总览','draw_color_masks.py','source_records.json; I026_original.png; I045_original.png','两图来自同一60图实验'),
('P09','同60图API耗时与Token','图9','最新三面板','04_selected','figures/04_API耗时与Token','draw_figures.py','data/api_per_image.csv; data/api_requests.csv','60整图请求/221目标请求；1项usage缺失；非端到端延时'),
('P10','人工移除前后RGB与事件','图10','原稿支持版','07_manuscript_support','figures/fig10_RGB','make_figures.py','original_media/image10.png','真实RGB案例；原图合成中的子图裁出；人工移除非真机'),
('P11','ABC两域Mask mAP50–95','YOLO训练测试结果','补充结果图','03_quantitative','figures/F3_frontend','scripts/draw_figures.py','data/aggregate_values.json','公开test838图；实验室test36图；单次训练结果'),
('P12','固定候选去向与复核矩阵','VLM作用归因','补充结果图','03_quantitative','figures/F7_fixed_candidate_flow','scripts/draw_figures.py','data/aggregate_values.json','1566固定候选/221复核；Mask口径，非最终Box'),
('P13','事件驱动状态与执行扩展','知识图谱扩展','已校核图3','06_execution_contract','figures/03_事件驱动知识状态与执行扩展','draw_mechanisms.py','source_audit.json','虚线为后续机器人执行扩展；非真机结果'),
('P14','KG应用界面','附录/界面','真实截图归档','07_manuscript_support','figures/figB1_interface','make_figures.py','original_media/image12.png','仅重新排版真实截图；不能重建截图内前端控件'),
('P15','连续状态序列','附录或历史','可简写/不推荐主文强化','07_manuscript_support','figures/fig11_states','make_figures.py','data/knowledge_sequences.json','软件受控序列；不与人工移除或真机实验混合'),
('P16','代表性目标复核输入','补充案例','原稿支持','07_manuscript_support','figures/fig07_cases','make_figures.py','data/representative_cases.json; data/*_full.jpg; data/*_crop.jpg','真实既有双图输入；非新取样'),
]
records=[]
for ident,title,location,status,mod,stem,script,data,boundary in catalog:
    records.append(dict(id=ident,title=title,manuscript_location=location,status=status,
        figure_stem=f'modules/{mod}/{stem}',script=f'modules/{mod}/{script}',data_folder=f'modules/{mod}',data_files=data,boundary=boundary))
write(ROOT/'figure_catalog.json',json.dumps(records,ensure_ascii=False,indent=2))
with (ROOT/'figure_catalog.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=records[0]);w.writeheader();w.writerows(records)

# All 24 embedded images remain available even when no editable source is found.
mapping={
 'image1.png':('P01','原稿旧符号；使用最新原构图'),
 'image2.png':('P01/P13','旧知识图谱/机器人流程参考，非当前实证'),
 'image3.jpeg':('P02','原参考机制图；替换为可编辑最新版'),
 'image4.png':('P01','另一版总流程，保留参考'),
 'image5.png':('P01/P02','旧阈值0.05/0.30/0.85且有类别例外，不作为当前依据'),
 'image6.png':('P03','原省略历史节点版本；最新小历史框保留节点'),
 'image7.png':('P03/P13','旧三层字段示意含历史类别，需单独语义审核，不标最终'),
 'image8.png':('P13','旧状态/字段命名不一致，使用校核扩展版'),
 'image9.png':('P04/P04c','早期阈值分支计数说明；当前数据对应包已保存'),
 'image10.png':('P04','早期四联阈值图，当前组合图优先'),
 'image11.png':('P04','旧版式公开阈值图，alternative内保留程序'),
 'image12.png':('P04d','历史Tp0.10/Tr0.20图，不作为当前阈值依据'),
 'image13.png':('P05','另一风险版式，定量包F5保留'),
 'image14.png':('P05','四联风险图，对应test400缓存'),
 'image15.png':('P07','同60图五方案定量比较'),
 'image16.png':('P06','221候选风险图'),
 'image17.png':('P12','1566候选去向与221复核矩阵'),
 'image18.png':('P08','I026原案例；可改用彩色版'),
 'image19.png':('P09','资源均值旧版式，分布图优先'),
 'image20.png':('P09','旧四面板资源图混入700开发请求数，当前三面板版优先'),
 'image21.png':('P10','真实RGB及事件案例'),
 'image22.png':('P15','软件状态序列，可保留附录'),
 'image23.png':('P14','实际UI截图，仅位图源'),
 'image24.png':('P02','另一个YOLO机制参考版，最新原构图优先'),
}
inv=json.loads((ROOT/'manuscript_snapshot/inventory.json').read_text(encoding='utf-8'))
maprows=[]
for m in inv['media']:
    dest,note=mapping.get(m['file'],('未映射','需要人工确认'))
    maprows.append({'embedded_file':m['file'],'catalog_id':dest,'note':note,
                    'sha256':m['sha256'],'paragraphs':';'.join(str(u['paragraph']) for u in m['uses'])})
with (ROOT/'manuscript_figure_mapping.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=maprows[0]);w.writeheader();w.writerows(maprows)

print(json.dumps({'modules':len(modules),'catalog_entries':len(records),'embedded_images':len(inv['media']),
                   'copied_files':len(COPIED)},ensure_ascii=True))
