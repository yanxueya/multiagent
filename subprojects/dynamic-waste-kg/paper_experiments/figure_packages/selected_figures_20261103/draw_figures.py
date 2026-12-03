from pathlib import Path
import json,csv,hashlib
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.path import Path as MPath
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
fig=plt.figure(figsize=(14.5,7.4))
axes=[fig.add_axes([.018+i*.331,.23,.315,.64]) for i in range(3)]
names=['(a) Candidate observation','(b) Same-scene confirmation','(c) Post-removal observation']
for ax,title in zip(axes,names):ax.set(xlim=(0,1),ylim=(0,1.05));ax.axis('off');ax.set_title(title,fontsize=13,pad=15)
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
ax=axes[2];pos={'Scene 0':(.17,.77),'Scene 1':(.83,.77),'wood':(.50,.98),'O1':(.40,.55),'T01':(.78,.35)}
for k,t in [('Scene 0','scene'),('Scene 1','scene'),('wood','category'),('O1','object'),('T01','event')]:node(ax,pos[k],k,t)
for a,b,l,rad,xy,rot in [('Scene 0','Scene 1','NEXT_SCENE',0,(.49,.80),0),('Scene 0','O1','CONTAINS',0,(.22,.65),-45),('O1','wood','CONFIRMED_AS',.25,(.60,.91),72),('T01','Scene 0','FROM_SCENE',-.25,(.30,.40),-37),('T01','Scene 1','TO_SCENE',.22,(.94,.55),78),('T01','O1','UPDATES',0,(.61,.47),-28)]:edge(ax,pos,a,b,l,2,rad,xy,rot)
ax.add_patch(FancyBboxPatch((.015,.015),.97,.24,boxstyle='round,pad=.008',facecolor='#F3F6F8',edgecolor=N,lw=.8,ls='--'))
ax.text(.045,.22,'Scene 0 historical snapshot retained',fontsize=10,fontweight='bold',va='top',color=B)
ax.text(.045,.165,'D0: wood proposed; R0: wood confirmed\nrecognition_status: accepted\ntask_status: pending',fontsize=9,va='top',linespacing=1.55,color='#526270')
for x in [.334,.665]:fig.add_artist(FancyArrowPatch((x-.01,.91),(x+.01,.91),transform=fig.transFigure,arrowstyle='-|>',mutation_scale=20,color='#354352'))
fig.text(.83,.19,'Current update: removed | task_status: completed',ha='center',fontsize=11,color=G)
fig.text(.83,.155,'No Scene 1–CONTAINS–O1 relation is added.',ha='center',fontsize=9.5,color='#526270')
for i,(kind,label) in enumerate([('category','WasteCategory'),('scene','Scene'),('object','ObjectInstance'),('event','Event')]):
 x=.11+i*.24;fig.add_artist(Circle((x,.105),.006,transform=fig.transFigure,color=colors[kind]));fig.text(x+.012,.105,label,va='center',fontsize=10)
fig.text(.5,.045,'D0: DetectionEvent; R0: VLMReviewEvent; T01: SceneTransitionEvent.\nIllustrative replay of current graph contracts. Historical evidence is retained; no robot execution is claimed.',ha='center',fontsize=9,color='#526270',linespacing=1.5)
save(fig,'01_KG历史与当前状态')

# 2. Updated reference-style dual-axis thresholds and frozen routing strip.
fig=plt.figure(figsize=(15.6,7.2));axs=[fig.add_axes([.06+i*.325,.39,.22,.47]) for i in range(3)]
fig.suptitle('验证集开发依据与冻结三阈值路由',fontsize=15,y=.97)
pub=read('public_source.csv');ax=axs[0]
xx=[float(r['threshold']) for r in pub];yy=[float(r['mask_recall_at_iou50'])*100 for r in pub]
ax.plot(xx,yy,'o-',c=B,lw=1.6,ms=4,label='GT定位召回率')
ax.axhline((19272-206)/20608*100,c=B,ls=':',lw=1)
ax.axvline(.02,c=O,ls='--',lw=1)
ax.scatter([.02],[yy[1]],s=55,c=G,zorder=5)
style(ax,'a  候选保留与定位覆盖','$T_p$','GT定位召回率 (%)')
ax.set(xticks=[.01,.02,.05,.1],ylim=(90,94.2))
ax.text(.048,93.4,'0.02：损失139个GT\n预算206个（1 pp）',fontsize=8.4,color=B)
tw=ax.twinx();tw.spines['right'].set_visible(True);tw.plot(xx,[int(r['candidates'])/1000 for r in pub],'s-',c=N,lw=1.2,ms=3.5);tw.set_ylabel('保留候选数（千）',color=N);tw.tick_params(axis='y',colors=N);tw.set_ylim(24,44)
high=[next(r for r in cal['grid'] if r['ta']==t) for t in [.7,.8,.85]]
mid=sorted([r for r in cal['grid'] if r['ta']==.8 and r['tr']<.8],key=lambda r:r['tr'])
for ax,rs,key,pr,nfield,tfield,col,title,xlabel in [(axs[1],high,'ta','high_precision','high_n','high_t',G,'b  直接接受分支','$T_a$'),(axs[2],mid,'tr','review_precision','review_n','review_t',V,'c  VLM同类确认分支','$T_r$（固定 $T_a$=0.80）')]:
 ax.plot([r[key] for r in rs],[r[pr]*100 for r in rs],'o-',c=col,lw=1.6,ms=4)
 ax.axhline(95,c=col,ls=':',lw=1);ax.axvline(.8 if key=='ta' else .4,c=O,ls='--',lw=1)
 for r in rs:ax.annotate(f"{r[tfield]}/{r[nfield]}",(r[key],r[pr]*100),xytext=(0,9),textcoords='offset points',ha='center',fontsize=8)
 ax.set(xticks=[r[key] for r in rs],ylim=(89,99))
 style(ax,title,xlabel,'条件接受精度 (%)')
 tw=ax.twinx();tw.spines['right'].set_visible(True);tw.plot([r[key] for r in rs],[r[nfield] for r in rs],'s-',c=N,lw=1.2,ms=3.5);tw.set_ylabel('定位有效的分支接受数',color=N,fontsize=9);tw.tick_params(axis='y',colors=N);tw.set_ylim(0,300 if key=='ta' else 160)
