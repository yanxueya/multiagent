"""Python figures: conditional calibration, two distinct experiments, API cost."""
from pathlib import Path
import json,csv
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

ROOT=Path(__file__).resolve().parents[2];ART=ROOT/'artifacts/joint_threshold_revision_20261019';FIG=ART/'figures';FIG.mkdir(exist_ok=True)
def load(p):return json.loads(Path(p).read_text(encoding='utf8'))
cal=load(ART/'calibration.json');cost=load(ART/'routing_costs.json')
same=load(ROOT/'artifacts/ta80_revision_20261019/result.json')
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':8.5,'axes.titlesize':9,'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'none','pdf.fonttype':42})
blue='#4E789D';purple='#9A84AD';green='#41846C';gray='#79838D'
def save(fig,name):
    for ext in ['png','pdf','svg']:fig.savefig(FIG/f'{name}.{ext}',dpi=500,bbox_inches='tight',facecolor='white')
    fig.savefig(FIG/f'{name}_preview.png',dpi=160,bbox_inches='tight',facecolor='white');plt.close(fig)

# One calibration panel and one shared matching key for both routing boundaries.
fig,axs=plt.subplots(2,2,figsize=(7.3,6.1),layout='constrained')
ta_rows=[next(r for r in cal['grid'] if r['ta']==ta) for ta in [.7,.8,.85]]
ax=axs[0,0];ax.plot([r['ta'] for r in ta_rows],[100*r['high_precision'] for r in ta_rows],'-o',color=blue)
for r in ta_rows:ax.annotate(f"{r['high_t']}/{r['high_n']}\n{100*r['high_precision']:.2f}%",(r['ta'],100*r['high_precision']),xytext=(0,8),textcoords='offset points',ha='center',fontsize=7)
ax.axhline(95,color=gray,ls='--',lw=.8);ax.axvline(.8,color=green,ls=':',lw=.9)
ax.set(title='a  Direct-YOLO branch on calibration panel',xlabel='Direct-accept lower bound Ta',ylabel='Conditional precision (%)',ylim=(90.5,99),xticks=[.7,.8,.85])
trs=[r for r in cal['grid'] if r['ta']==.8]
ax=axs[0,1];ax.plot([r['tr'] for r in trs],[100*r['review_precision'] for r in trs],'-o',color=purple)
for r in trs:ax.annotate(f"{r['review_t']}/{r['review_n']}",(r['tr'],100*r['review_precision']),xytext=(0,7),textcoords='offset points',ha='center',fontsize=7)
ax.axhline(95,color=gray,ls='--',lw=.8);ax.axvline(.4,color=green,ls=':',lw=.9)
ax.set(title='b  Local peak and first passing grid point',xlabel='Review lower bound Tr (Ta = 0.80)',ylabel='Conditional confirmation precision (%)',ylim=(88,99),xticks=[.3,.4,.5,.6,.7])
ax=axs[1,0];ts=[.7,.8,.85];rs=[.3,.4,.5,.6,.7,.8]
for i,r in enumerate(rs):
    for j,t in enumerate(ts):
        z=next((z for z in cal['grid'] if z['ta']==t and z['tr']==r),None)
        fill='#E2F0E9' if z and z['feasible'] else '#EFF0F2'
        ax.add_patch(Rectangle((j-.5,i-.5),1,1,fc=fill,ec='white',lw=2))
        label='—' if not z else f"{100*z['high_precision']:.2f} / {100*z['review_precision']:.2f}"
        ax.text(j,i,label,ha='center',va='center',fontsize=6.7)
ax.add_patch(Rectangle((.5,.5),1,1,fill=False,ec=green,lw=2))
ax.set(xlim=(-.5,2.5),ylim=(5.5,-.5),xticks=range(3),xticklabels=['0.70','0.80','0.85'],yticks=range(6),yticklabels=[f'{r:.2f}' for r in rs],xlabel='Ta',ylabel='Tr',title='c  Feasibility (direct / review precision, %)')
for sp in ax.spines.values():sp.set_visible(False)
ax=axs[1,1]
for t,color in zip(ts,[blue,purple,gray]):
    z=[z for z in cal['grid'] if z['ta']==t]
    ax.plot([100*z['combined']['coverage'] for z in z],[100*z['combined']['precision'] for z in z],'-o',ms=3,color=color,label=f'Ta {t:.2f}')
chosen=cal['chosen'];c=chosen['combined'];ax.scatter([100*c['coverage']],[100*c['precision']],s=110,marker='*',color=green,zorder=5)
ax.annotate(f"Tr .40 / Ta .80\n{c['a']}/{c['accepted']} = {100*c['precision']:.2f}%",(100*c['coverage'],100*c['precision']),xytext=(5,10),textcoords='offset points',fontsize=7)
ax.set(title='d  Combined policy, same 408-item diagnostic set',xlabel='Accepted coverage (%)',ylabel='Combined conditional precision (%)',ylim=(91,100));ax.legend(fontsize=7,loc='lower left')
for ax in [axs[0,0],axs[0,1],axs[1,1]]:ax.grid(alpha=.15)
fig.supxlabel('Development target: 95% point estimate in each nonempty branch; not a population guarantee.',fontsize=7.2)
save(fig,'joint_threshold_calibration')

