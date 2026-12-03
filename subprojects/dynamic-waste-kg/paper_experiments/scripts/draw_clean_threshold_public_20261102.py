from pathlib import Path
import json,csv,shutil
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'paper_experiments/figure_packages/F4_clean_public_20261102'
OUT.mkdir(parents=True,exist_ok=True)
cal=json.loads((ROOT/'artifacts/joint_threshold_revision_20261019/calibration.json').read_text(encoding='utf8'))
with (ROOT/'artifacts/waste10_full_C_validation_thresholds_20260923/public_threshold_curve.csv').open(encoding='utf-8-sig') as f: rows=[r for r in csv.DictReader(f) if float(r['threshold'])<=.1]
plt.rcParams.update({'font.family':'Microsoft YaHei','font.size':10,'axes.titlesize':11,'axes.labelsize':11,'xtick.labelsize':9,'ytick.labelsize':9,'axes.spines.top':False,'axes.spines.right':False,'axes.linewidth':.8,'pdf.fonttype':42,'svg.fonttype':'none','axes.unicode_minus':False})
blue='#3F72A1';green='#4D927F';red='#BE625C';gray='#7C8793'
fig,axs=plt.subplots(2,2,figsize=(10,7.4));fig.subplots_adjust(left=.09,right=.92,bottom=.09,top=.90,wspace=.29,hspace=.40)
fig.suptitle('三阈值的顺序确定：定位覆盖约束、直接接受可靠性与目标级复核',fontsize=12.5,y=.972)
a,b,c,d=axs.flat
for ax in axs.flat:ax.grid(axis='y',c='#E8EDF1',lw=.75);ax.set_axisbelow(True)
x=[float(r['threshold']) for r in rows];y=[100*float(r['mask_recall_at_iou50']) for r in rows]
a.plot(x,y,'o-',c=blue,lw=1.8,ms=5)
budget=(19272-206)/20608*100
a.axhline(budget,c=gray,ls='--',lw=1)
a.axvline(.02,c=red,ls=':',lw=1.3)
a.annotate('$T_p$ = 0.02\n损失139个GT（0.674 pp）\n候选减少11.98%',xy=(.02,y[1]),xytext=(.038,93.25),arrowprops=dict(arrowstyle='->',color=red,lw=.9),fontsize=8.8,color=red)
a.text(.064,budget+.08,'1 pp 损失预算',fontsize=8,color=gray)
a.set(xlim=(.006,.104),ylim=(90.3,94.1),xticks=[.02,.04,.06,.08,.10],xlabel='候选入口 $T_p$',ylabel='Mask IoU≥0.50 定位召回率 (%)',title='a  候选阈值：公开验证集定位覆盖')
high=[next(r for r in cal['grid'] if r['ta']==v) for v in [.7,.8,.85]]
b.plot([r['ta'] for r in high],[r['high_precision']*100 for r in high],'o-',c=blue,lw=1.8,ms=5)
b.axhline(95,c=gray,ls='--',lw=1);b.axvline(.8,c=red,ls=':',lw=1.3)
for r in high:b.annotate(f"{100*r['high_precision']:.2f}%",xy=(r['ta'],100*r['high_precision']),xytext=(0,9),textcoords='offset points',ha='center',fontsize=8.5)
b.annotate('首个达标下限\n$T_a$ = 0.80',xy=(.8,100*high[1]['high_precision']),xytext=(.748,97.10),arrowprops=dict(arrowstyle='->',color=red,lw=.9),fontsize=8.8,color=red)
b.set(xlim=(.693,.86),ylim=(91.8,98.0),xticks=[.7,.8,.85],xlabel='$T_a$',ylabel='高分支条件接受精度 (%)',title='b  直接接受阈值：高分支可靠性')
mid=sorted([r for r in cal['grid'] if r['ta']==.8 and r['tr']<.8],key=lambda r:r['tr'])
c.plot([r['tr'] for r in mid],[100*r['review_precision'] for r in mid],'o-',c=green,lw=1.8,ms=5)
c.axhline(95,c=gray,ls='--',lw=1);c.axvline(.4,c=red,ls=':',lw=1.3)
for r in mid:c.annotate(f"{100*r['review_precision']:.2f}%",xy=(r['tr'],100*r['review_precision']),xytext=(0,9),textcoords='offset points',ha='center',fontsize=8.5)
c.annotate('首个达标下界\n$T_r$ = 0.40',xy=(.4,105/110*100),xytext=(.44,98.1),arrowprops=dict(arrowstyle='->',color=red,lw=.9),fontsize=8.8,color=red)
c.set(xlim=(.28,.72),ylim=(89.2,100),xticks=[.3,.4,.5,.6,.7],xlabel='$T_r$（固定 $T_a$ = 0.80）',ylabel='同类确认条件接受精度 (%)',title='c  复核下界：同类确认可靠性')
grid=[r for r in cal['grid'] if r['ta']<=.85 and r['high_n'] and r['review_n']]
sc=d.scatter([r['combined']['coverage']*100 for r in grid],[r['combined']['precision']*100 for r in grid],c=[r['all_calls'] for r in grid],cmap='viridis',vmin=100,vmax=600,s=46,edgecolors='white',linewidths=.6,zorder=3)
chosen=cal['chosen'];xx=chosen['combined']['coverage']*100;yy=chosen['combined']['precision']*100
d.scatter([xx],[yy],marker='*',s=160,c=red,edgecolors='white',linewidths=.7,zorder=5)
d.annotate('0.40 / 0.80\n精度95.39%，覆盖69.12%\n调用400次',xy=(xx,yy),xytext=(41,94.05),va='top',arrowprops=dict(arrowstyle='->',color=red,lw=.9),fontsize=8.4,color=red)
old=next(r for r in grid if r['tr']==.8 and r['ta']==.85)
d.annotate('窄区间0.80 / 0.85',xy=(old['combined']['coverage']*100,old['combined']['precision']*100),xytext=(46,97.05),arrowprops=dict(arrowstyle='->',color=gray,lw=.8),fontsize=8.2,color=gray)
d.set(xlim=(35,84),ylim=(92.5,97.5),xlabel='定位有效子集的接受覆盖率 (%)',ylabel='定位有效子集的接受精度 (%)',title='d  精度、覆盖与调用量的取舍')
cax=fig.add_axes([.935,.09,.014,.337]);cb=fig.colorbar(sc,cax=cax);cb.set_label('700项开发面板中的请求数',fontsize=9);cb.ax.tick_params(labelsize=8)
for ext in ['png','pdf','svg']:fig.savefig(OUT/f'图4_简洁公开验证版.{ext}',dpi=400,facecolor='white')
fig.savefig(OUT/'preview.png',dpi=150,facecolor='white');plt.close(fig)
with (OUT/'public_source.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
(OUT/'calibration.json').write_text(json.dumps(cal,ensure_ascii=False,indent=2),encoding='utf8')
print('done')
