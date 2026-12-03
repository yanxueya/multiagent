"""A representative stored KG subgraph, not a measured detection experiment."""
from pathlib import Path
import json,xml.etree.ElementTree as ET
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Circle,FancyArrowPatch,FancyBboxPatch
from matplotlib.path import Path as MPath
P=Path(__file__).resolve().parent;F=P/'figures';F.mkdir(exist_ok=True)
data=json.loads((P/'data/graph_snapshot.json').read_text(encoding='utf-8'))
s=data['snapshot'];aliases=data['aliases']
plt.rcParams.update({'font.family':['Microsoft YaHei','DejaVu Sans'],'svg.fonttype':'none','pdf.fonttype':42,'axes.unicode_minus':False})
COL={'category':('#FFB783','#D47A3C'),'scene':('#8CC8DF','#4093B3'),
     'object':('#93C6A7','#45936B'),'event':('#BEACD8','#8C70B1')}
INK='#243D52';MUTED='#617588';LINE='#7B8FA4';G='#3D8B71'
fig=plt.figure(figsize=(15.8,10.4),facecolor='white');ax=fig.add_axes([.015,.025,.97,.95]);ax.set(xlim=(0,100),ylim=(0,100));ax.axis('off')
texts=[];checked=[]
def txt(x,y,t,size=11,color=INK,bold=False,ha='center',rotation=0):
    a=ax.text(x,y,t,ha=ha,va='center',fontsize=size,color=color,fontweight='bold' if bold else 'normal',
        linespacing=1.4,rotation=rotation,zorder=8);texts.append(a);return a
def box(x,y,w,h,fc='#FFFFFF',ec='#CDD8E1',dash=False):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=0,rounding_size=1.2',fc=fc,ec=ec,lw=.8,
                               linestyle=(0,(4,3)) if dash else '-',zorder=0))
def node(name,x,y,label,kind,r=4.2,size=10):
    fc,ec=COL[kind];pos[name]=(x,y)
    ax.add_patch(Circle((x,y),r,facecolor=fc,edgecolor=ec,lw=1.5,zorder=6))
    txt(x,y,label,size)
def edge(a,b,label,xy,rad=0,dash=False,rotation=0,path=None):
    ident=lambda k:aliases.get(k,k)
    assert (ident(a),label,ident(b)) in existing,(a,label,b)
    checked.append([ident(a),label,ident(b)])
    col=G if label=='CONFIRMED_AS' else LINE
    kw=dict(arrowstyle='-|>',mutation_scale=13,color=col,lw=1.5 if label=='CONFIRMED_AS' else .95,
            linestyle=(0,(4,3)) if dash else '-',zorder=2)
    if path is not None:
        patch=FancyArrowPatch(path=MPath(path,[MPath.MOVETO]+[MPath.LINETO]*(len(path)-1)),**kw)
    else:
        patch=FancyArrowPatch(pos[a],pos[b],connectionstyle=f'arc3,rad={rad}',shrinkA=30,shrinkB=30,**kw)
    ax.add_patch(patch)
    t=txt(*xy,label,9.1,col,rotation=rotation)
    t.set_bbox(dict(fc='white',ec='none',alpha=.94,pad=1.5))

txt(50,97,'三层知识图谱的实体、关系与可追溯状态',21,bold=True)
txt(50,92.8,'类别知识提供处置先验，场景记录当前实例，事件保留判断依据',11,color=MUTED)
box(1.5,59,70,30,'#FFFBF7','#E8D6C6',True)
box(1.5,30,70,26,'#F5FAFC','#C7DCE5',True)
box(1.5,3.8,70,23,'#F8F6FC','#D7CDE4',True)
txt(3.2,86.5,'长期类别知识  /  WasteCategory × 10',11,bold=True,ha='left')
txt(3.2,53,'短期场景与实例  /  Scene · ObjectInstance',11,bold=True,ha='left')
txt(3.2,24,'观测与复核证据  /  Event',11,bold=True,ha='left')
pos={};existing={(e['source_id'],e['relation'],e['target_id']) for e in s['edges']}
labels=[('mineral_aggregate','矿物骨料\nmineral\naggregate'),('tile','瓷砖\ntile'),('gypsum_board','石膏板\ngypsum board'),
 ('foam','泡沫\nfoam'),('glass','玻璃\nglass'),('metal','金属\nmetal'),('soft_plastic','软塑料\nsoft plastic'),
 ('hard_plastic','硬塑料\nhard plastic'),('paperboard','纸板\npaperboard'),('wood','木材\nwood')]
