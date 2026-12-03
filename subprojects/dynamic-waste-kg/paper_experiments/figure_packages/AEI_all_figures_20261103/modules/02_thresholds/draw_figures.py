from pathlib import Path
import csv
import json
import hashlib
import math
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

OUT = Path(__file__).resolve().parent
cal = json.loads((OUT / 'calibration.json').read_text(encoding='utf-8'))
with (OUT / 'public_source.csv').open(encoding='utf-8-sig') as f:
    public = list(csv.DictReader(f))
grid = [r for r in cal['grid'] if r['ta'] in [.7, .8, .85] and r['high_n'] and r['review_n']]
mid = sorted([r for r in grid if r['ta'] == .8], key=lambda r: r['tr'])
chosen = cal['chosen']
BLUE, PURPLE, GRAY = '#3F76A3', '#9C82B1', '#7A8793'
GREEN, RED = '#398B76', '#BA655F'
plt.rcParams.update({'font.family': 'Microsoft YaHei', 'font.size': 10,
    'axes.titlesize': 11.5, 'axes.labelsize': 10.5, 'xtick.labelsize': 9,
    'ytick.labelsize': 9, 'axes.spines.top': False, 'axes.spines.right': False,
    'axes.linewidth': .8, 'pdf.fonttype': 42, 'svg.fonttype': 'none',
    'axes.unicode_minus': False, 'savefig.facecolor': 'white'})

def style(ax):
    ax.grid(axis='y', color='#E6EBEF', linewidth=.7)
    ax.set_axisbelow(True)

def save(fig, stem):
    for ext in ['png', 'pdf', 'svg']:
        fig.savefig(OUT / f'{stem}.{ext}', dpi=400)
    fig.savefig(OUT / f'{stem}_preview.png', dpi=130)
    plt.close(fig)

def tradeoff(ax, detailed=False):
    for ta, color in [(.7, BLUE), (.8, PURPLE), (.85, GRAY)]:
        group = sorted([r for r in grid if r['ta'] == ta], key=lambda r: r['tr'], reverse=True)
        xs = [100*r['combined']['coverage'] for r in group]
        ys = [100*r['combined']['precision'] for r in group]
        ax.plot(xs, ys, 'o-', color=color, lw=1.8, ms=4.5, label=f'$T_a$ = {ta:.2f}')
        if detailed:
            for r, x, y in zip(group, xs, ys):
                if (r['tr'], r['ta']) == (.4, .8):
                    continue
                dy = -16 if ta == .7 else 9
                ax.annotate(f"{r['tr']:.2f}", (x, y), xytext=(0, dy),
                            textcoords='offset points', ha='center', fontsize=9, color=color)
    x, y = chosen['combined']['coverage']*100, chosen['combined']['precision']*100
    ax.scatter([x], [y], marker='*', s=190, color=GREEN, zorder=8)
    ax.annotate('$T_r$ = 0.40, $T_a$ = 0.80\n269/282 = 95.39%',
                (x, y), xytext=(70.3, 96.0 if detailed else 96.25),
                fontsize=9.5 if detailed else 8.4, color=GREEN,
                arrowprops=dict(arrowstyle='-', lw=.8, color=GREEN))
    ax.set(xlim=(35, 85), ylim=(92, 98), xticks=[40, 50, 60, 70, 80],
           xlabel='接受覆盖率：接受数 / 408 (%)', ylabel='接受精度：正确接受数 / 接受数 (%)')
    ax.legend(loc='lower left', frameon=True, facecolor='white', edgecolor='#E5E8EB', fontsize=9)
    style(ax)

# Figure A: one panel per question. Counts reveal the candidate-budget decision.
fig, axs = plt.subplots(2, 2, figsize=(11.8, 8.7))
fig.subplots_adjust(left=.085, right=.975, top=.90, bottom=.145, hspace=.43, wspace=.27)
fig.suptitle('三阈值的选择依据与组合取舍', fontsize=15, y=.975)
a, b, c, d = axs.flat
for ax in axs.flat:
    style(ax)
base = public[0]
gt, m0, n0 = int(base['gt']), int(base['matched']), int(base['candidates'])
budget = math.floor(gt*.01)
x = [float(r['threshold']) for r in public]
loss = [m0-int(r['matched']) for r in public]
a.axhspan(0, budget, color=GREEN, alpha=.065, zorder=0)
a.plot(x, loss, 'o-', color=BLUE, lw=1.8, ms=4.5)
a.axhline(budget, color=GRAY, ls='--', lw=1)
a.axvline(.02, color=RED, ls=':', lw=1)
a.scatter([.02], [139], s=65, color=GREEN, edgecolor='white', zorder=5)
a.annotate('$T_p$ = 0.02\n损失139个；减少4,821个候选', (.02,139), xytext=(.043,60),
           fontsize=8.8, color=GREEN, arrowprops=dict(arrowstyle='->', color=GREEN, lw=.9))
