"""Export controlled sequence evidence and a state timeline using the real KG writer."""
from pathlib import Path
import sys,json,csv
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from wastekg.paper.knowledge_state_sequences import run_examples
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

OUT=ROOT/'artifacts/selective_risk_kg_sequences_20261016'
OUT.mkdir(parents=True,exist_ok=True)
cases=run_examples()
(OUT/'knowledge_sequences.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2),encoding='utf-8')
rows=[{'case':c['name'],'step':i,'stage':s['stage'],**s['B_current'],
       'event_count':s['B_event_count'],'current_state_equal':s['current_state_equal']}
      for c in cases for i,s in enumerate(c['steps'])]
with (OUT/'knowledge_sequence_steps.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
plt.rcParams.update({'font.size':7,'font.family':'DejaVu Sans','svg.fonttype':'none','pdf.fonttype':42})
fig,ax=plt.subplots(figsize=(183/25.4,104/25.4))
ax.set(xlim=(-1.6,8),ylim=(-.8,3.4));ax.axis('off')
titles=['S0\nPropose','S0\nConfirm','S1\nNew evidence','S1\nConflict / failure','S1\nPlan rescan','S2\nRe-observe','S2\nReconfirm','S3\nRemoval']
for x,title in enumerate(titles):ax.text(x+.45,3.12,title,ha='center',va='center',fontsize=6.5)
short={'mineral_aggregate':'aggregate','hard_plastic':'hard plastic','soft_plastic':'soft plastic'}
for row,c in enumerate(cases):
    y=2.35-row
    ax.text(-1.5,y,c['name'].replace('_','\n'),fontsize=6.5,ha='left',va='center')
    for i,s in enumerate(c['steps']):
        state=s['B_current'];accepted=state['recognition_status']=='accepted'
        ax.add_patch(FancyBboxPatch((i+.04,y-.32),.84,.64,boxstyle='round,pad=.015,rounding_size=.05',
            facecolor='#e5f1e9' if accepted else '#fff0d9',edgecolor='#8d9ba6',linewidth=.7))
        confirmed=short.get(state['confirmed_category'],state['confirmed_category']) or 'none'
        ax.text(i+.46,y+.16,confirmed,ha='center',va='center',fontsize=6)
        ax.text(i+.46,y,'accepted' if accepted else 'review',ha='center',va='center',fontsize=5.5,color='#536574')
        ax.text(i+.46,y-.17,state['task_status'],ha='center',va='center',fontsize=5.3,color='#536574')
        if i<7:ax.annotate('',xy=(i+1.02,y),xytext=(i+.9,y),arrowprops={'arrowstyle':'->','lw':.6,'color':'#536574'})
ax.text(3.2,-.48,'Cell: confirmed category / recognition / task state. Historical events remain available in B.',ha='center',fontsize=6.4)
fig.suptitle('Three controlled state sequences using the KG implementation',fontsize=9)
fig.subplots_adjust(left=.025,right=.99,top=.88,bottom=.08)
for ext in ('png','pdf','svg'):fig.savefig(OUT/f'knowledge_state_timeline.{ext}',dpi=600)
fig.savefig(OUT/'knowledge_state_timeline_preview.png',dpi=180)
plt.close(fig)
summary={'cases':len(cases),'scenes_per_case':4,'compared_states':len(rows),
         'equal_current_states':sum(r['current_state_equal'] for r in rows),
         'events':sum(len(c['history']) for c in cases),'physical_attempts':0,'new_api_calls':0,
         'checks':[{'case':c['name'],**c['checks']} for c in cases]}
(OUT/'sequence_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False))
