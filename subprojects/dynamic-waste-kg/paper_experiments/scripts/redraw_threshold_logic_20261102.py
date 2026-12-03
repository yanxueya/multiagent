from pathlib import Path
import json,csv,hashlib
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'paper_experiments/figure_packages/F4_threshold_logic_20261102'
OUT.mkdir(parents=True,exist_ok=True)
calfile=ROOT/'artifacts/joint_threshold_revision_20261019/calibration.json'
cal=json.loads(calfile.read_text(encoding='utf8'))
source=ROOT/'artifacts/waste10_full_C_validation_thresholds_20260923'
def read(p):
 with p.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
public=[r for r in read(source/'public_threshold_curve.csv') if float(r['threshold'])<=.05]
lab=[r for r in read(source/'lab_threshold_curve.csv') if float(r['threshold'])<=.05]
G=int(public[0]['gt']);M0=int(public[0]['matched']);N0=int(public[0]['candidates']);budget=int(.01*G)
rows=[]
for r in public:
 n=int(r['candidates']);m=int(r['matched']);loss=M0-m
 rows.append(dict(tp=float(r['threshold']),candidates=n,matched=m,lost_gt=loss,recall_loss_pp=100*loss/G,removed_candidates=N0-n,removed_percent=100*(N0-n)/N0,feasible=loss<=budget))
grid=[r for r in cal['grid'] if r['ta'] in [.7,.8,.85] and r['tr'] in [.3,.4,.5,.6,.7]]
assert budget==206 and rows[1]['lost_gt']==139 and rows[2]['lost_gt']==220
assert (cal['chosen']['tr'],cal['chosen']['ta'])==(.4,.8)
for name,rs in [('tp_source.csv',rows),('lab_source.csv',lab),('branch_grid.csv',[{k:r[k] for k in ['tr','ta','high_t','high_n','high_precision','review_t','review_n','review_precision','all_calls','feasible']} for r in grid])]:
 with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=rs[0].keys());w.writeheader();w.writerows(rs)
