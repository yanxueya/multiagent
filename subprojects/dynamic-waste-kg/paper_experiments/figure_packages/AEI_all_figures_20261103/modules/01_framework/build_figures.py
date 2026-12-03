"""Restore the supplied framework layout and redraw the detailed YOLO mechanism.

Python/matplotlib; all labels and diagram elements remain editable in SVG.
RGB photographs remain embedded bitmap assets. No predictions are synthesized.
"""
from pathlib import Path
import shutil
import hashlib
import json
import runpy
import xml.etree.ElementTree as ET
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Circle, Rectangle, Polygon
from PIL import Image

HERE=Path(__file__).resolve().parent
PROJECT=HERE.parents[2]
OUT=HERE/'figures'; OUT.mkdir(exist_ok=True)
ASSETS=HERE/'assets'; ASSETS.mkdir(exist_ok=True)
plt.rcParams.update({'font.family':['Microsoft YaHei','DejaVu Sans'],'svg.fonttype':'none',
                    'pdf.fonttype':42,'mathtext.fontset':'dejavusans','axes.unicode_minus':False})
NAVY='#163C5C'; BLUE='#2E80B5'; GREEN='#27846A'; PURPLE='#8068A3'; AMBER='#C18A33'
LIGHTBLUE='#EAF4FB'; LIGHTGREEN='#EAF6EF'; LIGHTPURPLE='#F1EDF8'; LIGHTAMBER='#FFF3DE'

def restore_framework():
    # A bundled derived source makes the original layout reproducible in this package.
    script=HERE/'draw_framework_reference.py'
    if not script.exists():
        source=PROJECT/'paper_experiments/scripts/draw_selective_kg_mechanism_20261016.py'
        code=source.read_text(encoding='utf-8')
        a=code.index('ROOT = Path(__file__)'); b=code.index('FONT = FontProperties')
        code=code[:a]+"ROOT = Path(__file__).resolve().parent\nREPO = ROOT\nOUT = ROOT / 'figures'\nOUT.mkdir(parents=True, exist_ok=True)\nBEFORE = ROOT / 'assets/before.jpg'\nAFTER = ROOT / 'assets/after.jpg'\n"+code[b:]
        code=code.replace('scene_version / trace_id：状态与事件关联','scene_id / instance_id / event_id：证据关联')
        code=code.replace('scene_version / trace_id link states and events','scene_id / instance_id / event_id link evidence')
        code=code.replace('p_i','C_i')
        code=code.replace("'vlm':'VLM · V3\\nTop-1 + 证据'","'vlm':'VLM · V3\\nTop-1/2 + 证据'")
        code=code.replace("'time':'scene_id / instance_id / event_id：证据关联'","'time':'scene_id / instance_id / event_id：证据关联'")
        # Preserve proportions, positions, routing and the real RGB photographs.
        code=code.replace("stem=OUT/f'mechanism_{lang}'","stem=OUT/f'01_选择性复核与知识图谱_原构图_{lang}'")
        code=code.replace("OUT/f'mechanism_{lang}_preview.png'","OUT/f'01_选择性复核与知识图谱_原构图_{lang}_preview.png'")
        script.write_text(code,encoding='utf-8')
        base=PROJECT.parent/'dynamic-waste-ui/public/data/kg-evidence'
        for name in ['before','after']:
            shutil.copy2(base/f'e4-003218-{name}.jpg',ASSETS/f'{name}.jpg')
    namespace=runpy.run_path(str(script))
    return namespace['draw']('zh')

