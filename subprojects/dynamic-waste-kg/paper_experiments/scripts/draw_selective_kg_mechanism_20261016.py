"""Bilingual vector mechanism schematic; no synthetic experimental results.

The RGB examples illustrate observation before/after manual removal. The VLM
dual-image icon is a schematic, not an asserted prediction on that RGB example.
"""
from pathlib import Path
import json
import hashlib

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Circle, Rectangle
from matplotlib.font_manager import FontProperties
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
REPO = ROOT.parents[1]
OUT = ROOT / 'paper_experiments/figures/mechanism_20261016'
OUT.mkdir(parents=True, exist_ok=True)
BEFORE = REPO / 'subprojects/dynamic-waste-ui/public/data/kg-evidence/e4-003218-before.jpg'
AFTER = REPO / 'subprojects/dynamic-waste-ui/public/data/kg-evidence/e4-003218-after.jpg'
FONT = FontProperties(fname=r'C:\Windows\Fonts\msyh.ttc')
INK, MUTED, LINE = '#203449', '#5f7080', '#9fb0bf'
BLUE, PURPLE, GREEN, AMBER = '#eaf2f8', '#f0edf8', '#e8f4ef', '#fff2dd'
BLUE_D, PURPLE_D, GREEN_D, AMBER_D = '#376c95', '#76619e', '#337d6a', '#a16f2b'
plt.rcParams.update({'font.family': FONT.get_name(), 'svg.fonttype': 'none',
                     'pdf.fonttype': 42, 'axes.unicode_minus': False,
                     'mathtext.fontset': 'dejavusans'})

TEXT = {
 'zh': {
  'title':'选择性视觉复核与事件驱动知识更新机制',
  'a':'视觉感知', 'b':'三阈值路由', 'c':'独立语义复核', 'd':'Python裁决',
  'e':'三层知识图谱', 'f':'动作后的观测与更新',
  'rgb':'RGB场景示例', 'model':'YOLO11n-seg · C\n640 × 640',
  'outputs':'框 $B_i$ · 掩膜 $M_i$\n类别 $c_i^Y$ · 置信度 $p_i$',
  'high':'高置信：直接接受', 'mid':'中置信：调用VLM', 'low':'低置信：待复核',
  'discard':'$p_i$ < 0.02：不输出候选', 'direct':'直接接受', 'nocall':'不调用VLM',
  'reference':'10类视觉描述；不提供YOLO类别',
  'pair':'标记原图 + 扩边裁剪', 'vlm':'VLM · V3\nTop-1 + 证据',
  'audit':'证据用于追溯，不进行置信度融合',
  'accepted':'接受原YOLO类别\naccepted', 'review':'保留候选，待复核\nreview_required',
  'gate':'响应合法且\nVLM Top-1 = $c_i^Y$ ?', 'yes':'是', 'no':'其他情况',
  'write':'写入对象状态、原始几何与复核证据',
  'long':'长期类别知识', 'short':'短期场景记忆', 'event':'动作与观测事件',
  'category':'类别 × 10', 'prior':'处理先验',
  'priorfields':'风险 · 易碎性 · 抓取先验 · 默认处理策略',
  'statefields':'类别关系 · 掩膜引用\n识别状态 · 任务状态',
  'detection':'检测', 'verification':'复核', 'transition':'场景转移',
  'time':'scene_version / trace_id：状态与事件关联',
  'manual':'当前RGB演示：人工移除一个物体',
  'before':'动作前', 'after':'动作后',
  'compare':'前后目标对应 + 可见变化\n写入SceneTransitionEvent',
  'append':'追加', 'update':'更新当前场景，保留变化证据',
  'query':'可查询输出：对象及其状态  ·  类别处理约束  ·  观测与决策证据链',
  'note':'类别确认 ≠ 动作许可；本图展示RGB状态更新，真机执行为后续接入。',
 },
 'en': {
  'title':'Selective visual verification and event-driven knowledge updating',
  'a':'Perception', 'b':'Confidence routing', 'c':'Independent VLM', 'd':'Python decision',
  'e':'Three-layer knowledge graph', 'f':'Post-action observation',
  'rgb':'Example RGB scene', 'model':'YOLO11n-seg · C\n640 × 640',
  'outputs':'Box $B_i$ · mask $M_i$\nClass $c_i^Y$ · score $p_i$',
  'high':'High: direct acceptance', 'mid':'Medium: VLM review', 'low':'Low: review required',
  'discard':'$p_i$ < 0.02: no candidate', 'direct':'Direct acceptance', 'nocall':'No VLM call',
  'reference':'10-class reference; YOLO class withheld',
  'pair':'Marked scene + expanded crop', 'vlm':'VLM · V3\nTop-1 + evidence',
  'audit':'Evidence is logged; no score fusion',
  'accepted':'Keep YOLO class\naccepted', 'review':'Retain candidate\nreview_required',
  'gate':'Valid response and\nVLM Top-1 = $c_i^Y$ ?', 'yes':'Yes', 'no':'Otherwise',
  'write':'Write object states, original geometry and review evidence',
  'long':'Category knowledge', 'short':'Scene memory', 'event':'Action / observation log',
  'category':'10 classes', 'prior':'Handling priors',
  'priorfields':'Risk · fragility · graspability prior · handling policy',
  'statefields':'Class links · mask reference\nRecognition / task state',
  'detection':'Detection', 'verification':'Review', 'transition':'Transition',
  'time':'scene_version / trace_id link states and events',
  'manual':'RGB demonstration: manual single-object removal',
  'before':'Before', 'after':'After',
  'compare':'Target correspondence + visible change\nRecord SceneTransitionEvent',
  'append':'Log', 'update':'Update scene; retain change evidence',
  'query':'Queryable output: object states  ·  category handling constraints  ·  observation / decision provenance',
  'note':'Class acceptance is distinct from action permission. Robot execution is a subsequent extension.',
 }
}