fig.text(.065,.285,'彩色圆点：左轴比例；灰色方点：右轴数量。b、c使用700项开发样本中的定位有效条件子集。',fontsize=10,color='#526270')
route=fig.add_axes([.065,.13,.91,.085]);route.set(xlim=(0,1),ylim=(0,1));route.axis('off')
for lo,hi,color,label in [(0,.02,'#CFD4D8',''),(.02,.4,'#F2DBAD','暂缓自动输出'),(.4,.8,'#C9DCEB','VLM Top-1同类才接受'),(.8,1,'#C5DED0','直接接受YOLO')]:
 route.add_patch(Rectangle((lo,0),hi-lo,1,color=color,lw=0));route.text((lo+hi)/2,.5,label,ha='center',va='center',fontsize=10)
for t,label in [(.02,'$T_p$=0.02'),(.4,'$T_r$=0.40'),(.8,'$T_a$=0.80')]:route.text(t,1.15,label,ha='center',fontsize=10);route.axvline(t,color=N,lw=.8)
fig.text(.065,.06,'[0, 0.02)：不保留。灰线不是第二种准确率；95%是开发点估计目标，非总体保证。',fontsize=9,color='#526270')
save(fig,'02_阈值双轴与路由')

# 3. Same sixty images; final-output Box matching only.
fig,axs=plt.subplots(1,2,figsize=(13,5.5));fig.subplots_adjust(left=.075,right=.98,top=.85,bottom=.25,wspace=.32)
colors2=[B,'#82A4BD','#335B7B',V,G]
for i,(D,M,T) in enumerate(agg['box']):
 x,y=T/1052*100,T/D*100;axs[0].scatter(x,y,s=70,c=colors2[i]);axs[0].annotate(f'M{i} ({x:.2f}, {y:.2f})',(x,y),xytext=(6,7),textcoords='offset points',fontsize=8.5)
axs[0].annotate('',xy=(848/1052*100,848/892*100),xytext=(887/1052*100,887/1006*100),arrowprops=dict(arrowstyle='->',color=G,lw=1.3))
axs[0].set(xlim=(65,97),ylim=(50,102));style(axs[0],'a  相同60图：最终输出的精度—召回','正确实例召回 T/1052 (%)','输出精度 T/D (%)')
ax=axs[1];un=[D-M for D,M,T in agg['box']];wrong=[M-T for D,M,T in agg['box']]
ax.barh(range(5),un,height=.45,color='#ADB9C3',label='未匹配GT的预测')
ax.barh(range(5),wrong,left=un,height=.45,color=O,label='匹配GT后类别错误')
for i,(u,w) in enumerate(zip(un,wrong)):
 if i<4:
  ax.text(u/2,i,str(u),ha='center',va='center',fontsize=9)
  ax.text(u+w/2,i,str(w),ha='center',va='center',fontsize=9)
  ax.text(u+w+13,i,f'合计 {u+w}',va='center',fontsize=9)
 else: ax.text(65,i,'29 + 15 = 44',va='center',fontsize=9)
ax.set(yticks=range(5),yticklabels=[f'M{i}' for i in range(5)],ylim=(4.6,-.6),xlim=(0,760));style(ax,'b  错误由哪两部分组成？','错误输出个数')
ax.legend(loc='upper center',bbox_to_anchor=(.5,-.16),ncol=2,frameon=False,fontsize=9)
fig.text(.075,.115,'M0：YOLO 0.25；M1：YOLO 0.02；M2：YOLO 0.40；M3：整图VLM；M4：三阈值确认。',fontsize=9)
fig.text(.075,.045,'D：输出数；M：几何匹配数；T：匹配且类别正确数。错误数 D−T = (D−M) + (M−T)。\n未匹配不全是背景误检，也可能涉及重复或定位偏差；本图不评价mask质量。',fontsize=9,color='#526270',linespacing=1.5)
save(fig,'03_整图精度与错误构成')