plt.rcParams.update({'font.family':'Microsoft YaHei','font.size':9,'axes.titlesize':11,'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'none','pdf.fonttype':42,'axes.unicode_minus':False})
B='#416F93';V='#88709F';GR='#3C8678';O='#C17A60';GRAY='#A7B0B7'
fig,axs=plt.subplots(2,2,figsize=(12.4,9.7));fig.subplots_adjust(left=.08,right=.97,top=.91,bottom=.13,hspace=.65,wspace=.30)
fig.suptitle('三阈值工作点：定位覆盖预算 → 双分支可行组合 → 正确保留代价',fontsize=15,fontweight='bold',y=.98)
fig.text(.08,.938,'入口依据全量验证集；复核上下界依据同一700项开发面板的408项定位有效候选。',fontsize=10,color='#4C5861')
a,b,c,d=axs.flat
xs=[r['removed_candidates'] for r in rows];ys=[r['lost_gt'] for r in rows]
a.axhspan(0,budget,color='#E7F1EE',zorder=0);a.axhline(budget,ls='--',c=GR,lw=1.2)
a.plot(xs,ys,color=GRAY,lw=1.2)
for i,r in enumerate(rows):
 color=GR if r['feasible'] else O;a.scatter(xs[i],ys[i],s=100 if i==1 else 45,color=color,zorder=3)
 labels=[('0.01：基准', (8,6)),('0.02：139项 / 0.674个百分点',(-120,-30)),('0.03：220项 / 1.068个百分点',(-142,17)),('0.04',(9,-5)),('0.05',(-38,-19))]
 label,offset=labels[i];a.annotate(label,(xs[i],ys[i]),xytext=offset,textcoords='offset points',fontsize=8.5,color=color)
a.text(220,budget-24,'预算：206项 = floor(20608 × 1%)',fontsize=8.5,color=GR)
a.annotate('减少4821项候选（11.98%）\n40245 → 35424',xy=(xs[1],ys[1]),xytext=(6300,44),arrowprops=dict(arrowstyle='-',color=GR),fontsize=9,color=GR)
a.set(xlim=(-400,11500),ylim=(-10,400),xlabel='相对入口0.01减少的候选数',ylabel='相对入口0.01少匹配的GT数',title='a  候选入口：取预算内最大的已测阈值')
a.grid(alpha=.12)
a.text(0,-.28,'公开val：20608个GT；基准匹配19272个。\n实验室val：92个GT；0.01–0.05均匹配90个，新增损失为0。',transform=a.transAxes,fontsize=8.4,color='#52616B')
tas=[.7,.8,.85];trs=[.3,.4,.5,.6,.7]
b.set(xlim=(-.5,2.5),ylim=(4.5,-.5),xticks=range(3),xticklabels=['0.70','0.80','0.85'],yticks=range(5),yticklabels=[f'{v:.2f}' for v in trs],xlabel='直接接受下限 $T_a$',ylabel='复核下限 $T_r$',title='b  联合可行性：两个分支分别达到95%')
for j,tr in enumerate(trs):
 for i,ta in enumerate(tas):
  rr=next((r for r in grid if r['tr']==tr and r['ta']==ta),None)
  if rr is None or tr>=ta:
   b.add_patch(Rectangle((i-.49,j-.49),.98,.98,facecolor='#F0F1F2',edgecolor='white'));b.text(i,j,'无有效复核区间',ha='center',va='center',fontsize=7);continue
  good=rr['feasible'];b.add_patch(Rectangle((i-.49,j-.49),.98,.98,facecolor='#DCECE5' if good else '#F5ECE8',edgecolor='white'))
  b.text(i,j,f"直通 {100*rr['high_precision']:.2f}%\n复核 {100*rr['review_precision']:.2f}%",ha='center',va='center',fontsize=8)
  if (tr,ta)==(.4,.8):b.add_patch(Rectangle((i-.49,j-.49),.98,.98,fill=False,edgecolor=GR,lw=2.5))
b.spines[['left','bottom']].set_visible(False);b.tick_params(length=0)
b.text(0,-.28,'绿底：两分支均达标；红底：至少一支未达标。\n已测可行组合按先较低 $T_a$、再较低 $T_r$ 选择；框选(0.80, 0.40)。',transform=b.transAxes,fontsize=8.4,color='#52616B')
mid=sorted([r for r in grid if r['ta']==.8],key=lambda r:r['tr'])
correct=[r['review_t'] for r in mid];wrong=[r['review_n']-r['review_t'] for r in mid]
x=np.arange(len(mid));c.bar(x,correct,color=B,label='正确接受');c.bar(x,wrong,bottom=correct,color=O,label='错误接受')
for i,r in enumerate(mid):
 c.text(i,correct[i]/2,str(correct[i]),ha='center',va='center',color='white',fontsize=10)
 c.text(i,r['review_n']+3,f"{correct[i]}/{r['review_n']}\n{100*r['review_precision']:.2f}%",ha='center',fontsize=9,color=GR if i==1 else '#263842')

c.set(xticks=x,xticklabels=[f'{r["tr"]:.2f}' for r in mid],ylim=(0,159),xlabel='复核下限 $T_r$（固定 $T_a$ = 0.80）',ylabel='同类确认后接受的候选数',title='c  下界提高：确认更少，但精度不单调提高')
c.legend(loc='upper right',frameon=False,fontsize=8);c.grid(axis='y',alpha=.12);c.set_axisbelow(True)
c.text(0,-.25,'0.40：接受110项，其中105正确、5错误。\n再升至0.50：正确少25项，错误仍为5项。',transform=c.transAxes,fontsize=8.5,color='#52616B')
dc=[correct[i]-correct[i+1] for i in range(4)];dw=[wrong[i]-wrong[i+1] for i in range(4)]
y=np.arange(4);d.barh(y-.16,dc,height=.28,color=B,label='被移出的正确接受');d.barh(y+.16,dw,height=.28,color=O,label='被移出的错误接受')
for j,(u,v) in enumerate(zip(dc,dw)):
 d.text(u+.5,j-.16,str(u),va='center',fontsize=10,color=B);d.text(v+.5,j+.16,str(v),va='center',fontsize=10,color=O)
d.set(yticks=y,yticklabels=['0.30 → 0.40','0.40 → 0.50','0.50 → 0.60','0.60 → 0.70'],xlim=(0,34),ylim=(3.6,-.7),xlabel='提高复核下界后，移出的接受数量',title='d  变化来源：每一步移出了什么')
d.legend(loc='lower right',frameon=False,fontsize=8);d.grid(axis='x',alpha=.12);d.set_axisbelow(True)
d.text(0,-.25,'0.30 → 0.40：移出13正确 + 3错误，精度上升。\n0.40 → 0.50：移出25正确 + 0错误，精度反降。',transform=d.transAxes,fontsize=8.5,color='#52616B')
fig.text(.08,.025,'冻结工作点：(Tp, Tr, Ta) = (0.02, 0.40, 0.80)。1%是定位召回损失预算；95%是条件精度点估计目标。\n两者均为开发选择标准，不是总体精度保证；图中连线不代表已证明的连续拐点，GT不参与在线路由。',fontsize=9,color='#4C5861')
for ext in ['png','svg','pdf']:fig.savefig(OUT/f'图4_阈值选择证据.{ext}',dpi=400,facecolor='white')
fig.savefig(OUT/'preview.png',dpi=130,facecolor='white');plt.close(fig)
meta={'source_files':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [calfile,source/'public_threshold_curve.csv',source/'lab_threshold_curve.csv']},'budget_gt':budget,'gt':G,'baseline_matched':M0,'baseline_candidates':N0,'selected':cal['chosen'],'new_api_calls':0,'budget_sensitivity':[{ 'budget_percent':e,'budget_gt':int(G*e/100),'largest_feasible_tested_tp':max(r['tp'] for r in rows if r['lost_gt']<=int(G*e/100))} for e in [.5,1,1.5,2]]}
(OUT/'audit.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf8')
print(str(OUT))