def draw(lang):
    t = TEXT[lang]
    fig = plt.figure(figsize=(183/25.4, 184/25.4), facecolor='white')
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set(xlim=(0,183), ylim=(184,0), aspect='equal')
    ax.axis('off')
    texts = []

    def txt(x,y,s,fs=7,weight='normal',color=INK,ha='center',va='center'):
        item = ax.text(x,y,s,fontsize=fs,fontweight=weight,color=color,
                       ha=ha,va=va,linespacing=1.45,fontproperties=FONT,zorder=5)
        texts.append(item)
        return item

    def box(x,y,w,h,fill='white',edge=LINE,lw=.7,r=1.7,dash=False):
        p = FancyBboxPatch((x,y),w,h,boxstyle=f'round,pad=0,rounding_size={r}',
                          facecolor=fill,edgecolor=edge,linewidth=lw,
                          linestyle=(0,(3,2)) if dash else '-',zorder=1)
        ax.add_patch(p)
        return p

    def arrow(points,color=INK,lw=.8,dashed=False):
        if len(points)>2:
            ax.plot([p[0] for p in points[:-1]],[p[1] for p in points[:-1]],
                    color=color,lw=lw,linestyle='--' if dashed else '-',zorder=2)
        a,b=points[-2:]
        ax.add_patch(FancyArrowPatch(a,b,arrowstyle='-|>',mutation_scale=6.5,
                     color=color,lw=lw,shrinkA=0,shrinkB=0,
                     linestyle='--' if dashed else '-',zorder=2))

    def line(a,b,color=LINE,lw=.7,dash=False):
        ax.plot([a[0],b[0]],[a[1],b[1]],color=color,lw=lw,
                linestyle='--' if dash else '-',zorder=2)

    def panel(x,y,w,h,letter,title,fill='white',color=BLUE_D):
        box(x,y,w,h,fill,LINE,.7,2,dash=True)
        ax.add_patch(Circle((x+4,y+4.6),2.4,facecolor=color,edgecolor='none',zorder=4))
        txt(x+4,y+4.6,letter,6.7,'bold','white')
        txt(x+8,y+4.6,title,7.3,'bold',ha='left')

    def photograph(path,x,y,w):
        im=Image.open(path).convert('RGB')
        h=w*im.height/im.width
        ax.imshow(im,extent=(x,x+w,y+h,y),interpolation='lanczos',zorder=3)
        ax.add_patch(Rectangle((x,y),w,h,facecolor='none',edgecolor=LINE,lw=.6,zorder=4))
        return h

    def node(x,y,label,fill=BLUE,r=3.0,fs=5.8):
        ax.add_patch(Circle((x,y),r,facecolor=fill,edgecolor=LINE,lw=.6,zorder=3))
        txt(x,y,label,fs)

    txt(91.5,5.5,t['title'],10,'bold')
    panel(2,13,35,81,'a',t['a'],color=BLUE_D)
    panel(40,13,37,81,'b',t['b'],color=BLUE_D)
    panel(81,34,51,41,'c',t['c'],color=PURPLE_D)
    panel(137,13,44,81,'d',t['d'],color=GREEN_D)

    photograph(BEFORE,5,25,29)
    txt(19.5,50,t['rgb'],6.5,color=MUTED)
    arrow([(19.5,53),(19.5,57)])
    box(5.5,58,28,12,BLUE,BLUE_D)
    txt(19.5,64,t['model'],7)
    arrow([(19.5,70),(19.5,75)])
    box(5.5,76,28,13,BLUE)
    txt(19.5,82.5,t['outputs'],6.9)
    arrow([(33.5,82.5),(35.2,82.5),(35.2,57),(40,57)],BLUE_D)

    for y,formula,body,fill,col in [
        (23,r'$p_i \geq T_a = 0.80$',t['high'],GREEN,GREEN_D),
        (47,r'$0.40 \leq p_i < 0.80$',t['mid'],PURPLE,PURPLE_D),
        (76,r'$0.02 \leq p_i < 0.40$',t['low'],AMBER,AMBER_D),
    ]:
        box(42,y,33,11,fill,col)
        txt(58.5,y+3.2,formula,6.6)
        txt(58.5,y+7.6,body,6.4)
    txt(58.5,40,r'$T_r=0.40\quad T_p=0.02$',6.3,color=MUTED)
    txt(58.5,91,t['discard'],6.1,color=MUTED)

    arrow([(75,28.5),(142,28.5)],GREEN_D)
    txt(106.5,25,t['direct'],6.5,color=GREEN_D)
    arrow([(75,52.5),(84,52.5)],PURPLE_D)
    arrow([(75,81.5),(142,81.5)],AMBER_D)
    txt(106.5,79,t['nocall'],6.5,color=AMBER_D)

    txt(106.5,45,t['reference'],6.2)
    # A vector input icon explains targeting, not an experimental prediction.
    box(84.5,50,14,10,'#f4f6f8',LINE,.6,.7)
    for px,py,w,h in [(86,52,3,3),(91,51,4,2.5),(90,55,4,3)]:
        ax.add_patch(Rectangle((px,py),w,h,facecolor='#c5ccd1',edgecolor='none',zorder=3))
    ax.add_patch(Rectangle((89.7,54.7),4.6,3.6,fill=False,edgecolor='#c0448a',lw=1,zorder=4))
    box(88.5,59.3,10,7.5,'#f4f6f8',LINE,.6,.7)
    ax.add_patch(Rectangle((90.8,61),5.4,4,facecolor='#c5ccd1',edgecolor='none',zorder=3))
    arrow([(98.5,55),(103,55)],PURPLE_D)
    box(103,50,25,13,PURPLE,PURPLE_D)
    txt(115.5,56.5,t['vlm'],6.7)
    txt(106.5,69,t['pair'],6.3)
    txt(106.5,72.6,t['audit'],5.8,color=MUTED)
    arrow([(128,55),(141,55)],PURPLE_D)

    box(142,23,34,11,GREEN,GREEN_D)
    txt(159,28.5,t['accepted'],6.6)
    box(141,47,36,16,'#f5f8f6',GREEN_D)
    txt(159,55,t['gate'],6.7)
    arrow([(159,47),(159,34)],GREEN_D)
    txt(162.2,40,t['yes'],6.2,color=GREEN_D,ha='left')
    box(142,76,34,11,AMBER,AMBER_D)
    txt(159,81.5,t['review'],6.5)
    arrow([(159,63),(159,76)],AMBER_D)
    txt(162.2,69.5,t['no'],6.1,color=AMBER_D,ha='left')

    # The record writer carries geometry without changing the YOLO mask/class.
    arrow([(159,94),(159,98),(57.5,98),(57.5,103)],BLUE_D)
    txt(97,96.5,t['write'],6.5,color=BLUE_D)

    panel(2,103,111,65,'e',t['e'],color=BLUE_D)
    panel(118,103,63,65,'f',t['f'],color=PURPLE_D)
    box(6,113,103,15,GREEN,'#bed5ca',.5,1)
    box(6,131,103,15,BLUE,'#c2d3e1',.5,1)
    box(6,149,103,15,PURPLE,'#d3cbe1',.5,1)
    for y,key in [(118,'long'),(138,'short'),(155.5,'event')]:
        txt(9,y,t[key],6.3,'bold',ha='left')
    box(46,115,24,6,'white','#a9c7b8',.5,1)
    box(80,115,26,6,'white','#a9c7b8',.5,1)
    txt(58,118,t['category'],6.2)
    txt(93,118,t['prior'],6.2)
    arrow([(70,118),(80,118)],GREEN_D,.65)
    txt(76,124.5,t['priorfields'],5.8)
    # Scene/object adjacency is shown schematically; attributes remain explicit.
    line((47,138),(61,135.5)); line((47,138),(61,142))
    node(47,138,'S',r=3.1)
    node(62,135.5,'o1',r=2.7)
    node(62,142,'o2',r=2.7)
    arrow([(62,132.8),(62,128)],BLUE_D,.65)
    box(73,133,33,11,'white','#c2d3e1',.5,1)
    txt(89.5,138.5,t['statefields'],5.9)
    line((64.7,135.5),(73,135.5)); line((64.7,142),(73,142))
    for x,label in [(47,'d'),(68,'v'),(91,'s')]:
        node(x,154,label,PURPLE,r=2.4)
    line((49.4,154),(65.6,154)); line((70.4,154),(88.6,154))
    for x,key in [(47,'detection'),(68,'verification'),(91,'transition')]:
        txt(x,160,t[key],5.8)
    # These connectors express provenance, not mandatory chronological events.
    line((47,151.6),(47,146),PURPLE_D,.65,True)
    line((68,151.6),(68,146),PURPLE_D,.65,True)
    txt(57.5,166,t['time'],5.8,color=MUTED)

    txt(149.5,113,t['manual'],6.1,color=MUTED)
    photograph(BEFORE,122,117,25)
    photograph(AFTER,152,117,25)
    arrow([(147.7,126.3),(151.3,126.3)],PURPLE_D)
    txt(134.5,139,t['before'],6.3)
    txt(164.5,139,t['after'],6.3)
    arrow([(164.5,141),(164.5,145)],PURPLE_D)
    box(123,145,53,12,PURPLE,PURPLE_D)
    txt(149.5,151,t['compare'],6.1)
    arrow([(123,154),(109,154)],PURPLE_D)
    txt(115.5,150.8,t['append'],5.7,color=PURPLE_D)
    txt(149.5,163,t['update'],6.1,color=MUTED)

    box(2,172,179,6.5,'#f4f7fa','#d7e0e8',.5,1)
    txt(91.5,175.3,t['query'],6.7)
    txt(91.5,182,t['note'],6,color=MUTED)

    # Canvas-bound audit before export. A visual review is still required.
    fig.canvas.draw()
    renderer=fig.canvas.get_renderer()
    outside=[]
    for item in texts:
        bb=item.get_window_extent(renderer)
        if bb.x0 < -1 or bb.y0 < -1 or bb.x1 > fig.bbox.width+1 or bb.y1 > fig.bbox.height+1:
            outside.append(item.get_text())
    if outside:
        raise ValueError(f'Text outside canvas: {outside}')
    stem=OUT/f'mechanism_{lang}'
    for ext in ('svg','pdf','png'):
        fig.savefig(stem.with_suffix('.'+ext),dpi=600,facecolor='white')
    fig.savefig(stem.with_suffix('.tiff'),dpi=600,facecolor='white',
                pil_kwargs={'compression':'tiff_lzw'})
    fig.savefig(OUT/f'mechanism_{lang}_preview.png',dpi=230,facecolor='white')
    plt.close(fig)
    return {'language':lang,'canvas_mm':[183,184],'outside_canvas':outside}


