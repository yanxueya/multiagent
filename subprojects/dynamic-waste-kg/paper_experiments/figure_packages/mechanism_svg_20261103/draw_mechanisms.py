"""Editable, source-audited mechanism diagrams. Run from the project Python environment."""
from pathlib import Path
import json
import hashlib
import sys
import xml.etree.ElementTree as ET
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Circle

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'figures'
OUT.mkdir(exist_ok=True)
plt.rcParams.update({'font.family': ['Microsoft YaHei', 'DejaVu Sans'], 'svg.fonttype': 'none',
                     'pdf.fonttype': 42, 'font.size': 11, 'axes.unicode_minus': False})
INK='#20354A'; BLUE='#3479AE'; GREEN='#28846D'; PURPLE='#8065A4'; AMBER='#BD8735'
PALE='#EDF5FA'; MINT='#ECF6F1'; LILAC='#F2EEF8'; SAND='#FFF5E4'; GRAY='#6D7E8E'
QA=[]

def canvas(title, subtitle, h=10):
    fig,ax=plt.subplots(figsize=(16,h)); fig.subplots_adjust(0.015,0.025,0.985,0.98)
    ax.set(xlim=(0,100),ylim=(0,100)); ax.axis('off')
    txt(ax,50,97.5,title,21,bold=True)
    txt(ax,50,93.5,subtitle,10.5,color=GRAY)
    return fig,ax

def txt(ax,x,y,s,size=11,color=INK,bold=False,ha='center'):
    return ax.text(x,y,s,fontsize=size,color=color,ha=ha,va='center',
                   fontweight='bold' if bold else 'normal',linespacing=1.5)

def box(ax,x,y,w,h,s='',fc='white',ec=BLUE,size=11,dash=False,bold=False):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=0.02,rounding_size=0.8',
                 linewidth=1.1,edgecolor=ec,facecolor=fc,linestyle=(0,(4,3)) if dash else '-'))
    if s: txt(ax,x+w/2,y+h/2,s,size,bold=bold)

def arr(ax,a,b,color=GRAY,dash=False,rad=0):
    ax.add_patch(FancyArrowPatch(a,b,arrowstyle='-|>',mutation_scale=12,color=color,
                  linewidth=1.2,linestyle=(0,(4,3)) if dash else '-',
                  connectionstyle=f'arc3,rad={rad}'))

def panel(ax,x,y,w,h,label,color=BLUE,fc='white',dash=False):
    box(ax,x,y,w,h,fc=fc,ec=color,dash=dash)
    txt(ax,x+1.5,y+h-2.5,label,12,color,bold=True,ha='left')

def save(fig,name):
    for ext in ['svg','pdf','png']:
        fig.savefig(OUT/f'{name}.{ext}',dpi=220,facecolor='white')
    fig.canvas.draw()
    renderer=fig.canvas.get_renderer()
    outside=[]
    for ax in fig.axes:
        for t in ax.texts:
            bb=t.get_window_extent(renderer)
            if bb.x0<0 or bb.y0<0 or bb.x1>fig.bbox.width or bb.y1>fig.bbox.height: outside.append(t.get_text())
    tree=ET.parse(OUT/f'{name}.svg'); ns={'s':'http://www.w3.org/2000/svg'}
    QA.append({'figure':name,'editable_text_elements':len(tree.findall('.//s:text',ns)),
               'embedded_raster_images':len(tree.findall('.//s:image',ns)), 'text_outside_canvas':outside})
    plt.close(fig)