assert set(k for k,l in labels)==set(s['categories'])
for i,(key,label) in enumerate(labels):node(key,9+13*(i%5),78 if i<5 else 65,label,'category',4.8,8.7)
node('scene_0',15,42,'Scene 0','scene',4.3,10)
node('O1',45,42,'O1\nwood','object',4.7,11)
node('D0',15,14,'D0\n检测','event',4.2,10.5)
node('R0',61,14,'R0\n复核','event',4.2,10.5)
edge('scene_0','O1','CONTAINS',(30,44))
edge('D0','scene_0','IN_SCENE',(11,29),rotation=90)
edge('D0','O1','DETECTED',(29,28),rotation=34)
edge('D0','wood','PROPOSED',(31,58),path=[(10.8,14),(3.7,14),(3.7,58),(61,58),(61,60.2)])
edge('O1','wood','CANDIDATE_OF',(60,54),rad=.24,dash=True,rotation=47)
edge('O1','wood','CONFIRMED_AS',(50.5,54),rad=-.12,rotation=51)
edge('R0','O1','REVIEWS',(52,29),rotation=-52)
edge('R0','wood','CHECKS_AGAINST',(65,40),rotation=90)
edge('R0','scene_0','IN_SCENE',(37,6.5),rad=.23)
txt(31,34,'recognition_status = accepted  ·  task_status = pending',9.5,color=G)
txt(38,8.9,'D0 / R0 为事件别名，完整 event_id 保存在数据中',8.5,color=MUTED)

txt(85.5,86,'图谱里保存什么？',16,bold=True)
box(74.5,63,24,18,'#FFFBF7','#E8D6C6')
wood=s['categories']['wood'];obj=s['instances'][aliases['O1']]
txt(76,78.1,'① 类别处置先验',12,bold=True,ha='left')
txt(76,71,'wood\nrisk_level = '+wood['risk_level']+'\ngraspability_prior = '+wood['graspability_prior']+
    '\ndefault_handling_policy =\n'+wood['default_handling_policy'],9.5,ha='left')
box(74.5,40,24,19,'#F5FAFC','#C7DCE5')
txt(76,56,'② 当前实例状态',12,bold=True,ha='left')
txt(76,48,'O1\nyolo_confidence = '+str(obj['yolo_confidence'])+'\nrecognition_status = '+obj['recognition_status']+
    '\ntask_status = '+obj['task_status']+'\nmask_ref → 目标掩膜引用',9.5,ha='left')
box(74.5,17,24,19,'#F8F6FC','#D7CDE4')
txt(76,33,'③ 判断来源与历史',12,bold=True,ha='left')
txt(76,25,'D0：谁提出类别假设？\nR0：哪次响应支持确认？\nIN_SCENE：依据来自哪个场景？\n新增证据由后续事件追加保存。',10,ha='left')
txt(86.5,10.5,'类别接受 ≠ 操作许可\n采用规则与关系约束由 Python 执行',10.5,color=G,bold=True)

for i,(kind,label) in enumerate([('category','类别'),('scene','场景'),('object','物体实例'),('event','事件')]):
    x=8+i*15;fc,ec=COL[kind];ax.add_patch(Circle((x,.9),.65,fc=fc,ec=ec,lw=.8));txt(x+1.5,.9,label,9,ha='left')
fig.text(.5,.007,'示例子图来自已保存的程序回放快照；其关系均经数据校核。该示意不代表物理实验，不表示不同类别之间存在本体关系。',
         ha='center',fontsize=9,color=MUTED)
fig.canvas.draw();renderer=fig.canvas.get_renderer();outside=[]
for t in texts:
    bb=t.get_window_extent(renderer)
    if bb.x0<0 or bb.y0<0 or bb.x1>fig.bbox.width or bb.y1>fig.bbox.height:outside.append(t.get_text())
assert not outside,outside
assert len(checked)==len(existing)==9
name='KG_实体关系与三层知识展示'
for ext in ['svg','pdf','png']:fig.savefig(F/f'{name}.{ext}',dpi=350,facecolor='white')
fig.savefig(F/f'{name}_preview.png',dpi=130,facecolor='white');plt.close(fig)
svg=ET.parse(F/f'{name}.svg');ns={'s':'http://www.w3.org/2000/svg'}
(P/'QA.json').write_text(json.dumps({'source':'saved illustrative graph-writer snapshot','category_nodes':10,
    'scene_nodes':1,'object_nodes':1,'event_nodes':2,'checked_edges':checked,'outside_canvas':outside,
    'editable_text_elements':len(svg.findall('.//s:text',ns)),'new_experiments':0},ensure_ascii=False,indent=2),encoding='utf-8')
print('14 nodes, all 9 stored edges validated; SVG/PDF/PNG saved.')