if __name__ == '__main__':
    contract = {
        'claim':'Confidence routing limits VLM calls; independent Top-1 agreement confirms existing YOLO hypotheses, while KG stores state and evidence for subsequent observation updates.',
        'archetype':'schematic-led composite', 'backend':'Python / matplotlib',
        'dimensions_mm':[183,184], 'raster_dpi':600,
        'formats':['SVG with editable text','PDF TrueType','PNG','LZW TIFF'],
        'statistics':'No quantitative result is represented in this schematic.',
        'panel_map':{'a':'RGB and fixed YOLO C','b':'Frozen routing thresholds',
                     'c':'V3 independent dual-image classification','d':'Confirmation-only decision',
                     'e':'Category, scene and event records','f':'RGB manual-removal state update'},
        'image_integrity':'Full RGB images are placed at original aspect ratio. Dual-image symbol is an illustrative vector icon. No experimental masks or predictions were synthesized.',
        'semantic_boundaries':['GT is offline only','No CLIP, GraphRAG or vector retrieval',
            'No VLM relabeling or mask repair','No additional online mask-quality threshold',
            'Category description is a fixed prompt reference, not dynamic KG retrieval',
            'Manual RGB removal demonstration is not live robot validation'],
        'image_sources':[{'path':str(p.relative_to(REPO)), 'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in (BEFORE,AFTER)],
        'qa':[draw(lang) for lang in ('zh','en')],
    }
    (OUT/'figure_contract.json').write_text(json.dumps(contract,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'output':str(OUT),'qa':contract['qa']},ensure_ascii=False))