def framework():
    fig,ax=canvas('选择性视觉复核与事件驱动知识状态框架',
        '视觉前端提出候选；VLM 同类确认；Python 执行采用规则；知识图谱保存当前状态与历史依据',11)
    panel(ax,1,53,23,37,'a  候选生成',BLUE,PALE)
    box(ax,4,76,17,7,'场景 RGB 图像\nScene t',size=12)
    arr(ax,(12.5,76),(12.5,72))
    box(ax,4,64,17,8,'固定模型 C\nYOLO11n-seg · 640 × 640',fc='white',size=11)
    arr(ax,(12.5,64),(12.5,61))
    txt(ax,12.5,57.5,'候选 Dᵢ = (Bᵢ, Mᵢ, cᵢ, Cᵢ)\n框 · 掩膜 · 类别 · 置信度',10.5)
    panel(ax,26,53,25,37,'b  三阈值路由',BLUE)
    box(ax,28,77,21,7,'Cᵢ ≥ 0.80\n直接接受 YOLO 类别',MINT,GREEN)
    box(ax,28,68,21,7,'0.40 ≤ Cᵢ < 0.80\n调用目标级 VLM 复核',LILAC,PURPLE)
    box(ax,28,59,21,7,'0.02 ≤ Cᵢ < 0.40\nreview_required；不调用 VLM',SAND,AMBER,10)
    txt(ax,38.5,55.5,'Cᵢ < 0.02：不进入候选集合',9.5,color=GRAY)
    arr(ax,(21,68),(26,71.5))
    panel(ax,54,53,45,37,'c  独立语义判断与确定性采用',PURPLE)
    box(ax,56,73,19,9,'标记定位的完整图像\n＋适当扩展的目标裁剪',LILAC,PURPLE)
    box(ax,79,73,18,9,'VLM：Top-1 / Top-2\n＋支持 / 反对证据',LILAC,PURPLE)
    arr(ax,(75,77.5),(79,77.5),PURPLE)
    txt(ax,76.5,84.5,'不输入 YOLO 预测类别与置信度',10,color=PURPLE)
    box(ax,56,57,19,9,'有效响应且 Top-1 = cᵢ\n→ accepted',MINT,GREEN)
    box(ax,79,57,18,9,'不同类 / 无效 / 调用失败\n→ review_required',SAND,AMBER,10)
    arr(ax,(88,73),(65.5,66),PURPLE); arr(ax,(88,73),(88,66),PURPLE)
    arr(ax,(49,71.5),(56,77.5),PURPLE)
    panel(ax,1,8,60,40,'d  三层知识图谱：事实、当前状态与证据分开保存',GREEN)
    box(ax,3,35,56,7,'长期知识  ｜  10 类 WasteCategory · 风险与抓取先验 · 默认处置策略',MINT,GREEN,10.5)
    box(ax,3,24,56,8,'短期场景  ｜  Scene — CONTAINS → ObjectInstance\n当前类别关系 · recognition_status · current_handling_policy · task_status',PALE,BLUE,10)
    box(ax,3,13,56,8,'事件证据  ｜  DetectionEvent · VLMReviewEvent · HumanReviewEvent\nSceneTransitionEvent：前后场景、目标、变化依据',LILAC,PURPLE,10.5)
    arr(ax,(31,35),(31,32),GREEN); arr(ax,(31,24),(31,21),GREEN)
    arr(ax,(76.5,53),(48,48),GREEN)
    arr(ax,(38.5,53),(38.5,48),GREEN)
    txt(ax,64,48.9,'写入状态与来源',9.5,color=GREEN)
    panel(ax,64,8,35,40,'e  单物体移除后的状态更新',GREEN)
    box(ax,66,34,13,7,'Scene t\n动作前 RGB',PALE,BLUE)
    box(ax,84,34,13,7,'Scene t+1\n动作后 RGB',PALE,BLUE)
    arr(ax,(79,37.5),(84,37.5),GREEN)
    txt(ax,81.5,43,'人工移除指定目标；人工对应与变化参考',9.5)
    box(ax,67,17,29,10,'SceneTransitionEvent\nremoved → task_status = completed\n保留原场景、检测及复核事件',MINT,GREEN,10.5)
    arr(ax,(90.5,34),(82,27),GREEN); arr(ax,(67,22),(61,22),GREEN)
    txt(ax,50,3.7,'类别确认不修改 YOLO 几何；语义复核不保证掩膜质量；当前实证为 RGB 与人工移除后的知识状态更新。',10,color=GRAY)
    save(fig,'01_视觉复核与三层知识图谱')

