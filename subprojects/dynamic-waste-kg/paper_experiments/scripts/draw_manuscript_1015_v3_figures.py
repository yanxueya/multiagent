"""Python vector schematics and a V1 count-based confirmation figure.

Figures distinguish observable routing, offline GT evaluation and KG updates.
No artificial images, predictions or VLM outputs are generated.
"""
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from matplotlib.font_manager import FontProperties

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'artifacts/manuscript_revision_20261015/figures';OUT.mkdir(parents=True,exist_ok=True)
font=FontProperties(fname=r'C:\Windows\Fonts\msyh.ttc')
plt.rcParams.update({'font.family':font.get_name(),'svg.fonttype':'none','pdf.fonttype':42,'axes.unicode_minus':False})
INK='#243746';BLUE='#dceaf2';GREEN='#e1eee7';ORANGE='#f4e7d5';PURPLE='#e8e4f1'
def label(ax,x,y,text,size=12,weight='normal',ha='center'):
    ax.text(x,y,text,ha=ha,va='center',fontsize=size,fontproperties=font,fontweight=weight,color=INK)
def box(ax,x,y,w,h,title,body,fill=BLUE):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=0.008,rounding_size=0.012',facecolor=fill,edgecolor='#8ca3b3',linewidth=1))
    label(ax,x+w/2,y+h*.76,title,12,'bold');label(ax,x+w/2,y+h*.35,body,10)
def arrow(ax,a,b,style='-'):
    ax.add_patch(FancyArrowPatch(a,b,arrowstyle='-|>',mutation_scale=13,linewidth=1.2,color=INK,linestyle=style))
def save(fig,name):
    for ext in ('png','svg','pdf'):fig.savefig(OUT/f'{name}.{ext}',dpi=300,bbox_inches='tight',facecolor='white')
    plt.close(fig)

fig,ax=plt.subplots(figsize=(13,7.5));ax.set(xlim=(0,1),ylim=(0,1));ax.axis('off')
label(ax,.5,.96,'选择性视觉确认与三层知识状态框架',18,'bold')
label(ax,.24,.87,'知识状态表示',14,'bold');label(ax,.74,.87,'感知与更新流程',14,'bold')
box(ax,.02,.64,.44,.17,'长期类别知识  WasteCategory × 10','风险 · 易碎性 · 抓取先验 · 默认处理策略',GREEN)
box(ax,.02,.40,.44,.17,'短期场景记忆  Scene / ObjectInstance','图像与掩膜引用 · 类别关系 · 识别及任务状态',BLUE)
box(ax,.02,.16,.44,.17,'追加式事件日志  Event','检测与复核证据 · 人工决定 · 场景转移',PURPLE)
arrow(ax,(.24,.64),(.24,.57));label(ax,.36,.605,'类别关系',9)
arrow(ax,(.24,.40),(.24,.33));label(ax,.36,.365,'证据追溯',9)
box(ax,.54,.65,.42,.16,'YOLO11n-seg 固定模型 C','输出边界框、掩膜、Top-1类别和置信度',BLUE)
box(ax,.54,.42,.42,.16,'三阈值路由与 V3 同类确认','0.02 / 0.40 / 0.80；VLM不改类、不改掩膜',GREEN)
box(ax,.54,.19,.42,.16,'Python 裁决并写入 KG','候选与确认分离；类别确认不等于动作许可',PURPLE)
arrow(ax,(.75,.65),(.75,.58));arrow(ax,(.75,.42),(.75,.35));arrow(ax,(.54,.27),(.46,.27))
ax.plot([.46,.495,.495],[.72,.72,.31],linestyle='--',linewidth=1.2,color=INK)
arrow(ax,(.495,.31),(.54,.31),'--')
ax.text(.488,.54,'读处理先验',rotation=90,ha='right',va='center',fontsize=9,fontproperties=font,color=INK)
label(ax,.5,.075,'真实证据：RGB人工单目标变化   |   软件回放：状态规则   |   深度与真机执行：预留接口',10)
save(fig,'framework_v3')

fig,ax=plt.subplots(figsize=(13,7));ax.set(xlim=(0,1),ylim=(0,1));ax.axis('off')
label(ax,.5,.94,'固定 C 的三阈值路由与目标级语义确认',18,'bold')
box(ax,.25,.72,.50,.12,'输入：YOLO实例候选','类别 cY、分数 C、框 B 与掩膜 M')
routes=[(.02,'C < 0.02','不输出',ORANGE),(.27,'0.02 ≤ C < 0.40','review_required',ORANGE),(.52,'0.40 ≤ C < 0.80','调用 VLM',PURPLE),(.77,'C ≥ 0.80','接受原YOLO类别',GREEN)]
for x,title,body,fill in routes:
    box(ax,x,.50,.21,.13,title,body,fill);arrow(ax,(.5,.72),(x+.105,.63))
box(ax,.43,.28,.40,.13,'V3 双图独立判断','标记原图 + 每侧扩边30%的裁剪图\n提供10类描述，不提供YOLO类别或GT',PURPLE)
arrow(ax,(.625,.50),(.625,.41))
box(ax,.21,.06,.35,.13,'响应合法且Top-1 = YOLO类别','确认原类别与掩膜；不使用文本评分',GREEN)
box(ax,.61,.06,.35,.13,'Top-1不一致 / unknown / 失败','review_required；保留原候选和证据',ORANGE)
arrow(ax,(.625,.28),(.385,.19));arrow(ax,(.625,.28),(.785,.19))
label(ax,.5,.225,'GT匹配只用于离线评价，不是在线调用条件',10)
save(fig,'routing_v3')