a.annotate('0.03：损失220个，超预算', (.03,220), xytext=(.014,390),
           fontsize=8.4, color=RED, arrowprops=dict(arrowstyle='->', color=RED, lw=.8))
a.text(.066, budget+20, '预算：206个GT\n对应1个百分点召回损失', fontsize=8, color=GRAY)
a.set(xlim=(.006,.104), ylim=(-20,690), xticks=[.01,.02,.03,.05,.075,.1],
      xlabel='候选入口阈值 $T_p$', ylabel='相对 conf = 0.01 减少的GT匹配数',
      title='a  保留定位覆盖：预算内最大候选阈值')
high = [next(r for r in grid if r['ta']==v) for v in [.7,.8,.85]]
b.plot([r['ta'] for r in high], [r['high_precision']*100 for r in high], 'o-', color=BLUE, lw=1.8)
b.axhline(95, color=GRAY, ls='--', lw=1)
b.axvline(.8, color=RED, ls=':', lw=1)
for r in high:
    b.annotate(f"{r['high_t']}/{r['high_n']}\n{r['high_precision']*100:.2f}%",
               (r['ta'],r['high_precision']*100), xytext=(0,10), textcoords='offset points',
               ha='center', fontsize=9)
b.text(.706,97.65,'虚线：95%开发目标',color=GRAY,fontsize=8.5)
b.set(xlim=(.687,.867),ylim=(91.7,98.2),xticks=[.7,.8,.85],xlabel='直接接受下限 $T_a$',
      ylabel='高置信分支条件接受精度 (%)',title='b  直接接受：首个达到开发目标的下限')
c.plot([r['tr'] for r in mid],[r['review_precision']*100 for r in mid],'o-',color=GREEN,lw=1.8)
c.axhline(95,color=GRAY,ls='--',lw=1)
c.axvline(.4,color=RED,ls=':',lw=1)
for r in mid:
    c.annotate(f"{r['review_t']}/{r['review_n']}\n{r['review_precision']*100:.2f}%",
               (r['tr'],r['review_precision']*100),xytext=(0,10),textcoords='offset points',
               ha='center',fontsize=8.8)
c.set(xlim=(.27,.73),ylim=(89,99),xticks=[.3,.4,.5,.6,.7],
      xlabel='复核下限 $T_r$（固定 $T_a$ = 0.80）',ylabel='VLM同类确认条件接受精度 (%)',
      title='c  语义复核：下限提高并不保证精度提高')
tradeoff(d)
d.set_title('d  同一408项子集：各组合的精度—覆盖取舍')
fig.text(.085,.032,'a：公开验证集，GT = 20,608。b–d：700项开发样本中的408项定位有效候选。\n95%为开发点估计目标；折线连接实测组合，不代表连续规律或总体可靠性保证。',
         fontsize=8.5,color='#59636C',linespacing=1.5)
save(fig,'A_三阈值依据四联图')

# Figure B: full-size alternative to panel d; point labels expose the varying Tr.
fig, ax = plt.subplots(figsize=(9.2,6.3))
fig.subplots_adjust(left=.105,right=.975,top=.85,bottom=.18)
tradeoff(ax, detailed=True)
ax.set_title('固定候选集合中的阈值组合比较',pad=30,fontsize=14)
fig.text(.105,.88,'408项定位有效候选；线条区分 $T_a$，点旁数值表示 $T_r$',fontsize=10,color=GRAY)
fig.text(.105,.045,'星形标出所选工作点：接受282/408项，其中269项正确、13项错误。\n本图展示组合取舍；阈值选择依据仍是图A中的候选预算与两个分支的开发目标。',fontsize=9,color='#59636C',linespacing=1.5)
save(fig,'B_组合阈值精度覆盖图')

