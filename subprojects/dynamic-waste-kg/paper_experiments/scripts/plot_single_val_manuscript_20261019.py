"""Publication figures from the single original val sample and frozen test sample."""
from pathlib import Path
import json, csv
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from analyze_whole_target_ablation_20261016 import matched_retention
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'artifacts/single_val_manuscript_20261019'; FIG=OUT/'figures'; FIG.mkdir(exist_ok=True)
val=json.loads((OUT/'analysis.json').read_text(encoding='utf8'))
test=json.loads((ROOT/'artifacts/ta80_revision_20261019/test400.json').read_text(encoding='utf8'))
plt.rcParams.update({'font.family':'sans-serif','font.sans-serif':['Microsoft YaHei','DejaVu Sans'],
    'font.size':9,'axes.titlesize':10,'axes.spines.top':False,'axes.spines.right':False,
    'axes.linewidth':.7,'svg.fonttype':'none','pdf.fonttype':42,'legend.frameon':False})
B,P,G='#376C95','#8C649D','#398065'
def save(fig,name):
    for ext in ('png','pdf','svg'):fig.savefig(FIG/f'{name}.{ext}',dpi=600,bbox_inches='tight',facecolor='white')
    fig.savefig(FIG/f'{name}_preview.png',dpi=140,bbox_inches='tight',facecolor='white');plt.close(fig)
def curves(pool,vlm):
    ordered=sorted([r for r in pool if not vlm or r['accepted']],key=lambda r:(-r['confidence'],r['id']))
    y=np.cumsum([int(r['correct']) for r in ordered]); n=np.arange(1,len(ordered)+1); b=n-y
    return n/len(pool)*100,b/n*100,y/sum(r['correct'] for r in pool)*100,b
def risk_figure(rows,name,title):
    fig,axs=plt.subplots(2,2,figsize=(8.0,6.6),layout='constrained')
    raw=[]
    for j,pool in enumerate([rows,[r for r in rows if r['localized']]]):
        top,bot=axs[0,j],axs[1,j]
        z=matched_retention(pool,[r['accepted'] for r in pool]); y=z['same_correct_retention_yolo']
        for vlm,color,label in [(False,B,'YOLO置信度筛选'),(True,P,'YOLO + VLM同类确认')]:
            cov,risk,ret,wrong=curves(pool,vlm)
            top.plot(cov,risk,color=color,lw=1.4,label=label)
            bot.step(np.r_[0,ret],np.r_[0,wrong],where='post',color=color,lw=1.4)
            raw += [dict(scope='all' if j==0 else 'localized',method='VLM' if vlm else 'YOLO',
                coverage=float(c),risk=float(k),correct_retention=float(t),wrong=int(w)) for c,k,t,w in zip(cov,risk,ret,wrong)]
        top.scatter(z['coverage']*100,z['risk']*100,marker='*',s=140,color=P,zorder=5)
        top.annotate(f"固定规则：{z['b']}/{z['accepted']}错误",(z['coverage']*100,z['risk']*100),
            xytext=(0,-28 if j==0 else 15),textcoords='offset points',ha='center',fontsize=8)
        x=z['correct_retention']*100
        bot.plot([x,x],[z['b'],y['b']],ls='--',lw=1,color='#9299a3')
        bot.scatter([x,x],[y['b'],z['b']],c=[B,P],s=[48,25],zorder=5)
        # Different marker sizes retain visibility even for exact equality.
        bot.text(.04,.96,f"同样保留正确：{z['a']}/{z['a']+z['c']}\n错误输出：{y['b']}（YOLO）vs {z['b']}（VLM）",
                 transform=bot.transAxes,va='top',fontsize=8)
        top.set(title=('a  全部中置信候选' if j==0 else 'b  离线定位有效子集')+f"（n={len(pool)}）",
            xlabel='自动接受覆盖率 / %',ylabel='接受错误风险 / %',xlim=(0,102),ylim=(0,None))
        bot.set(title='c  同正确保留率比较' if j==0 else 'd  同正确保留率比较',xlabel='正确保留率 / %',
                ylabel='错误输出 / 个',xlim=(0,102),ylim=(0,None))
        for a in [top,bot]: a.grid(alpha=.16);a.set_axisbelow(True)
    axs[0,0].legend(loc='lower right',fontsize=8)
    fig.suptitle(title,fontsize=11)
    save(fig,name)
    with (OUT/f'{name}_curves.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=raw[0]);w.writeheader();w.writerows(raw)

risk_figure([r for r in val['rows'] if .4<=r['confidence']<.8],'val_risk_coverage','验证集开发样本：同一批700项中的复核分支')
risk_figure(test['rows'],'test_risk_coverage','公开测试样本：固定三阈值后的复核分支')

c1,c2=val['costs']['R1'],val['costs']['R2']
fig,axs=plt.subplots(1,3,figsize=(8.0,3.0),layout='constrained')
for a,field,unit,title in zip(axs,['required_requests','summed_request_seconds_not_wall_time','known_total_tokens'],
                            [1,60,1000],['a  API请求次数','b  累计请求时间 / min','c  已记录token / 千']):
    vals=[0,c1[field]/unit,c2[field]/unit]
    a.bar(['R0\n纯YOLO','R1\n全量复核','R2\n三阈值'],vals,color=['#aab6c3',B,P],width=.6)
    for x,y in enumerate(vals):a.text(x,y+max(vals)*.025,f'{y:.0f}' if field=='required_requests' else f'{y:.2f}',ha='center',fontsize=8)
    a.set(title=title,ylim=(0,max(vals)*1.24));a.grid(axis='y',alpha=.15);a.set_axisbelow(True)
    a.text(.96,.92,f"减少{100*(1-c2[field]/c1[field]):.2f}%",transform=a.transAxes,ha='right',color=P,fontsize=8)
save(fig,'val_routing_cost')

fig,axs=plt.subplots(1,2,figsize=(8.0,3.3),layout='constrained')
for ax,z,title in [(axs[0],val['medium']['localized'],'a  val定位有效：n=203'),
                    (axs[1],matched_retention([r for r in test['rows'] if r['localized']],[r['accepted'] for r in test['rows'] if r['localized']]),'b  test定位有效：n=237')]:
    ax.imshow([[1,0],[0,1]],cmap=matplotlib.colors.ListedColormap(['#fbe6d3','#dceee6']),vmin=0,vmax=1)
    for (x,y,k,label) in [(0,0,'a','正确接受'),(1,0,'b','错误接受'),(0,1,'c','正确暂缓'),(1,1,'d','错误拦截')]:
        ax.text(x,y,f"{label}\n{z[k]}",ha='center',va='center',fontsize=12)
    ax.set(title=title,xticks=[0,1],xticklabels=['原YOLO正确','原YOLO错误'],yticks=[0,1],yticklabels=['接受','暂缓'])
    ax.tick_params(length=0)
save(fig,'conditional_counts')
print('Saved four figure sets and two curve-source tables:',FIG)
