from pathlib import Path
import json,csv,hashlib
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.path import Path as MPath
from matplotlib.transforms import Affine2D
from matplotlib.patches import Circle,FancyArrowPatch,FancyBboxPatch,Rectangle
P=Path(__file__).resolve().parent
F=P/'figures';F.mkdir(exist_ok=True)
def read(n):
 with (P/'data'/n).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
cal=json.loads((P/'data/calibration.json').read_text(encoding='utf8'))
agg=json.loads((P/'data/aggregate_values.json').read_text(encoding='utf8'))
graph=json.loads((P/'data/graph_replay.json').read_text(encoding='utf8'))
B,V,G,O,N='#47759A','#8965A4','#438E80','#CA8267','#929BA3'
plt.rcParams.update({'font.family':'Microsoft YaHei','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42,'svg.fonttype':'none','axes.unicode_minus':False})
def save(fig,n):
 for e in ['png','pdf','svg']:fig.savefig(F/f'{n}.{e}',dpi=400,facecolor='white')
 fig.savefig(F/f'{n}_preview.png',dpi=120,facecolor='white');plt.close(fig)
def style(ax,title,x='',y=''):
 ax.set_title(title,loc='left',fontsize=11.5,pad=13);ax.set_xlabel(x);ax.set_ylabel(y)
 ax.grid(axis='y',color='#E8ECEF',lw=.7);ax.set_axisbelow(True)

# 1. Diagram generated from current-writer replay snapshots. Boxes are annotations,
# not additional KG entities or new database properties.
colors={'scene':'#78A6D1','object':'#88B89A','category':'#E9B960','event':'#B6A0CA'}
fig=plt.figure(figsize=(17.5,7.4))
axes=[fig.add_axes(r) for r in [[.015,.23,.245,.64],[.282,.23,.245,.64],[.55,.23,.44,.64]]]
names=['(a) Candidate observation','(b) Same-scene confirmation','(c) Post-removal observation']
for ax,title in zip(axes,names):ax.set(xlim=(0,1),ylim=(0,1.23));ax.axis('off');ax.set_title(title,fontsize=13,pad=15)
alias={**graph['aliases'],'Scene 0':'scene_0','Scene 1':'scene_1','wood':'wood'}
checked=[]
def node(ax,pos,label,kind):
 ax.add_patch(Circle(pos,.078,facecolor=colors[kind],edgecolor='white',lw=1.3,zorder=5))
 ax.text(*pos,label.replace('Scene ','Scene\n'),ha='center',va='center',fontsize=12,zorder=6)
def edge(ax,pos,a,b,label,stage,rad=0,tx=None,rot=0):
 assert (alias[a],label,alias[b]) in {(e['source_id'],e['relation'],e['target_id']) for e in graph['snapshots'][stage]['edges']}
 checked.append((stage,a,label,b))
 col=G if label in ['CANDIDATE_OF','CONFIRMED_AS','NEXT_SCENE','UPDATES'] else '#6D7D89'
 if label=='PROPOSED':
  path=MPath([(.08,.26),(.025,.26),(.025,.93),(.46,.93)],[MPath.MOVETO,MPath.LINETO,MPath.LINETO,MPath.LINETO])
  ax.add_patch(FancyArrowPatch(path=path,arrowstyle='-|>',mutation_scale=12,lw=1,color=col,zorder=2))
 else:
  ax.add_patch(FancyArrowPatch(pos[a],pos[b],connectionstyle=f'arc3,rad={rad}',arrowstyle='-|>',mutation_scale=12,shrinkA=25,shrinkB=25,lw=1,color=col,zorder=2))
 xy=tx or tuple((np.array(pos[a])+np.array(pos[b]))/2)
 ax.text(*xy,label,fontsize=8.5,color=col,ha='center',va='center',rotation=rot,bbox=dict(facecolor='white',edgecolor='none',pad=1),zorder=3)
for stage in [0,1]:
 ax=axes[stage];pos={'Scene 0':(.16,.61),'wood':(.54,.93),'O1':(.82,.61),'D0':(.16,.26),'R0':(.82,.26)}
 for k,t in [('Scene 0','scene'),('wood','category'),('O1','object'),('D0','event')]:node(ax,pos[k],k,t)
 edge(ax,pos,'Scene 0','O1','CONTAINS',stage,tx=(.48,.64))
 edge(ax,pos,'D0','Scene 0','IN_SCENE',stage,tx=(.13,.43),rot=90)
 edge(ax,pos,'D0','O1','DETECTED',stage,tx=(.49,.45),rot=28)
 edge(ax,pos,'D0','wood','PROPOSED',stage,rad=-.55,tx=(.035,.77),rot=90)
 edge(ax,pos,'O1','wood','CANDIDATE_OF' if stage==0 else 'CONFIRMED_AS',stage,tx=(.73,.80),rot=48)
 if stage==1:
  node(ax,pos['R0'],'R0','event')
  edge(ax,pos,'R0','O1','REVIEWS',stage,tx=(.85,.43),rot=90)
  edge(ax,pos,'R0','wood','CHECKS_AGAINST',stage,rad=.56,tx=(.98,.80),rot=90)
  edge(ax,pos,'R0','Scene 0','IN_SCENE',stage,rad=-.20,tx=(.37,.50),rot=-28)
 ax.text(.5,.10,'recognition_status: '+graph['states'][stage]['recognition_status']+'\ntask_status: pending',ha='center',va='center',fontsize=10.5,linespacing=1.7,color='#354352')

ax=axes[2];ax.set_xlim(-.07,1.65)
pos={'Scene 0':(.16,.61),'wood':(.54,.93),'O1':(.82,.61),'D0':(.16,.26),'R0':(.82,.26),'Scene 1':(1.27,.86),'T01':(1.27,.30)}
ax.add_patch(FancyBboxPatch((.005,.12),1.045,.94,boxstyle='round,pad=.006',facecolor='#F7F9FA',edgecolor=N,lw=1.2,ls=(0,(5,4)),zorder=0))
ax.text(.52,1.04,'Retained Scene 0 subgraph',ha='center',va='top',fontsize=10,color=B)
for k,t in [('Scene 0','scene'),('wood','category'),('O1','object'),('D0','event'),('R0','event')]:node(ax,pos[k],k,t)
for a,b,l,rad,xy,rot in [('Scene 0','O1','CONTAINS',0,(.48,.64),0),('D0','Scene 0','IN_SCENE',0,(.13,.43),90),('D0','O1','DETECTED',0,(.49,.45),28),('D0','wood','PROPOSED',-.55,(.035,.77),90),('O1','wood','CONFIRMED_AS',0,(.73,.80),48),('R0','O1','REVIEWS',0,(.85,.43),90),('R0','wood','CHECKS_AGAINST',.56,(.98,.80),90),('R0','Scene 0','IN_SCENE',-.20,(.37,.50),-28)]:edge(ax,pos,a,b,l,2,rad,xy,rot)
# Compact the retained subgraph to 80% of its prior size.
compact=Affine2D().scale(.80).translate(.05,.10)
for patch in list(ax.patches):
 patch.set_transform(compact+ax.transData)
 patch.set_linewidth(patch.get_linewidth()*.85)
 if isinstance(patch,FancyArrowPatch):
  patch.set_mutation_scale(10)
for label in list(ax.texts):
 label.set_position(compact.transform(label.get_position()))
 label.set_fontsize(label.get_fontsize()*.85)
for key in ['Scene 0','wood','O1','D0','R0']:
 pos[key]=tuple(compact.transform(pos[key]))
node(ax,pos['Scene 1'],'Scene 1','scene');node(ax,pos['T01'],'T01','event')
edge(ax,pos,'T01','Scene 1','TO_SCENE',2,tx=(1.32,.58),rot=90)
edge(ax,pos,'T01','O1','UPDATES',2,tx=(1.01,.49),rot=-29)

# Route cross-scene edges outside the retained subgraph to avoid false junctions.
def routed(a,b,label,vertices,labelpos):
 assert (alias[a],label,alias[b]) in {(e['source_id'],e['relation'],e['target_id']) for e in graph['snapshots'][2]['edges']}
 checked.append((2,a,label,b))
 path=MPath(vertices,[MPath.MOVETO]+[MPath.LINETO]*(len(vertices)-1))
 ax.add_patch(FancyArrowPatch(path=path,arrowstyle='-|>',mutation_scale=12,lw=1.1,color=G,zorder=1))
 ax.text(*labelpos,label,ha='center',va='center',fontsize=8.5,color=G,bbox=dict(facecolor='white',edgecolor='none',pad=1))
routed('Scene 0','Scene 1','NEXT_SCENE',[(.178,.651),(.178,1.06),(1.27,1.06),(1.27,.94)],(.94,1.06))
routed('T01','Scene 0','FROM_SCENE',[(1.27,.22),(1.27,.13),(.015,.13),(.015,.588),(.116,.588)],(.62,.13))
for x in [.27,.538]:fig.add_artist(FancyArrowPatch((x-.009,.91),(x+.009,.91),transform=fig.transFigure,arrowstyle='-|>',mutation_scale=20,color='#354352'))
fig.text(.70,.19,'Scene 0: accepted | pending',ha='center',fontsize=10,color=B)
fig.text(.90,.19,'Scene 1: removed | completed',ha='center',fontsize=10,color=G)
fig.text(.78,.155,'Dashed enclosure: retained historical nodes and relations. O1 is the same instance.',ha='center',fontsize=9,color='#526270')
for i,(kind,label) in enumerate([('category','WasteCategory'),('scene','Scene'),('object','ObjectInstance'),('event','Event')]):
 x=.11+i*.24;fig.add_artist(Circle((x,.105),.006,transform=fig.transFigure,color=colors[kind]));fig.text(x+.012,.105,label,va='center',fontsize=10)
fig.text(.5,.045,'D0: DetectionEvent; R0: VLMReviewEvent; T01: SceneTransitionEvent. No Scene 1–CONTAINS–O1 edge is added.\nHistorical evidence remains queryable; CONFIRMED_AS still holds. Illustrative contract replay, not a robot execution experiment.',ha='center',fontsize=9,color='#526270',linespacing=1.5)
save(fig,'01c_KG历史节点缩小版')
(P/'data/graph_node_revision_checks.json').write_text(json.dumps({'checked_edges':checked,'duplicate_O1_in_panel_c':False},ensure_ascii=False,indent=2),encoding='utf8')
print('History-node diagram exported.')