def draw_detector():
    plt.rcParams['font.family']=['Microsoft YaHei','DejaVu Sans']
    fig=plt.figure(figsize=(12.6,9.0),facecolor='white')
    ax=fig.add_axes([.01,.015,.98,.97]); ax.set(xlim=(0,240),ylim=(170,0),aspect='equal');ax.axis('off')
    texts=[]
    def text(x,y,s,fs=9,color=NAVY,bold=False,ha='center'):
        item=ax.text(x,y,s,fontsize=fs,color=color,fontweight='bold' if bold else 'normal',
                     ha=ha,va='center',linespacing=1.4,zorder=7)
        texts.append(item);return item
    def rect(x,y,w,h,fill='white',edge=BLUE,lw=.8,rounding=1.3,dash=False):
        p=FancyBboxPatch((x,y),w,h,boxstyle=f'round,pad=0,rounding_size={rounding}',
          facecolor=fill,edgecolor=edge,linewidth=lw,linestyle=(0,(3,2)) if dash else '-',zorder=1)
        ax.add_patch(p);return p
    def line(points,color=BLUE,lw=1,dash=False):
        ax.plot(*zip(*points),color=color,lw=lw,ls='--' if dash else '-',zorder=3)
    def arrow(points,color=BLUE,lw=1,dash=False):
        if len(points)>2:line(points[:-1],color,lw,dash)
        ax.add_patch(FancyArrowPatch(points[-2],points[-1],arrowstyle='-|>',mutation_scale=9,
                  lw=lw,color=color,linestyle='--' if dash else '-',shrinkA=0,shrinkB=0,zorder=4))
    def section(x,y,w,h,n,title):
        rect(x,y,w,h,'white','#A9CCDF',.7,1.5)
        ax.add_patch(Circle((x+4,y+4),2.6,fc=BLUE,ec='none',zorder=4))
        text(x+4,y+4,n,9,'white',True);text(x+8,y+4,title,10,bold=True,ha='left')
    def info(y,s):
        rect(7,y,139,6,'#EFF3F6','#D8E1E8',.5,1)
        ax.add_patch(Circle((10,y+3),1.7,fc=BLUE,ec='none',zorder=4));text(10,y+3,'i',8,'white',True)
        text(14,y+3,s,7.8,ha='left')
    def heatmap(x,y,w=7,h=7):
        palette=['#233C95','#245CBA','#2196CA','#38B4B1','#8ACA6A','#ECDB4D']
        for layer in range(2,-1,-1):
            xx=x+layer*1.1; yy=y-layer*.9
            ax.add_patch(Rectangle((xx,yy),w,h,fc='white',ec='#B1C0D3',lw=.35,zorder=4))
            for i in range(5):
                for j in range(5):
                    k=max(0,5-abs(i-2)-abs(j-(1+layer%2)))
                    ax.add_patch(Rectangle((xx+i*w/5,yy+j*h/5),w/5,h/5,fc=palette[k],ec='none',zorder=5))
    text(120,5.5,'YOLO11-seg 候选生成与三阈值路由机制',21,bold=True)
    rect(2,13,149,154,LIGHTBLUE,BLUE,1.3,2)
    rect(154,13,84,154,LIGHTGREEN,GREEN,1.3,2)
    text(76.5,19,'YOLO11-seg 机制（候选生成）',14,bold=True)
    text(196,19,'三阈值路由与筛选标准',14,bold=True)
    section(5,26,143,61,'1','网络前向（Backbone + Neck + Head）')
    # Actual construction-waste image, replacing the unrelated street photograph.
    im=Image.open(ASSETS/'before.jpg').convert('RGB')
    ax.imshow(im,extent=(8,28,44+20*im.height/im.width,44),zorder=3,interpolation='lanczos')
    text(18,39,'输入图像 I',8.5,bold=True)
    arrow([(29,54),(33,54)])
    text(43.5,39,'Backbone + Neck\n多尺度特征提取',8.2,bold=True)
    # Feature pyramid, individual editable vector blocks.
    for x,y,w,h in [(34,64,20,4),(36,59,17,4),(39,54,13,4),(42,49,9,4)]:
        ax.add_patch(Rectangle((x,y),w,h,fc='#A9D6F6',ec='#68A5D0',lw=.55,zorder=3))
        ax.add_patch(Polygon([(x,y),(x+3,y-3),(x+w+3,y-3),(x+w,y)],fc='#D7EBFA',ec='#87B8D9',lw=.5,zorder=3))
        ax.add_patch(Polygon([(x+w,y),(x+w+3,y-3),(x+w+3,y+h-3),(x+w,y+h)],fc='#7EB8E3',ec='#87B8D9',lw=.5,zorder=3))
    rect(61,35,39,44,'white','#9DB9CF',.7,1,dash=True)
    text(80.5,38,'解耦预测分支',8.5,bold=True)
    branch=[(42,BLUE,LIGHTBLUE,'框回归分支'),(54,AMBER,LIGHTAMBER,'分类分支'),(66,GREEN,LIGHTGREEN,'掩膜分支')]
    for y,col,fill,s in branch:
        rect(65,y,31,9,fill,col,.8);text(80.5,y+4.5,s,8.6,bold=True)
        arrow([(55,55),(59,55),(59,y+4.5),(65,y+4.5)],col,.85)
    rect(103,41,42,11,LIGHTBLUE,BLUE,.7)
    text(124,46.5,'解码边界框  Bᵢ = (xᵢ, yᵢ, wᵢ, hᵢ)',8.2)
    rect(103,54,42,11,LIGHTAMBER,AMBER,.7)
    text(124,59.5,'cᵢ = arg maxₖ sᵢₖ\nCᵢ = maxₖ sᵢₖ',9,bold=True)
    rect(103,67,42,12,LIGHTGREEN,GREEN,.7)
    text(105,72.7,'掩膜系数 aᵢ\n＋原型 P',8.1,ha='left')
    heatmap(134,70,6,6)
    for ya,yb,col in [(46.5,46.5,BLUE),(58.5,59.5,AMBER),(70.5,73,GREEN)]:arrow([(96,ya),(103,yb)],col,.9)
    info(80,'Cᵢ 为 YOLO 类别分数，不表示掩膜质量，也不是任务成功概率。')
    section(5,90,143,47,'2','推理后处理（Ultralytics predict）')
    stages=[(8,24,'原始预测\nBᵢ、sᵢₖ、aᵢ、P',LIGHTBLUE,BLUE),
            (37,21,'conf 过滤\nCᵢ > conf', '#FFF0ED','#CE7265'),
            (63,23,'NMS\n固定 IoU 阈值',LIGHTGREEN,GREEN),
            (91,22,'数量限制\n固定 max_det',LIGHTPURPLE,PURPLE),
            (118,27,'最终候选\nDᵢ = (Bᵢ, Mᵢ, cᵢ, Cᵢ)',LIGHTBLUE,BLUE)]
    for x,w,s,fc,ec in stages:rect(x,99,w,13,fc,ec,.8);text(x+w/2,105.5,s,8.2,bold=False)
    for a,b in [(32,37),(58,63),(86,91),(113,118)]:arrow([(a,105.5),(b,105.5)],BLUE,.8)
    rect(40,116,105,13,'white','#B5C3D7',.65,1,dash=True)
    text(61,122.5,'仅解码保留候选的掩膜\n使用对应系数 aᵢ 与原型 P',8)
    text(87,118,'aᵢ',8.5,bold=True)
    for i,col in enumerate(['#34399B','#3188BA','#3BBCB4','#B6D85E','#EDCA42']):
        ax.add_patch(Rectangle((86,120+i*1.25),2,1.25,fc=col,ec='none',zorder=4))
    text(94,123,'×',13)
    heatmap(99,120,7,7);text(103,117.6,'P',8.5,bold=True)
    arrow([(112,123),(120,123)],BLUE,.8)
    ax.add_patch(Rectangle((124,118.5),12,9,fc='#213447',ec=BLUE,lw=.7,zorder=4))
    ax.add_patch(Polygon([(126,125),(128,120),(133,121),(134,124),(130,126)],fc='white',ec='none',zorder=5))
    text(141,123,'Mᵢ',9,bold=True)
    line([(102,112),(102,114),(80,114),(80,116)],GREEN,.8)
    arrow([(138,116),(138,112)],GREEN,.8)
    info(130,'boxes.conf 保存实例分数 Cᵢ；conf 是输入的候选过滤参数。')
    section(5,140,143,25,'3','候选缓存（开发阶段）')
    blocks=[(8,28,'predict(conf = t₀)',LIGHTAMBER,AMBER),
            (42,28,'低阈值缓存\nt₀ < Tₚ',LIGHTBLUE,BLUE),
            (76,31,'按 Cᵢ 扫描 Tₚ\n统计候选与定位召回',LIGHTBLUE,BLUE),
            (113,32,'固定同一模型 / 输入\n固定 NMS / max_det',LIGHTGREEN,GREEN)]
    for x,w,s,fc,ec in blocks:rect(x,151,w,10,fc,ec,.7);text(x+w/2,156,s,7.8)
    for a,b in [(36,42),(70,76),(107,113)]:arrow([(a,156),(b,156)],BLUE,.8)
    # Deploy threshold filter explicitly links to proposal cutoff, not class scores.
    text(102,147,'部署：predict(conf = Tₚ)',8,color='#C35A50',bold=True)
    # Routing axis preserves the spatial logic of the supplied example.
    rect(160,27,72,12,'#F5F7F9','#93A7B7',.7)
    text(196,33,'阈值关系：0 ≤ Tₚ < Tᵣ < Tₐ ≤ 1',11,bold=True)
    text(165.5,46,'Cᵢ\n类别分数',8.7,bold=True)
    arrow([(172,143),(172,43)],NAVY,1.7)
    regions=[(44,21,'Cᵢ ≥ Tₐ\n直接接受原 YOLO 类别','#DDF2E3'),
             (65,32,'Tᵣ ≤ Cᵢ < Tₐ\n进入语义复核区间\n有效 Top-1 同类时接受','#DDEBF9'),
             (97,22,'Tₚ ≤ Cᵢ < Tᵣ\nreview_required\n不调用 VLM','#FFF0D0'),
             (119,24,'Cᵢ < Tₚ\n不输出候选\n不进入候选集合','#F9DEDC')]
    for y,h,s,fc in regions:
        ax.add_patch(Rectangle((173,y),59,h,fc=fc,ec='none',zorder=1));text(202.5,y+h/2,s,10,bold=True)
    for y,lab,col in [(65,'Tₐ = 0.80',GREEN),(97,'Tᵣ = 0.40',AMBER),(119,'Tₚ = 0.02',BLUE)]:
        line([(173,y),(232,y)],col,.85,True)
        ax.add_patch(Circle((172,y),1.55,fc=col,ec='white',lw=.7,zorder=5))
        text(169.5,y,lab,9.2,col,True,ha='right')
    arrow([(145,59.5),(157,59.5),(157,57),(171,57)],'#DD8B31',1.3)
    text(157,52,'按 Cᵢ 路由',8.7,'#C57C28',True)
    arrow([(145,156),(156,156),(164,124),(170.2,119)],GREEN,1.1,True)
    text(158.5,139,'候选下限\n控制保留',7.6,GREEN)
    rect(161,148,72,16,'#F3F7F5','#CDDDD4',.5)
    text(197,156,'先按 conf 保留候选，再按 Cᵢ 路由。\n分流轴仅为机制示意，不按区间长度比例绘制。\n掩膜原型为示意，不代表新增实验预测。',7.8)
    fig.canvas.draw();renderer=fig.canvas.get_renderer();bad=[]
    for item in texts:
        bb=item.get_window_extent(renderer)
        if bb.x0<0 or bb.y0<0 or bb.x1>fig.bbox.width or bb.y1>fig.bbox.height:bad.append(item.get_text())
    if bad:raise ValueError(bad)
    stem=OUT/'02_YOLO机制与三阈值_原构图'
    for ext in ['svg','pdf','png']:fig.savefig(stem.with_suffix('.'+ext),dpi=400,facecolor='white')
    fig.savefig(OUT/'02_YOLO机制与三阈值_原构图_preview.png',dpi=160,facecolor='white')
    plt.close(fig)
    return {'outside_canvas':bad,'mask_prototype':'schematic only'}

if __name__=='__main__':
    results={'framework':restore_framework(),'detector':draw_detector()}
    results['svg_structure']=[]
    for p in sorted(OUT.glob('*.svg')):
        root=ET.parse(p).getroot();ns={'s':'http://www.w3.org/2000/svg'}
        results['svg_structure'].append({'file':p.name,'text_elements':len(root.findall('.//s:text',ns)),
            'embedded_images':len(root.findall('.//s:image',ns)),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
    (HERE/'QA.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(results,ensure_ascii=False))