def detector():
    fig,ax=canvas('YOLO11-seg 候选生成与三阈值路由',
        '区分模型输出置信度 Cᵢ、推理过滤参数 conf，以及验证集确定的三个路由阈值',10)
    panel(ax,1,54,60,36,'a  网络输出与实例分割',BLUE,PALE)
    box(ax,3,69,10,10,'输入图像\n640 × 640',size=11)
    box(ax,17,69,13,10,'Backbone\n＋ Neck',fc='white')
    arr(ax,(13,74),(17,74))
    for y,s,col in [(80,'边界框分支 → Bᵢ',BLUE),(70,'类别分支 → sᵢₖ',AMBER),(60,'掩膜系数 aᵢ ＋ 原型 P',GREEN)]:
        box(ax,35,y,23,7,s,'white',col,11); arr(ax,(30,74),(35,y+3.5),col)
    txt(ax,31,56.8,'类别 cᵢ = arg maxₖ sᵢₖ；置信度 Cᵢ = maxₖ sᵢₖ',11)
    panel(ax,1,27,60,24,'b  推理后处理',BLUE)
    steps=[(3,11,'conf 过滤\n保留 Cᵢ ≥ conf'),(17,11,'NMS\n固定 IoU'),(31,11,'数量限制\n固定 max_det'),(45,13,'解码实例掩膜\n保留对应几何')]
    for x,w,s in steps: box(ax,x,36,w,8,s,PALE,BLUE,10)
    for a,b in [(14,17),(28,31),(42,45)]:arr(ax,(a,40),(b,40))
    txt(ax,31,30.5,'最终候选：Dᵢ = (Bᵢ, Mᵢ, cᵢ, Cᵢ)；boxes.conf 保存 Cᵢ',10.5)
    panel(ax,1,5,60,19,'c  候选下限的开发与部署',GREEN,MINT)
    txt(ax,31,15.8,'验证阶段：从更低 conf 的缓存扫描 Tₚ，统计候选数与定位召回损失。',10.5)
    txt(ax,31,11.3,'部署阶段：设置 predict(conf = Tₚ)；当前冻结 Tₚ = 0.02。',11,bold=True)
    txt(ax,31,7.3,'Tᵣ、Tₐ 控制复核与接受；不会重新生成候选的框或掩膜。',10)
    panel(ax,65,5,34,85,'d  按最终实例置信度 Cᵢ 路由',GREEN)
    txt(ax,82,81,'0 ≤ Tₚ < Tᵣ < Tₐ ≤ 1',14,bold=True)
    arr(ax,(70,17),(70,76),INK)
    regions=[(64,12,'Cᵢ ≥ Tₐ = 0.80\n直接接受 YOLO 类别',MINT,GREEN),
             (47,13,'Tᵣ = 0.40 ≤ Cᵢ < Tₐ\nVLM 目标复核\n同类确认后接受',LILAC,PURPLE),
             (31,12,'Tₚ = 0.02 ≤ Cᵢ < Tᵣ\nreview_required\n不调用 VLM',SAND,AMBER),
             (17,10,'Cᵢ < Tₚ\n不进入候选集合','#F2F4F6',GRAY)]
    for y,h,s,fc,ec in regions:box(ax,73,y,24,h,s,fc,ec,11)
    txt(ax,82,11,'位置为示意分区，纵向长度不代表区间比例。',9,color=GRAY)
    txt(ax,31,1.8,'Cᵢ 是类别置信分数，不是掩膜质量分数，也不是机器人动作成功概率。',10,color=GRAY)
    save(fig,'02_YOLO候选生成与阈值路由')

