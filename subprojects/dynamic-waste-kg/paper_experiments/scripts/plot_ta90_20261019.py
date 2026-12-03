"""Python figure contract: show risk/coverage trade-offs, never hide rejected outputs."""
from pathlib import Path
import json,sys,csv
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from PIL import Image,ImageDraw,ImageFont
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'artifacts/ta90_analysis_20261019';FIG=OUT/'figures';FIG.mkdir(exist_ok=True)
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def export(fig,n):
    for ext in ['png','pdf','svg']:fig.savefig(FIG/f'{n}.{ext}',dpi=450)
    fig.savefig(FIG/f'{n}_preview.png',dpi=140);plt.close(fig)
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':8,'svg.fonttype':'none','pdf.fonttype':42,'axes.spines.top':False,'axes.spines.right':False})
val=load(OUT/'validation.json')
fig,axs=plt.subplots(1,2,figsize=(7.3,3.1),layout='constrained');x=[r['ta'] for r in val['census']]
axs[0].plot(x,[100*r['precision'] for r in val['census']],'-o',color='#4d7796');axs[0].axhline(95,ls='--',color='gray',lw=.8)
for r in val['census']:axs[0].annotate(f"{r['a']}/{r['N']}",(r['ta'],100*r['precision']),xytext=(0,7),textcoords='offset points',fontsize=6,ha='center')
axs[0].set(xlabel='Direct-accept threshold Ta',ylabel='Correct / accepted (%)',ylim=(85,102),title='Full public validation candidates')
axs[1].plot(x,[r['N'] for r in val['census']],'-o',color='#4d7796',label='Directly accepted')
axs[1].plot(x,[r['b'] for r in val['census']],'-s',color='#a56d6b',label='Wrong direct outputs')
axs[1].set(xlabel='Direct-accept threshold Ta',ylabel='Candidate count',title='Reliability and bypass volume');axs[1].legend(fontsize=7)
for ax in axs:ax.axvline(.9,ls=':',color='#467d62');ax.grid(alpha=.15)
export(fig,'ta_selection')
fig,axs=plt.subplots(1,2,figsize=(7.3,3),layout='constrained')
for scope,label,color in [('all','All routed candidates','#4d7796'),('localized','Localization-valid diagnostic','#8c6ea2')]:
    rs=[r for r in val['scans'] if r['scope']==scope and r['ta']==.9]
    axs[0].plot([r['tr'] for r in rs],[100*r['precision'] for r in rs],'-o',label=label,color=color)
    axs[1].plot([r['tr'] for r in rs],[r['a'] for r in rs],'-o',label=label,color=color)
axs[0].set(xlabel='Review lower bound Tr',ylabel='Accepted precision (%)',ylim=(0,104));axs[0].legend(fontsize=7)
axs[1].set(xlabel='Review lower bound Tr',ylabel='Correct accepted (count)')
for ax in axs:ax.axvline(.4,ls=':',color='gray');ax.grid(alpha=.15)
fig.suptitle('Validation panel: Ta = 0.90; Tr = 0.40 is retained, not uniquely optimal',fontsize=9)
export(fig,'tr_validation')
if '--val-only' in sys.argv:sys.exit()
same=load(ROOT/'artifacts/whole_target_ta90_20261019/result.json');test=load(OUT/'test600.json') if (OUT/'test600.json').exists() else None
methods=['M0_0.25','M1_whole_VLM','M2_selective'];names=['YOLO conf 0.25','Whole-image VLM','Selective YOLO + VLM'];colors=['#7194b1','#a38abb','#6a9e8a']
fig,ax=plt.subplots(figsize=(7.3,3.4),layout='constrained');x=np.arange(3)
for offset,metric,label,alpha in [(-.18,'output_precision','Output precision',1),(.18,'correct_recognition_recall','Correct-recognition recall',.45)]:
    values=[100*same['common_box_results']['all'][m][metric]['value'] for m in methods]
    bars=ax.bar(x+offset,values,.36,color=colors,alpha=alpha,label=label)
    for b,v in zip(bars,values):ax.text(b.get_x()+b.get_width()/2,v+1,f'{v:.2f}',ha='center',fontsize=8)