# Experiment I: all methods process exactly the same 60 images.
z=same['costs']['all'];names=['YOLO','Whole VLM','Selective'];colors=[blue,purple,green]
calls=[0,z['whole']['required_requests']/60,z['target']['required_requests']/60]
secs=[0,z['whole']['summed_request_seconds_not_wall_time']/60,z['target']['summed_request_seconds_not_wall_time']/60]
inp=[0,z['whole']['known_input_tokens']/60000,z['target']['known_input_tokens']/60000]
out=[0,z['whole']['known_output_tokens']/60000,z['target']['known_output_tokens']/60000]
fig,axs=plt.subplots(1,3,figsize=(7.3,3.3),layout='constrained');x=np.arange(3)
for ax,values,title,unit in [(axs[0],calls,'a  API requests','Requests / image'),(axs[1],secs,'b  Accumulated API request time','Seconds / image')]:
    bars=ax.bar(x,values,color=colors,width=.62)
    for b,v in zip(bars,values):ax.text(b.get_x()+b.get_width()/2,v+max(values)*.025,f'{v:.2f}',ha='center',fontsize=8)
    ax.set(title=title,ylabel=unit,xticks=x,xticklabels=names,ylim=(0,max(values)*1.22));ax.grid(axis='y',alpha=.13)
ax=axs[2];ax.bar(x,inp,color=blue,width=.62,label='Input');ax.bar(x,out,bottom=inp,color=purple,width=.62,label='Output')
for j,(a,b) in enumerate(zip(inp,out)):ax.text(j,a+b+.15,f'{a+b:.2f}',ha='center',fontsize=8)
ax.set(title='c  Recorded token use',ylabel='Thousand tokens / image',xticks=x,xticklabels=names,ylim=(0,max(a+b for a,b in zip(inp,out))*1.28));ax.legend(fontsize=7,loc='upper left');ax.grid(axis='y',alpha=.13)
for ax in axs:ax.tick_params(axis='x',labelrotation=22)
fig.supxlabel('Same 60 images. Zero means no cloud call; YOLO local inference: 28.78 ± 5.16 ms/image.\nToken usage: whole 60/60; target 220/221. Missing usage is not treated as zero cost.',fontsize=7)
save(fig,'same60_api_resources')

# Experiment II: compare R1/R2 using the same cached responses on the 700 panel.
fig,axs=plt.subplots(1,3,figsize=(7.3,3.1),layout='constrained');r1=cost['R1_all700'];r2=cost['R2_review400']
spec=[('required_requests',1,'a  Requests','Requests / 700-item panel'),('summed_request_seconds_not_wall_time',60,'b  Accumulated API time','Minutes / 700-item panel'),('known_total_tokens',1e6,'c  Recorded token use','Million tokens / 700-item panel')]
for ax,(key,scale,title,unit) in zip(axs,spec):
    vals=[r1[key]/scale,r2[key]/scale];bars=ax.bar([0,1],vals,color=[purple,green],width=.58)
    for b,v in zip(bars,vals):ax.text(b.get_x()+b.get_width()/2,v+max(vals)*.025,f'{v:.0f}' if scale==1 else f'{v:.2f}',ha='center',fontsize=8)
    reduction=cost['savings'][key];ax.text(.97,.96,f'{100*reduction:.2f}% lower',transform=ax.transAxes,ha='right',va='top',fontsize=8,color=green)
    ax.set(title=title,ylabel=unit,xticks=[0,1],xticklabels=['R1 all','R2 selective'],ylim=(0,max(vals)*1.32));ax.grid(axis='y',alpha=.13)
fig.supxlabel('Same 700 candidate panel and shared responses. Time is the sum of request durations, not parallel wall time.\nRecorded usage: R1 699/700; R2 399/400. This figure does not pool the 60-image experiment.',fontsize=7)
save(fig,'routing_api_resources')

with (FIG/'figure_source_data.csv').open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.writer(f);w.writerow(['experiment','method','requests','summed_api_seconds','input_tokens_known','output_tokens_known','usage_records'])
    for k in ['whole','target']:
        v=z[k];w.writerow(['same60',k,v['recorded_requests'],v['summed_request_seconds_not_wall_time'],v['known_input_tokens'],v['known_output_tokens'],v['usage_coverage']])
    for k in ['R1_all700','R2_review400']:
        v=cost[k];w.writerow(['routing700',k,v['recorded_requests'],v['summed_request_seconds_not_wall_time'],v['known_input_tokens'],v['known_output_tokens'],v['usage_coverage']])
print('Figures exported with source counts and distinct experimental denominators.')