def event_flow():
    fig,ax=canvas('事件驱动知识状态更新与机器人执行扩展',
        '实线区域：当前视觉与知识状态主线；虚线区域：机器人软件接口与后续真机扩展',12)
    txt(ax,89.5,90.7,'按触发条件追加事件 / 更新关系',11,bold=True)
    rows=[
        (78,'1  观测与候选\n当前 RGB 场景',False),
        (66,'2  语义接受\nrecognition_status',False),
        (54,'3  操作许可\n处置策略',True),
        (42,'4  单步规划\n唯一下一步动作',True),
        (30,'5  执行前门控\n运行时检查',True),
        (18,'6  物理尝试\n执行反馈',True),
        (6,'7  新场景与\n可见变化确认',False)]
    for y,label,future in rows:
        box(ax,1,y,77,10,fc='#F7F9FC' if future else '#F0F7FA',ec=GRAY if future else BLUE,dash=future)
        box(ax,1,y,14,10,label,fc=GRAY if future else BLUE,ec=GRAY if future else BLUE,size=11)
        # White title lettering on the colored rail.
        ax.texts[-1].set_color('white'); ax.texts[-1].set_fontweight('bold')
        if y>6:arr(ax,(8,y),(8,y-2),GRAY,dash=future)
    # Observation.
    box(ax,17,80,16,6,'Scene t → YOLO\n候选类、框、掩膜',size=10.5)
    box(ax,37,80,18,6,'创建 / 更新实例\nCANDIDATE_OF',size=10.5)
    box(ax,59,80,17,6,'初次任务：pending\n识别状态由路由赋值',size=10)
    arr(ax,(33,83),(37,83)); arr(ax,(55,83),(59,83))
    # Recognition, no automatic relabel.
    box(ax,17,67.5,18,7,'Cᵢ ≥ 0.80：直接接受\n0.40 ≤ Cᵢ < 0.80：VLM',LILAC,PURPLE,9.8)
    box(ax,39,67.5,17,7,'高置信直接接受；或\n有效 Top-1 同类确认\n→ accepted',MINT,GREEN,9.6)
    box(ax,60,67.5,16,7,'分歧 / 失败 / 低置信\n→ review_required',SAND,AMBER,10)
    arr(ax,(35,71),(39,71),GREEN)
    txt(ax,46.5,66.8,'VLM 不改类别；unknown 由明确人工判断产生',8.5,color=GRAY)
    # Policy.
    box(ax,17,55.5,19,7,'查询 WasteCategory\ndefault_handling_policy',size=10)
    box(ax,40,55.5,36,7,'current_handling_policy\nauto_allowed / human_confirmation_required\n人工批准 → auto_allowed；禁止 → robot_forbidden',SAND,AMBER,9.5)
    arr(ax,(36,59),(40,59))
    # Plan.
    box(ax,17,43.5,19,7,'最新场景 + 硬资格过滤\n抓取需 accepted 且获准',size=10)
    box(ax,40,43.5,36,7,'PlanningEvent：只选一个下一步动作\n选中目标 → task_status = processing\n规划不增加 attempt_count',PALE,BLUE,10)
    arr(ax,(36,47),(40,47))
    # gates.
    box(ax,17,31.5,16,7,'场景与目标仍有效\n动作尚未执行',size=10)
    box(ax,37,31.5,16,7,'运动规划 / 碰撞\n执行器安全检查',size=10)
    box(ax,57,31.5,19,7,'通过 → 允许执行\n不通过 → 等待 / 重规划',SAND,AMBER,10)
    arr(ax,(33,35),(37,35));arr(ax,(53,35),(57,35))
    # Physical.
    box(ax,17,19.5,23,7,'仅真实物理尝试开始后\nExecutionEvent；attempt_count + 1',size=10)
    box(ax,44,19.5,32,7,'控制器 success → processing，等待新观测\n控制器 failure → failed\n控制器成功不等于目标已移除',SAND,AMBER,10)
    arr(ax,(40,23),(44,23))
    # Transition.
    box(ax,17,7.5,19,7,'Scene t+1 + 目标对应\n当前：人工移除与人工参考',MINT,GREEN,9.8)
    box(ax,40,7.5,36,7,'removed → completed；uncertain → processing\nstill_present：人工移除 → pending；机器人动作 → failed\n单纯“未检测到”不能据此填入 removed',MINT,GREEN,9.5)
    arr(ax,(36,11),(40,11),GREEN)
    events=[(78,'DetectionEvent\nIN_SCENE · DETECTED · PROPOSED\n新观测替代当前假设，历史保留'),
        (66,'VLMReviewEvent（实际调用时）\nREVIEWS · CHECKS_AGAINST\n接受时建立当前 CONFIRMED_AS'),
        (54,'HumanReviewEvent（人工决定时）\nREVIEWS\n更新 current_handling_policy'),
        (42,'PlanningEvent\nIN_SCENE · SELECTS\n记录目标与 planned_action'),
        (30,'门控由程序 / 执行服务检查\n不因“计划执行”增加尝试次数\n未通过门控则不发生物理尝试'),
        (18,'ExecutionEvent\nIN_SCENE · EXECUTES_ON\n按 action_id 防止重复记账'),
        (6,'SceneTransitionEvent\nFROM_SCENE · TO_SCENE · UPDATES\nScene — NEXT_SCENE → Scene')]
    for y,s in events:
        box(ax,80,y,19,10,s,LILAC if y!=30 else '#F7F9FC',PURPLE if y!=30 else GRAY,9.2,dash=30<=y<=54 or y==18)
        arr(ax,(78,y+5),(80,y+5),PURPLE)
    txt(ax,50,2.8,'当前演示路径：观测 → 类别接受 → 人工移除 → 新场景与状态更新。人工移除不生成 ExecutionEvent，也不增加 attempt_count。',10,color=GREEN,bold=True)
    save(fig,'03_事件驱动知识状态与执行扩展')

if __name__=='__main__':
    framework(); detector(); event_flow()
    (ROOT/'QA.json').write_text(json.dumps(QA,ensure_ascii=False,indent=2),encoding='utf-8')
    project=Path(__file__).resolve().parents[3]
    sys.path.insert(0,str(project))
    from wastekg.perception.pure_qwen_verifier import route, Thresholds, decide
    thresholds=Thresholds(.02,.40,.80)
    cases={.019:'discarded',.02:'review_required',.399:'review_required',.40:'vlm_review',.799:'vlm_review',.80:'accepted'}
    actual={str(c):route(c,thresholds) for c in cases}
    assert all(actual[str(c)]==expected for c,expected in cases.items())
    response={'top_1_class':'wood','top_2_class':'paperboard','evidence_for_top_1':[],'evidence_against_top_1':[]}
    assert decide('wood',.6,thresholds,response)['status']=='accepted'
    assert decide('metal',.6,thresholds,response)['status']=='review_required'
    assert decide('wood',.6,thresholds,None)['status']=='review_required'
    source_files=['wastekg/core/schema.py','wastekg/graph/store.py','wastekg/graph/constraints.py',
                  'wastekg/perception/pure_qwen_verifier.py','scripts/llm/run_pure_qwen_verifier.py']
    (ROOT/'source_audit.json').write_text(json.dumps({'routing_boundary_checks':actual,'decision_checks':'3 passed',
        'source_sha256':{p:hashlib.sha256((project/p).read_bytes()).hexdigest() for p in source_files}},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(QA,ensure_ascii=False,indent=2))