# 4. All panels share the same sixty images. No development-panel request chart.
rr=read('api_per_image.csv');req=read('api_requests.csv')
whole=np.array([float(r['whole']) for r in rr]);target=np.array([float(r['target']) for r in rr]);calls=np.array([int(r['calls']) for r in rr])
assert len(rr)==60 and sum(calls)==221
assert abs(whole.sum()-2208.17)<.02 and abs(target.sum()-1155.11)<.02
fig,axs=plt.subplots(1,3,figsize=(14.2,5.5),gridspec_kw={'width_ratios':[1.15,1.1,1]});fig.subplots_adjust(left=.06,right=.98,top=.80,bottom=.26,wspace=.36)
fig.suptitle('同一60图：实际API请求资源记录',fontsize=15,y=.96)
ax=axs[0];rng=np.random.default_rng(0)
for j,(vals,col) in enumerate([(whole,V),(target,G)],1):
 ax.scatter(j+rng.uniform(-.09,.09,60),vals,s=14,c=col,alpha=.7,zorder=2)
ax.boxplot([whole,target],positions=[1,2],widths=.27,showfliers=False,patch_artist=True,boxprops=dict(facecolor='#F1F3F4',alpha=.85,linewidth=1),medianprops=dict(color='#263747',lw=1.5),zorder=3)
ax.set(xticks=[1,2],xticklabels=['整图VLM','选择性复核'],ylim=(-7,205),xlim=(.55,2.45));style(ax,'a  每图请求时间的分布',y='累计API请求耗时 (s/图)')
for x,vals,col in [(1,whole,V),(2,target,G)]:ax.text(x,198,f'均值 {vals.mean():.2f}s\n中位数 {np.median(vals):.2f}s',ha='center',va='top',fontsize=8.5,color=col)
ax=axs[1];ax.scatter(whole,target,s=16+4*calls,c=G,alpha=.65,edgecolors='white',lw=.5);ax.plot([0,200],[0,200],'--',c=N,lw=1)
ax.set(xlim=(-3,200),ylim=(-3,200));style(ax,'b  相同图像的耗时配对','整图VLM (s/图)','选择性复核 (s/图)')
ax.text(7,163,'虚线下方：选择性复核更快\n点面积随目标请求数增大',fontsize=8.5,color='#526270')
ax=axs[2];inp=[];out=[];usage=[]
for task in ['whole','target']:
 subset=[r for r in req if ('whole' if r['task']=='whole' else 'target')==task]
 inp.append(sum(int(r['input_tokens']) for r in subset if r['input_tokens'])/60000)
 out.append(sum(int(r['output_tokens']) for r in subset if r['output_tokens'])/60000)
 usage.append(sum(bool(r['input_tokens']) for r in subset))
ax.bar([0,1],inp,width=.34,color=B,label='输入');ax.bar([0,1],out,bottom=inp,width=.34,color=V,label='输出')
for j in range(2):
 ax.text(j,inp[j]+out[j]+.14,f'{inp[j]+out[j]:.2f}',ha='center',fontsize=10)
 ax.text(j,inp[j]/2,f'{inp[j]:.2f}',ha='center',va='center',color='white',fontsize=9)
 ax.text(j,inp[j]+out[j]/2,f'{out[j]:.2f}',ha='center',va='center',color='white',fontsize=8.5)
ax.set(xticks=[0,1],xticklabels=['整图VLM\nusage 60/60','选择性复核\nusage 220/221'],ylim=(0,7.5),xlim=(-.6,1.6));style(ax,'c  已记录Token：输入与输出',y='千Token / 原图');ax.legend(frameon=False,fontsize=9,loc='upper left')
fig.text(.06,.13,'a：每组60个点；箱体为四分位距，须为1.5×IQR，全部离群点保留。b：每点是一张原图。',fontsize=9,color='#526270')
fig.text(.06,.045,'耗时为每图API请求时间之和，不含YOLO、裁剪及KG处理，不是端到端墙钟时间。\nc：选择性复核有1次usage缺失，未按0补齐；更少耗时并不意味着更少Token。',fontsize=9,color='#526270',linespacing=1.5)
save(fig,'04_API耗时与Token')
stats={'images':60,'whole_seconds_sum':float(whole.sum()),'target_seconds_sum':float(target.sum()),'whole_median':float(np.median(whole)),'target_median':float(np.median(target)), 'target_faster_images':int(sum(target<whole)),'no_target_call_images':int(sum(calls==0)),'input_k_per_image':inp,'output_k_per_image':out,'usage_recorded':usage,'error_counts':{'unmatched':un,'wrong_class':wrong},'graph_relations_checked':checked}
(P/'data/derived_statistics.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2),encoding='utf8')
assert un==[144,554,83,100,29] and wrong==[50,74,36,103,15]
qa={'data_assertions':'passed','figures':4,'visual_QA':'pending','sha256':{f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in (P/'data').iterdir()}}
(P/'QA.json').write_text(json.dumps(qa,ensure_ascii=False,indent=2),encoding='utf8')
print('Four figures exported; data checks passed.')
