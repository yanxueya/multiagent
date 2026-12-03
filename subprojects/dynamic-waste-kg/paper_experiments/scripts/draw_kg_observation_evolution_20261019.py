"""Schema-checked graph-evolution figure using the actual in-memory writer.

This is an illustrative deterministic state replay, not model inference or a
new physical manipulation experiment. Python is the selected figure backend.
"""
from pathlib import Path
import sys,json,copy
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from wastekg.core.knowledge_base import seed_default_categories
from wastekg.core.models import Observation
from wastekg.graph.store import KnowledgeGraph
from wastekg.paper.knowledge_state_sequences import simulated_detection
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Circle,FancyArrowPatch
from matplotlib.path import Path as MplPath

OUT=ROOT/'artifacts/ta80_revision_20261019/figures';OUT.mkdir(parents=True,exist_ok=True)
g=KnowledgeGraph(id_namespace='figure_demo');seed_default_categories(g)
res=g.apply_observation(Observation('scene_0','simulation_contract_test',objects=[simulated_detection('wood','scene_0')],metadata={'rgb_ref':'simulation://scene_0/rgb'}))
oid=res['resolved_ids']['frame_local_1'];did=g.events[-1].event_id
snapshots=[copy.deepcopy(g.to_dict())];states=[copy.deepcopy(g._state_evidence(oid))]
g.apply_vlm_review(oid,did,simulated_detection('wood','scene_0','wood',attempted=True));rid=g.events[-1].event_id
snapshots.append(copy.deepcopy(g.to_dict()));states.append(copy.deepcopy(g._state_evidence(oid)))
g.apply_observation(Observation('scene_1','simulation_contract_test',metadata={'rgb_ref':'simulation://scene_1/rgb'}))
evt=g.record_scene_transition('scene_0','scene_1',oid,transition_type='manual_removal',observed_outcome='removed',matching_method='manual_correspondence',change_summary={'evidence_kind':'ILLUSTRATIVE_CONTRACT_REPLAY_NOT_REAL_IMAGES'})
tid=evt.event_id;snapshots.append(copy.deepcopy(g.to_dict()));states.append(copy.deepcopy(g._state_evidence(oid)))
assert not g.validate_integrity()
assert g.instances[oid].attempt_count==0
assert not any(e.event_type=='ExecutionEvent' for e in g.events)

plt.rcParams.update({'font.family':'DejaVu Sans','font.size':16,'svg.fonttype':'none','pdf.fonttype':42})
COL={'category':'#E9B960','scene':'#78A6D1','object':'#88B89A','event':'#B6A0CA','ink':'#354352','edge':'#687887','new':'#2C7654'}
audit=[]

def node(ax,xy,label,kind,r=.102):
    ax.add_patch(Circle(xy,r,facecolor=COL[kind],edgecolor='white',lw=1.5,zorder=5))
    ax.text(*xy,label,ha='center',va='center',fontsize=16,color='#17202A',linespacing=1.08,zorder=6)

def edge(ax,xy1,xy2,label,snapshot,source,target,rad=0,at=.5,offset=(0,0),current=False,pos=None,rotation=0,vertices=None):
    relations={(e['source_id'],e['relation'],e['target_id']) for e in snapshot['edges']}
    assert (source,label,target) in relations,(source,label,target)
    audit.append(dict(panel=len(audit),source=source,relation=label,target=target))
    color=COL['new'] if current else COL['edge']
    if vertices:
        arrow=FancyArrowPatch(path=MplPath(vertices,[MplPath.MOVETO]+[MplPath.LINETO]*(len(vertices)-1)),arrowstyle='-|>',mutation_scale=15,lw=1.1,color=color,zorder=2)
    else:
        arrow=FancyArrowPatch(xy1,xy2,connectionstyle=f'arc3,rad={rad}',arrowstyle='-|>',mutation_scale=15,
                              shrinkA=30,shrinkB=30,lw=1.5 if current else 1.1,color=color,zorder=2)
    ax.add_patch(arrow)
    if pos is None:pos=(xy1[0]+at*(xy2[0]-xy1[0])+offset[0],xy1[1]+at*(xy2[1]-xy1[1])+offset[1])
    ax.text(*pos,label,fontsize=12.5,ha='center',va='center',color=color,rotation=rotation,rotation_mode='anchor',
            bbox={'facecolor':'white','edgecolor':'none','pad':.7,'alpha':.94},zorder=4)