# Figure C: aligned rows disentangle accuracy, retained counts, and requests.
fig, axs = plt.subplots(1,3,figsize=(12,5.2),sharey=True,gridspec_kw={'width_ratios':[1.25,1.55,1]})
fig.subplots_adjust(left=.09,right=.97,top=.76,bottom=.23,wspace=.32)
fig.suptitle('复核下界变化，究竟留下了什么？',y=.97,fontsize=15)
fig.text(.09,.865,'固定 $T_a$ = 0.80；仅比较VLM同类确认分支，不混入高置信直接接受结果',fontsize=10,color=GRAY)
ys=np.arange(len(mid))
for ax in axs:
    ax.axhspan(.6,1.4,color=GREEN,alpha=.07)
    ax.spines['left'].set_visible(False)
    ax.grid(axis='x',color='#E8EDF1',lw=.7)
    ax.set_axisbelow(True)
axs[0].scatter([100*r['review_precision'] for r in mid],ys,s=45,color=[GREEN if r['tr']==.4 else BLUE for r in mid],zorder=3)
axs[0].axvline(95,color=GRAY,ls='--',lw=1)
for y,r in zip(ys,mid):
    axs[0].annotate(f"{r['review_t']}/{r['review_n']} = {r['review_precision']*100:.2f}%",
        (r['review_precision']*100,y),xytext=(0,10),textcoords='offset points',ha='center',fontsize=8)
axs[0].set(xlim=(88.5,98),xticks=[90,92,94,96,98],xlabel='确认精度 (%)',title='a  确认的可靠性',yticks=ys,
    yticklabels=[f"$T_r$ = {r['tr']:.2f}" for r in mid],ylim=(4.6,-.6))
good=[r['review_t'] for r in mid]
bad=[r['review_n']-r['review_t'] for r in mid]
axs[1].barh(ys,good,color=GREEN,height=.42,label='正确确认')
axs[1].barh(ys,bad,left=good,color=RED,height=.42,label='错误确认')
for y,g,badn in zip(ys,good,bad):
    axs[1].text(g/2,y,str(g),ha='center',va='center',color='white',fontsize=10)
    axs[1].text(g+badn+2,y,str(badn),va='center',color=RED,fontsize=10)
axs[1].set(xlim=(0,141),xlabel='定位有效子集内的确认数',title='b  正确确认（绿）与错误确认（红）')
# Colors are named in the panel title to avoid a separate legend.
calls=[r['all_calls'] for r in mid]
axs[2].hlines(ys,0,calls,color='#C5D5E2',lw=2)
axs[2].scatter(calls,ys,s=40,color=BLUE,zorder=3)
for y,r in zip(ys,mid):
    axs[2].text(r['all_calls']+22,y,str(r['all_calls']),va='center',fontsize=10,color=BLUE)
axs[2].set(xlim=(0,590),xticks=[0,200,400],xlabel='700项开发样本中的请求数',title='c  对应调用量')
fig.text(.09,.055,'0.30 → 0.40：少确认13项正确结果、3项错误结果，少100次请求。\n0.40 → 0.50：又少确认25项正确结果，错误确认仍为5项；因此更高的下界并非更优。',fontsize=9.5,color='#59636C',linespacing=1.5)
save(fig,'C_复核下界计数与调用对照')

fields=['tr','ta','high_n','high_t','high_precision','review_n','review_t','review_precision','all_calls','localized_calls',
        'conditional_N','accepted','correct_accepted','wrong_accepted','precision','coverage']
with (OUT/'plot_data.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
    for r in grid:
        row={k:r[k] for k in fields if k in r}
        row.update(conditional_N=r['combined']['N'],accepted=r['combined']['accepted'],correct_accepted=r['combined']['a'],
                   wrong_accepted=r['combined']['b'],precision=r['combined']['precision'],coverage=r['combined']['coverage'])
        w.writerow(row)
assert budget==206 and loss[1]==139 and loss[2]==220
assert chosen['combined']['accepted']==282 and chosen['combined']['a']==269 and chosen['combined']['N']==408
for r in grid:
    assert r['high_t']+r['review_t']==r['combined']['a']
    assert r['high_n']+r['review_n']==r['combined']['accepted']
    assert np.isclose(r['combined']['precision'],r['combined']['a']/r['combined']['accepted'])
assert mid[0]['review_t']-mid[1]['review_t']==13
assert mid[1]['review_t']-mid[2]['review_t']==25
qa={'data_checks':'passed','figures':3,'exports_per_figure':['PNG 400 dpi','SVG editable text','PDF vector'],
    'conditional_N':408,'development_panel_N':700,'selected':{'Tp':.02,'Tr':.4,'Ta':.8},
    'source_sha256':{n:hashlib.sha256((OUT/n).read_bytes()).hexdigest() for n in ['calibration.json','public_source.csv']},
    'visual_QA':'pending preview inspection'}
(OUT/'QA.json').write_text(json.dumps(qa,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(qa,ensure_ascii=False))
