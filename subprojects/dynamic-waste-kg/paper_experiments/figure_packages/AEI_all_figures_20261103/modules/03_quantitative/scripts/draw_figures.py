"""Run from any directory: python draw_figures.py. Source data are packaged locally."""
from pathlib import Path
import json,csv
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
ROOT=Path(__file__).resolve().parents[1]
plt.rcParams.update({'font.family':'Microsoft YaHei','font.size':9,'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42,'svg.fonttype':'none','axes.unicode_minus':False,'figure.facecolor':'white'})
B='#47759A';V='#8965A4';G='#438E80';O='#CA8267';GRAY='#AEB9C2'
def save(fig,name):
 for ext in ['svg','pdf','png']:fig.savefig(ROOT/'figures'/f'{name}.{ext}',dpi=350,bbox_inches='tight',facecolor='white')
 plt.close(fig)
def read(name):
 with (ROOT/'data'/name).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def panel(ax,title,x=None,y=None):
 ax.set_title(title,loc='left',fontweight='bold',pad=12)
 if x:ax.set_xlabel(x)
 if y:ax.set_ylabel(y)
 ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True)
def create(w=10,h=6,shape=(1,2)):return plt.subplots(*shape,figsize=(w,h),layout='constrained')
data={'front_end':{'public':[70.81,26.74,68.52],'lab':[30.65,89.25,92.37]},'tp':[.01,.02,.03,.04,.05],'candidate_counts':[40245,35424,32982,31481,30303],'loss':[0,139,220,285,356],'ta':[.7,.8,.85],'ta_counts':[[221,239],[164,172],[85,88]],'tr':[.3,.4,.5,.6,.7],'tr_counts':[[118,126],[105,110],[80,85],[64,69],[37,41]],'box':[[1106,962,912],[1566,1012,938],[1006,923,887],[926,826,723],[892,863,848]],'fixed_mask_flow':[[65,37,835],[495,77,57]]}
data = json.loads((ROOT/'data/aggregate_values.json').read_text(encoding='utf8'))
fig,ax=plt.subplots(figsize=(8,4),layout='constrained')
for vals,off,col,label in [(data['front_end']['public'],-.10,B,'公开test · 838图'),(data['front_end']['lab'],.10,G,'实验室test · 36图')]:
 ax.scatter(np.arange(3)+off,vals,s=65,color=col,label=label,zorder=3)
 for j,v in enumerate(vals):ax.text(j+off,v+3,f'{v:.2f}',ha='center',color=col)
ax.set(xticks=range(3),xticklabels=['A 公开训练','B 实验室微调','C 混合回放'],ylim=(0,106))
panel(ax,'两域适配表现支持选用C作为固定前端',y='Mask mAP50–95 (%)');ax.legend(loc='lower right');save(fig,'F3_frontend')
fig,axs=create(11,7,(2,2))
for ax,vals,title,y in [(axs[0,0],data['candidate_counts'],'a 公开val · 候选负载','候选数量'),(axs[0,1],data['loss'],'b 公开val · 定位覆盖预算','相对入口0.01新增损失的GT数')]:
 ax.plot(data['tp'],vals,'o-',color=B);ax.scatter([.02],[vals[1]],color=G,s=85,zorder=4)
 for x,v in zip(data['tp'],vals):ax.annotate(str(v),(x,v),xytext=(0,8),textcoords='offset points',ha='center')
 ax.margins(y=.22);ax.set_xticks(data['tp']);panel(ax,title,'候选入口 $T_p$',y)
axs[0,1].axhline(206,color=O,ls='--',label='预算206项 = floor(20608×1%)');axs[0,1].legend(loc='upper left',fontsize=8)
for ax,x,counts,title,xlabel,idx in [(axs[1,0],data['ta'],data['ta_counts'],'c 定位有效开发子集 · 高分分支','直接接受下限 $T_a$',1),(axs[1,1],data['tr'],data['tr_counts'],'d 定位有效开发子集 · 固定 $T_a$=0.80','复核下限 $T_r$',1)]:
 y=[100*a/n for a,n in counts];ax.plot(x,y,'o-',color=V);ax.axhline(95,color=GRAY,ls='--');ax.scatter(x[idx],y[idx],s=95,color=G,zorder=4)
 for xx,yy,(a,n) in zip(x,y,counts):ax.annotate(f'{a}/{n}\n{yy:.2f}%',(xx,yy),xytext=(0,10),textcoords='offset points',ha='center',fontsize=8)
 ax.set_ylim(88,100);ax.set_xticks(x);panel(ax,title,xlabel,'条件接受精度 (%)')
save(fig,'F4_thresholds')
rows=read('test400.csv')
for r in rows:
 for k in ['localized','correct','accepted']:r[k]=int(r[k])
 r['confidence']=float(r['confidence'])
assert len(rows)==400 and sum(r['accepted'] for r in rows)==194
fig,axs=create(11,7.5,(2,2))
curves=[]
for ax,rr,title in [(axs[0,0],rows,'a Test400 · 全部候选 N=400'),(axs[0,1],[r for r in rows if r['localized']],'b Test400 · 定位有效子集 N=237')]:
 for selected,col,label in [(rr,B,'仅YOLO分数'),([r for r in rr if r['accepted']],V,'同类确认后按YOLO分数')]:
  xs=[];ys=[]
  for t in sorted({r['confidence'] for r in selected},reverse=True):
   a=[r for r in selected if r['confidence']>=t];xs.append(100*len(a)/len(rr));ys.append(100*sum(not r['correct'] for r in a)/len(a))
   curves.append({'panel':title,'method':label,'threshold':t,'coverage':xs[-1],'risk':ys[-1]})
  ax.plot(xs,ys,color=col,lw=1.4,label=label)
  if col==V:ax.scatter(xs[-1],ys[-1],marker='*',s=140,color=V,zorder=5);ax.annotate(f'{sum(not r["correct"] for r in selected)}/{len(selected)} 错误',(xs[-1],ys[-1]),xytext=(7,8),textcoords='offset points',fontsize=8)
 ax.set(xlim=(0,102),ylim=(0,100));panel(ax,title,'接受覆盖率 (%)','接受错误率 (%)')
axs[0,0].legend(fontsize=7,loc='upper right')
ax=axs[1,0]
for y,a,b,label in [(1,69,72,'完整400项'),(0,18,8,'定位有效237项')]:
 ax.plot([a,b],[y,y],color=GRAY,lw=3);ax.scatter(a,y,color=B,s=65);ax.scatter(b,y,color=V,s=65)
 ax.annotate(str(a),(a,y),xytext=(-4,10),textcoords='offset points',ha='center',color=B);ax.annotate(str(b),(b,y),xytext=(4,-18),textcoords='offset points',ha='center',color=V)
ax.set(yticks=[0,1],yticklabels=['定位有效237项','完整400项'],xlim=(0,85),ylim=(-.6,1.6));panel(ax,'c 同样保留122项正确 · 错误数量','错误接受数')
ax=axs[1,1]
for y,vals in [(1,[122,8,64]),(0,[122,8,0])]:
 left=0
 for v,c in zip(vals,[G,O,GRAY]):
  ax.barh(y,v,left=left,color=c,height=.46)
  if v:ax.text(left+v/2,y,str(v),ha='center',va='center',fontsize=9)
  left+=v
ax.set(yticks=[0,1],yticklabels=['定位有效：130项','全部接受：194项'],xlim=(0,205));panel(ax,'d 冻结规则的接受构成','候选数')
ax.legend([plt.Rectangle((0,0),1,1,color=c) for c in [G,O,GRAY]],['正确','定位有效但错类','定位配对无效'],fontsize=7,loc='lower center',bbox_to_anchor=(.5,-.32),ncol=2)
save(fig,'F5_test_confirmation')
with (ROOT/'data/risk_curve_points.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(curves[0]));w.writeheader();w.writerows(curves)
fig,axs=create(11,4.6)
cols=[B,'#82A4BD','#335B7B',V,G]
for i,(D,M,T) in enumerate(data['box']):
 p=100*T/D;r=100*T/1052;axs[0].scatter(r,p,s=100,color=cols[i]);axs[0].annotate(f'M{i} ({r:.2f}, {p:.2f})',(r,p),xytext=(3,9),textcoords='offset points',fontsize=8)
axs[0].annotate('',xy=(100*848/1052,100*848/892),xytext=(100*887/1052,100*887/1006),arrowprops=dict(arrowstyle='->',color=G,lw=1.5))
axs[0].set(xlim=(65,98),ylim=(50,105));panel(axs[0],'a 60图 · 最终输出Box评价','正确实例召回 Rout (%)','输出精度 Pout (%)')
axs[0].text(.04,.05,'M2→M4：精度 +6.90个百分点\n召回 −3.71个百分点',transform=axs[0].transAxes,fontsize=9)
un=[D-M for D,M,T in data['box']];cl=[M-T for D,M,T in data['box']]
axs[1].bar(range(5),un,color=GRAY,label='未匹配预测 D−M');axs[1].bar(range(5),cl,bottom=un,color=O,label='匹配后错类 M−T')
for i,(a,b) in enumerate(zip(un,cl)):axs[1].text(i,a+b+9,str(a+b),ha='center')
axs[1].set(xticks=range(5),xticklabels=['M0','M1','M2','M3','M4'],ylim=(0,720));panel(axs[1],'b 相同60图 · 错误输出构成',y='错误预测数');axs[1].legend(fontsize=8)
save(fig,'F6_five_methods')
fig,axs=create(11,4.5)
ax=axs[0]
for y,vals in [(1,data['fixed_mask_flow'][0]),(0,data['fixed_mask_flow'][1])]:
 left=0
 for v,col in zip(vals,[GRAY,V,G]):
  ax.barh(y,v,left=left,color=col,height=.46);ax.text(left+v/2,y,str(v),ha='center',va='center',fontsize=8);left+=v
ax.set(yticks=[0,1],yticklabels=['原错误 629项','原正确 937项'],xlim=(0,1000));panel(ax,'a 固定1566项Mask配对 · 去向分解','候选数')
ax.legend([plt.Rectangle((0,0),1,1,color=c) for c in [GRAY,V,G]],['低分暂缓','VLM额外暂缓','最终接受'],loc='upper center',bbox_to_anchor=(.5,-.20),ncol=3,fontsize=8)
ax=axs[1];mat=np.array([[78,37],[29,77]])
ax.imshow(mat,cmap='Blues',vmin=0,vmax=100,aspect='auto')
for (i,j),v in np.ndenumerate(mat):ax.text(j,i,str(v),ha='center',va='center',fontsize=22,color='white' if v>65 else '#203747')
ax.set(xticks=[0,1],xticklabels=['同类确认接受','暂缓'],yticks=[0,1],yticklabels=['原正确：115','原错误：106']);ax.set_title('b 221项实际复核 · 正确性×采用决策',loc='left',fontweight='bold',pad=12);ax.grid(False)
save(fig,'F7_fixed_candidate_flow')
req=read('api_requests.csv');groups={}
for r in req:
 r['seconds']=float(r['seconds']);groups.setdefault(r['image'],{'whole':0.,'target':0.,'calls':0})
 k='whole' if r['task']=='whole' else 'target';groups[r['image']][k]+=r['seconds'];groups[r['image']]['calls']+=int(k=='target')
assert len(groups)==60
whole=np.array([x['whole'] for x in groups.values()]);target=np.array([x['target'] for x in groups.values()])
assert abs(whole.sum()-2208.17)<.02 and abs(target.sum()-1155.11)<.02
with (ROOT/'data/api_per_image.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=['image','whole','target','calls']);w.writeheader();w.writerows(dict(image=k,**v) for k,v in groups.items())
fig,axs=create(11,7,(2,2));ax=axs[0,0]
ax.boxplot([whole,target],tick_labels=['整图VLM','选择性方案'],showfliers=False,patch_artist=True,boxprops=dict(facecolor='#E4E9ED'),medianprops=dict(color='black'))
rng=np.random.default_rng(0)
for i,(vals,col) in enumerate([(whole,V),(target,G)],1):ax.scatter(i+rng.uniform(-.1,.1,len(vals)),vals,s=12,color=col,alpha=.65)
panel(ax,'a 同一60图 · 每图API请求累计时间',y='累计请求耗时 (s)')
ax=axs[0,1];ax.scatter(whole,target,s=[18+4*x['calls'] for x in groups.values()],color=G,alpha=.7,edgecolors='white');lim=max(max(whole),max(target))*1.05;ax.plot([0,lim],[0,lim],'--',color=GRAY);ax.set(xlim=(0,lim),ylim=(0,lim));panel(ax,'b 逐图配对 · 点面积随目标调用数增加','整图VLM累计请求耗时 (s)','选择性累计请求耗时 (s)')
ax=axs[1,0];inp=[];out=[]
for iswhole in [True,False]:
 rr=[r for r in req if (r['task']=='whole')==iswhole];inp.append(sum(int(r['input_tokens']) for r in rr if r['input_tokens'])/60000);out.append(sum(int(r['output_tokens']) for r in rr if r['output_tokens'])/60000)
ax.bar([0,1],inp,color=B,label='输入');ax.bar([0,1],out,bottom=inp,color=V,label='输出')
for i in range(2):ax.text(i,inp[i]+out[i]+.15,f'{inp[i]+out[i]:.2f}',ha='center')
ax.set(xticks=[0,1],xticklabels=['整图VLM\nusage 60/60','选择性方案\nusage 220/221'],ylim=(0,8));panel(ax,'c 相同60图 · 已记录Token / 图',y='千Token / 图');ax.legend()
ax=axs[1,1];ax.barh([1,0],[700,400],color=[V,G]);ax.text(700,1,' 700',va='center');ax.text(400,0,' 400',va='center');ax.set(yticks=[0,1],yticklabels=['R2 三阈值','R1 全量目标复核'],xlim=(0,840));panel(ax,'d 另一比较：700项开发候选','API请求数');ax.text(.55,.14,'减少42.86%',transform=ax.transAxes,color=G,fontweight='bold')
save(fig,'F8_api_resources')
print('Six figures exported: PNG, SVG, PDF. All numeric assertions passed.')