def draw(language='en'):
    zh=language=='zh'
    if zh:plt.rcParams['font.family']=['Microsoft YaHei','DejaVu Sans']
    else:plt.rcParams['font.family']='DejaVu Sans'
    fig=plt.figure(figsize=(13.5,7.5),facecolor='white')
    axes=[fig.add_axes([.015+i*.332,.25,.31,.61]) for i in range(3)]
    titles=['(a) Candidate observation','(b) Same-scene confirmation','(c) Post-removal observation']
    if zh:titles=['(a) 观测产生类别假设','(b) 同场景语义确认','(c) 移除后创建新场景']
    for ax,title in zip(axes,titles):
        ax.set(xlim=(-.04,1.04),ylim=(-.03,1.07));ax.set_aspect('equal');ax.axis('off');ax.set_title(title,fontsize=17,pad=15)
    P={'w':(.62,.89),'s':(.15,.58),'o':(.80,.58),'d':(.17,.16),'r':(.80,.16)}
    for j in [0,1]:
        ax=axes[j];ss=snapshots[j]
        node(ax,P['w'],'wood','category');node(ax,P['s'],'Scene\n0','scene');node(ax,P['o'],'O1','object');node(ax,P['d'],'D0','event')
        edge(ax,P['s'],P['o'],'CONTAINS',ss,'scene_0',oid,pos=(.46,.62))
        edge(ax,P['d'],P['s'],'IN_SCENE',ss,did,'scene_0',pos=(.16,.37),rotation=90)
        edge(ax,P['d'],P['o'],'DETECTED',ss,did,oid,pos=(.49,.35),rotation=33)
        edge(ax,P['d'],P['w'],'PROPOSED',ss,did,'wood',pos=(.025,.77),rotation=90,vertices=[(.068,.16),(.025,.16),(.025,.89),(.518,.89)])
        relation='CANDIDATE_OF' if j==0 else 'CONFIRMED_AS'
        edge(ax,P['o'],P['w'],relation,ss,oid,'wood',pos=(.74,.75),rotation=61,current=True)
        if j==1:
            node(ax,P['r'],'R0','event')
            edge(ax,P['r'],P['o'],'REVIEWS',ss,rid,oid,pos=(.8,.38),rotation=90)
            edge(ax,P['r'],P['w'],'CHECKS_AGAINST',ss,rid,'wood',rad=.60,pos=(.98,.70),rotation=90)
            edge(ax,P['r'],P['s'],'IN_SCENE',ss,rid,'scene_0',rad=-.15,pos=(.38,.48),rotation=-34)
    ax=axes[2];ss=snapshots[2]
    pos={'w':(.5,.94),'s0':(.16,.66),'s1':(.84,.66),'o':(.43,.38),'t':(.68,.10)}
    node(ax,pos['w'],'wood','category');node(ax,pos['s0'],'Scene\n0','scene');node(ax,pos['s1'],'Scene\n1','scene')
    node(ax,pos['o'],'O1','object');node(ax,pos['t'],'T01','event')
    edge(ax,pos['s0'],pos['s1'],'NEXT_SCENE',ss,'scene_0','scene_1',pos=(.42,.73),current=True)
    edge(ax,pos['s0'],pos['o'],'CONTAINS',ss,'scene_0',oid,pos=(.19,.46),rotation=-46)
    edge(ax,pos['o'],pos['w'],'CONFIRMED_AS',ss,oid,'wood',rad=.35,pos=(.65,.78),rotation=75,current=True)
    edge(ax,pos['t'],pos['s0'],'FROM_SCENE',ss,tid,'scene_0',rad=-.30,pos=(.25,.26),rotation=-46)
    edge(ax,pos['t'],pos['s1'],'TO_SCENE',ss,tid,'scene_1',rad=.24,pos=(.91,.35),rotation=70)
    edge(ax,pos['t'],pos['o'],'UPDATES',ss,tid,oid,pos=(.66,.34),rotation=-48,current=True)
    labels=[('recognition_status: review_required','task_status: pending'),('recognition_status: accepted','task_status: pending'),('observed_outcome: removed','task_status: completed')]
    for j,lines in enumerate(labels):
        fig.text(.17+j*.332,.205,'\n'.join(lines),ha='center',va='center',fontsize=14.5,color=COL['ink'],linespacing=1.6)
    # Large stage arrows are graphical transitions, not KG relations.
    for x in [.335,.667]:
        fig.patches.append(FancyArrowPatch((x-.012,.89),(x+.013,.89),transform=fig.transFigure,
            arrowstyle='simple',mutation_scale=26,facecolor='#435467',edgecolor='none'))
    legend=[('category','WasteCategory'),('scene','Scene'),('object','ObjectInstance'),('event','Event')]
    for k,(kind,label) in enumerate(legend):
        x=.12+k*.23;fig.patches.append(Circle((x,.105),.009,transform=fig.transFigure,color=COL[kind]));fig.text(x+.015,.105,label,va='center',fontsize=14)
    text=('D0: DetectionEvent; R0: VLMReviewEvent; T01: SceneTransitionEvent.\n'
          'Scene stores captured_at and rgb_ref. D0/R0 retain image and hypothesis provenance.\n'
          'No Scene 1–CONTAINS–O1 edge is added after removal. D0/R0 remain stored (omitted in c).')
    if zh:text='D0为检测事件，R0为VLM复核事件，T01为场景转移事件。\nScene保存时间与RGB引用；移除后不建立Scene 1到O1的CONTAINS。\n既有D0、R0继续保留，(c)中省略重复绘制。'
    fig.text(.5,.025,text,ha='center',va='center',fontsize=12.5,color=COL['ink'],linespacing=1.4)
    for ext in ['png','svg','pdf']:fig.savefig(OUT/f'kg_observation_evolution_{language}.{ext}',dpi=500,bbox_inches='tight',facecolor='white')
    fig.savefig(OUT/f'kg_observation_evolution_{language}_preview.png',dpi=160,bbox_inches='tight',facecolor='white')
    plt.close(fig)

draw('en');draw('zh')
payload=dict(purpose='Illustrative graph evolution drawn from the actual writer; no new VLM or physical action experiment',
             snapshots=snapshots,states=states,edge_checks=audit,object_id=oid,
             aliases={'D0':did,'R0':rid,'T01':tid,'O1':oid},
             contracts_passed=not g.validate_integrity(),physical_attempts=0,new_api_calls=0)
(OUT/'kg_observation_evolution_audit.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(dict(graph_contracts_passed=payload['contracts_passed'],states=states,drawn_relations_checked=len(audit)),ensure_ascii=False))