ax.set_xticks(x,names);ax.set(ylim=(0,113),ylabel='Percent (%)',title='Same 60 images / 1,052 GT instances / unified box IoU50');ax.legend(fontsize=7,loc='upper left');ax.grid(axis='y',alpha=.12)
export(fig,'same60_comparison')
curve=[]
for label,rows in [('same60',[r for r in same['candidates'] if r['vlm_required']])]+([('test600',test['rows'])] if test else []):
    fig,axs=plt.subplots(1,2,figsize=(7.3,3.2),layout='constrained')
    for ax,loc in zip(axs,[False,True]):
        pool=[r for r in rows if not loc or r['localized']]
        for policy,color in [('YOLO confidence','#4d7796'),('VLM confirmation','#8c6ea2')]:
            rank=sorted([r for r in pool if policy=='YOLO confidence' or r['accepted']],key=lambda r:(-r['confidence'],r['id']))
            n=np.arange(1,len(rank)+1);good=np.cumsum([r['correct'] for r in rank]);risk=(n-good)/n;coverage=n/len(pool)
            ax.plot(100*coverage,100*risk,color=color,label=policy,lw=1)
            curve.extend(dict(panel=label,localized=loc,policy=policy,accepted=int(nn),correct=int(gg),N=len(pool),risk=float(rr),coverage=float(cc)) for nn,gg,rr,cc in zip(n,good,risk,coverage))
            if policy=='VLM confirmation':ax.scatter([100*coverage[-1]],[100*risk[-1]],marker='*',s=80,color=color,zorder=5)
        ax.set(xlabel='Accepted coverage (%)',ylabel='Accepted error risk (%)',xlim=(0,103),ylim=(0,105),title=f'{"Localization-valid" if loc else "All called"} candidates (n={len(pool)})');ax.grid(alpha=.15)
    axs[0].legend(fontsize=7,loc='lower right');export(fig,label+'_risk_coverage')
with (FIG/'risk_curve_source.csv').open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.DictWriter(f,fieldnames=list(curve[0]));w.writeheader();w.writerows(curve)
# Existing image selections are retained; masks and classes are unmodified.
source=(ROOT/'paper_experiments/scripts/plot_whole_target_ablation_20261016.py').read_text(encoding='utf-8')
exec(compile(source[source.index('palette={'):source.index("atlas=OUT/'image_comparisons'")],'existing_render_helpers','exec'),globals())
details=load(ROOT/'artifacts/whole_target_ta90_20261019/visualization_data.json')
atlas=OUT/'image_comparisons';atlas.mkdir(exist_ok=True)
chosen=['I001','I023','I046','I049']
for row in details:
    with Image.open(row['image']) as im:original=im.convert('RGB');rw,rh=im.size;original.thumbnail((1600,1200),Image.Resampling.LANCZOS)
    original.info.update(raw_w=rw,raw_h=rh);m=row['methods']
    panels=[panel(original,m[k],kind,f'{name} | n={len(m[k])}') for k,kind,name in zip(methods,['mask','box','mask'],names)]
    W,H=panels[0].size;canvas=Image.new('RGB',(3*W+24,H+48),'white')
    ImageDraw.Draw(canvas).text((12,8),f'{row["id"]} | GT={len(row["gt"])} | Tp=0.02 Tr=0.40 Ta=0.90',font=font(25),fill='black')
    for j,p in enumerate(panels):canvas.paste(p,(j*(W+12),48))
    canvas.save(atlas/f'{row["id"]}.png')
    if row['id'] in chosen:canvas.save(FIG/f'example_{row["id"]}.png')
(atlas/'index.html').write_text('<meta charset="utf-8"><h1>Ta 0.90 同图三方案</h1>'+''.join(f'<h2>{r["id"]}</h2><img style="width:100%" src="{r["id"]}.png">' for r in details),encoding='utf-8')
