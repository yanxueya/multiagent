"""Redraw threshold evidence and frozen-panel risk curves from recorded data."""
from pathlib import Path
import csv
import hashlib
import json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'artifacts/threshold_risk_figures_20261019'
FIG = OUT / 'figures'
FIG.mkdir(parents=True, exist_ok=True)
CAL = ROOT / 'artifacts/joint_threshold_revision_20261019/calibration.json'
CHECK = ROOT / 'artifacts/frozen_v3_r1_r2_val700_20260928/summary.json'
TP = ROOT / 'artifacts/waste10_full_C_validation_thresholds_20260923'
load = lambda p: json.loads(p.read_text(encoding='utf8'))
cal = load(CAL)
rows = load(CHECK)['rows']
blue, purple, green, gray = '#376C95', '#8C649D', '#3F806A', '#7C8793'
plt.rcParams.update({'font.family': 'sans-serif',
    'font.sans-serif': ['Microsoft YaHei', 'DejaVu Sans'],
    'font.size': 8, 'axes.titlesize': 8.6, 'axes.linewidth': .7,
    'axes.spines.top': False, 'axes.spines.right': False,
    'svg.fonttype': 'none', 'pdf.fonttype': 42, 'legend.frameon': False})

def read_csv(p):
    with p.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

def save(fig, stem):
    for text in fig.findobj(match=matplotlib.text.Text):
        label=text.get_text()
        for old,new in [('Tₚ',r'$T_p$'),('Tₐ',r'$T_a$'),('Tᵣ',r'$T_r$')]:
            label=label.replace(old,new)
        text.set_text(label)
    for ext in ('png', 'pdf', 'svg'):
        fig.savefig(FIG / f'{stem}.{ext}', dpi=600, bbox_inches='tight', facecolor='white')
    fig.savefig(FIG / f'{stem}_preview.png', dpi=160, bbox_inches='tight', facecolor='white')
    plt.close(fig)

def export_csv(name, data):
    with (OUT / name).open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(data[0])); w.writeheader(); w.writerows(data)

public = [r for r in read_csv(TP / 'public_threshold_curve.csv') if float(r['threshold']) <= .05]
lab = [r for r in read_csv(TP / 'lab_threshold_curve.csv') if float(r['threshold']) <= .05]
source_rows = []
for domain, pool in [('public', public), ('laboratory', lab)]:
    for r in pool:
        source_rows.append(dict(panel='a', series=domain, threshold=float(r['threshold']),
            candidates=int(r['candidates']), matched_gt=int(r['matched']), total_gt=int(r['gt']),
            localization_recall=float(r['mask_recall_at_iou50'])))
export_csv('threshold_Tp_source.csv', source_rows)
export_csv('threshold_combination_source.csv', [dict(tr=r['tr'], ta=r['ta'],
    high_correct=r['high_t'], high_accepted=r['high_n'], high_precision=r['high_precision'],
    review_correct=r['review_t'], review_accepted=r['review_n'], review_precision=r['review_precision'],
    all_calls=r['all_calls'], localized_calls=r['localized_calls'],
    combined_correct=r['combined']['a'], combined_wrong=r['combined']['b'],
    combined_accepted=r['combined']['accepted'], denominator=408,
    coverage=r['combined']['coverage'], precision=r['combined']['precision'], feasible=r['feasible'])
    for r in cal['grid'] if r['ta'] < .9])

def threshold_figure(cn):
    fig, axs = plt.subplots(2, 2, figsize=(7.35, 6.15), layout='constrained')
    a,b,c,d = axs.flat
    for pool,label,col,mark in [(public,'公开验证域' if cn else 'Public validation',blue,'o'),
                               (lab,'实验室验证域' if cn else 'Laboratory validation',purple,'s')]:
        a.plot([float(r['threshold']) for r in pool],
               [100*float(r['mask_recall_at_iou50']) for r in pool],color=col,marker=mark,ms=3.5,label=label)
    # Count-based budget exactly as used by the manuscript: public 206, laboratory zero.
    a.axhline(100*(19272-206)/20608, color=blue, ls='--', lw=.8)
    a.axhline(100*90/92, color=purple, ls='--', lw=.7, alpha=.55)
    a.axvline(.02,color=green,ls=':',lw=1)
    a.annotate('Tₚ = 0.02\n' + ('少匹配139个GT；预算206个' if cn else '139 GT lost; budget 206'),
        xy=(.02,100*19133/20608),xytext=(.025,95),fontsize=6.8,
        arrowprops=dict(arrowstyle='->',color=green,lw=.7),color=green)
    a.set(title='a  '+('候选下限与两域定位预算' if cn else 'Candidate floor and two-domain budget'),
          xlabel='Tₚ',ylabel='定位召回率 / %' if cn else 'Localization recall (%)',ylim=(90.8,99),xticks=[.01,.02,.03,.04,.05])
    a.legend(loc='lower left',fontsize=6.9)
    highs=[next(r for r in cal['grid'] if r['ta']==t) for t in [.7,.8,.85]]
    b.plot([r['ta'] for r in highs],[100*r['high_precision'] for r in highs],'-o',color=blue,ms=4)
    for r in highs:
        b.annotate(f"{r['high_t']}/{r['high_n']}\n{100*r['high_precision']:.2f}%",
                   (r['ta'],100*r['high_precision']),xytext=(0,8),textcoords='offset points',ha='center',fontsize=6.9)
    b.set(title='b  '+('高置信直接接受分支' if cn else 'Direct-accept branch'),xlabel='Tₐ',
          ylabel='条件接受精度 / %' if cn else 'Conditional precision (%)',ylim=(91,99),xticks=[.7,.8,.85])
    b.axvline(.8,color=green,ls=':',lw=1)
    mids=[r for r in cal['grid'] if r['ta']==.8]
    c.plot([r['tr'] for r in mids],[100*r['review_precision'] for r in mids],'-o',color=purple,ms=4)
    for r in mids:
        c.annotate(f"{r['review_t']}/{r['review_n']}\n{100*r['review_precision']:.2f}%",
            (r['tr'],100*r['review_precision']),xytext=(0,8),textcoords='offset points',ha='center',fontsize=6.7)
    c.set(title='c  '+('复核下界：局部峰值与首次达标' if cn else 'Review floor: local peak and first pass'),
          xlabel='Tᵣ  (Tₐ = 0.80)',ylabel='同类确认精度 / %' if cn else 'Confirmation precision (%)',
          xticks=[.3,.4,.5,.6,.7],ylim=(88,99))
    c.axvline(.4,color=green,ls=':',lw=1)
    for ax in (b,c):ax.axhline(95,color=gray,ls='--',lw=.8)
    pts=[r for r in cal['grid'] if r['ta']<.9]
    sc=d.scatter([100*r['combined']['coverage'] for r in pts],
                 [100*r['combined']['precision'] for r in pts],
                 c=[r['all_calls'] for r in pts],cmap='viridis',s=30,alpha=.9,
                 edgecolors='white',linewidths=.5)
    z=cal['chosen']['combined'];x,y=100*z['coverage'],100*z['precision']
    d.scatter([x],[y],marker='*',s=140,color=green,edgecolor='white',lw=.5,zorder=5)
    d.annotate('Tᵣ / Tₐ = 0.40 / 0.80\n269/282 = 95.39%\n'+
        ('覆盖282/408 = 69.12%' if cn else 'Coverage 282/408 = 69.12%'),
        (x,y),xytext=(43,92.15),arrowprops=dict(arrowstyle='->',color=green,lw=.7),fontsize=6.8,color=green)
    d.set(title='d  '+('同一408项诊断集合的组合权衡' if cn else 'Combined policy on the same 408 items'),
        xlabel='自动接受覆盖率 / %' if cn else 'Accepted coverage (%)',
        ylabel='组合接受精度 / %' if cn else 'Combined precision (%)',ylim=(91.5,98),xlim=(35,88))
    cb=fig.colorbar(sc,ax=d,fraction=.045,pad=.025)
    cb.set_label('开发700项中的实际调用数' if cn else 'Requests on 700-item calibration panel',fontsize=6.6)
    cb.ax.tick_params(labelsize=6.5)
    for ax in axs.flat:ax.grid(alpha=.16,lw=.5);ax.tick_params(labelsize=7)
    fig.supxlabel(('b–d使用同一开发700项及固定配对；组合覆盖率分母为408。95%为条件开发目标，并非总体保证。' if cn else
        'Panels b–d: same 700-item calibration panel and fixed matching; combined denominator = 408.\n95% is a conditional development target, not a population guarantee.'),fontsize=6.7)
    save(fig,'supplement_S2_threshold_evidence_'+('zh' if cn else 'en'))

def metrics(pool, accepted):
    y=np.array([r['correct'] for r in pool],dtype=bool);a=np.asarray(accepted,dtype=bool)
    tp=int((y&a).sum());fp=int((~y&a).sum());n=len(y);nc=int(y.sum())
    return dict(n=n,correct=nc,wrong=n-nc,accepted=tp+fp,correct_accepted=tp,wrong_accepted=fp,
        correct_deferred=nc-tp,wrong_intercepted=n-nc-fp,coverage=(tp+fp)/n,
        risk=fp/(tp+fp) if tp+fp else None,retention=tp/nc if nc else None)

def get_curves(pool):
    ordered=sorted(pool,key=lambda r:(-r['confidence'],r['id']))
    agreed=[r for r in ordered if r['vlm_agrees']]
    points=[]
    for selector,prefix in [('YOLO',ordered),('YOLO + VLM',agreed)]:
        selected=set()
        for r in prefix:
            selected.add(r['id'])
            q=metrics(ordered,[r['id'] in selected for r in ordered])
            points.append(dict(selector=selector,cutoff=r['confidence'],**q))
    frozen=metrics(ordered,[r['vlm_agrees'] for r in ordered])
    n=0;k=0
    while n<frozen['correct_accepted']:
        n+=int(ordered[k]['correct']);k+=1
    same=metrics(ordered,[i<k for i in range(len(ordered))])
    frozen['same_correct_yolo']=same
    return points,frozen

medium=[r for r in rows if .4<=r['confidence']<.8]
scopes=[('all',medium),('localized',[r for r in medium if r['localized']])]
data={name:get_curves(pool) for name,pool in scopes}
assert (data['all'][1]['n'],data['all'][1]['correct_accepted'],data['all'][1]['wrong_accepted'])==(400,107,97)
assert (data['localized'][1]['n'],data['localized'][1]['correct_accepted'],data['localized'][1]['wrong_accepted'])==(210,107,7)
assert data['all'][1]['same_correct_yolo']['wrong_accepted']==100
assert data['localized'][1]['same_correct_yolo']['wrong_accepted']==22
export_csv('risk_curve_points.csv',[dict(scope=name,**p) for name,(ps,_) in data.items() for p in ps])

def risk_figure(cn):
    fig,axs=plt.subplots(2,2,figsize=(7.35,6.1),layout='constrained')
    for col,(scope,pool) in enumerate(scopes):
        points,frozen=data[scope]
        for selector,color in [('YOLO',blue),('YOLO + VLM',purple)]:
            ps=[p for p in points if p['selector']==selector]
            axs[0,col].plot([100*p['coverage'] for p in ps],[100*p['risk'] for p in ps],
                color=color,lw=1.2,label='YOLO置信度排序' if cn and selector=='YOLO' else
                    'YOLO＋VLM同类确认' if cn else 'YOLO confidence' if selector=='YOLO' else selector)
            axs[1,col].plot([100*p['retention'] for p in ps],[p['wrong_accepted'] for p in ps],color=color,lw=1.2)
        x,y=100*frozen['coverage'],100*frozen['risk']
        axs[0,col].scatter([x],[y],s=90,marker='*',color=purple,zorder=5)
        axs[0,col].annotate(('冻结确认规则' if cn else 'Frozen confirmation')+
            f"\n{frozen['wrong_accepted']}/{frozen['accepted']} = {y:.2f}%",
            (x,y),xytext=(-9,18),textcoords='offset points',fontsize=7,ha='center')
        same=frozen['same_correct_yolo'];x=100*frozen['retention']
        axs[1,col].plot([x,x],[same['wrong_accepted'],frozen['wrong_accepted']],ls='--',color=gray,lw=.9)
        axs[1,col].scatter([x,x],[same['wrong_accepted'],frozen['wrong_accepted']],color=[blue,purple],s=24,zorder=5)
        text=(f"同样保留 {frozen['correct_accepted']}/{frozen['correct']} = {x:.2f}% 正确结果\n"+
            f"错误输出：YOLO {same['wrong_accepted']} → VLM {frozen['wrong_accepted']}" if cn else
            f"Same correct retained: {frozen['correct_accepted']}/{frozen['correct']} = {x:.2f}%\n"+
            f"Wrong outputs: {same['wrong_accepted']} (YOLO) vs {frozen['wrong_accepted']} (VLM)")
        axs[1,col].text(.035,.96,text,transform=axs[1,col].transAxes,va='top',fontsize=6.9)
        for row in (0,1):
            ax=axs[row,col];ax.set_xlim(0,103);ax.set_ylim(bottom=0);ax.grid(alpha=.18,lw=.5)
            ax.tick_params(labelsize=7)
            ax.set_xlabel(('自动接受覆盖率 / %' if cn else 'Accepted coverage (%)') if row==0 else
                ('正确结果保留率 / %' if cn else 'Correct-result retention (%)'))
            ax.set_ylabel(('接受错误风险 / %' if cn else 'Accepted error risk (%)') if row==0 else
                ('错误输出数 / 个' if cn else 'Wrong outputs (count)'))
        axs[0,col].set_title(('全部中置信候选' if cn else 'All medium candidates')+f'  (n = {len(pool)})'
            if col==0 else ('离线定位有效子集' if cn else 'Localization-valid subset')+f'  (n = {len(pool)})')
        axs[1,col].set_ylim(0,245 if col==0 else 44)
        axs[0,col].set_ylim(0,62 if col==0 else 22)
    axs[0,0].legend(loc='lower right',fontsize=6.8)
    for i,ax in enumerate(axs.flat):ax.text(-.13,1.025,'abcd'[i],transform=ax.transAxes,fontsize=10,fontweight='bold')
    fig.supxlabel(('冻结复评D_check；0.40 ≤ C < 0.80。曲线仅改变诊断前缀；星号为完整确认输出；GT只用于离线评价。' if cn else
        'Frozen reassessment D_check; 0.40 ≤ C < 0.80. Prefix curves are diagnostic, not new routing thresholds.\nStars: complete confirmation output. GT is used for offline evaluation only.'),fontsize=6.6)
    save(fig,'risk_coverage_correct_retention_'+('zh' if cn else 'en'))

for cn in (False,True):threshold_figure(cn);risk_figure(cn)
audit=dict(new_api_calls=0,thresholds=dict(tp=.02,tr=.4,ta=.8),
    calibration=cal['calibration'],risk_panel=dict(source='D_check',candidates=700,images=597),
    scopes={name:r[1] for name,r in data.items()},
    source_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
        for p in [CAL,CHECK,TP/'public_threshold_curve.csv',TP/'lab_threshold_curve.csv']})
(OUT/'figure_audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf8')
(OUT/'figure_contract.md').write_text('''# Figure evidence contract

S2 explains the frozen .02/.40/.80 working point. Panel a uses public and laboratory GT matching budgets. Panels b–d use the original 700-item calibration panel, the shared fixed matching key, and the fixed 408-item localization-valid diagnostic denominator. The 95% line is a developer-defined conditional point-estimate criterion. No continuous optimum or stable curvature knee is claimed.

The risk figure uses the later D_check 700-item reassessment panel, including all 400 middle-confidence candidates and its 210-item localization-valid diagnostic subset. Both methods share identical correctness labels and candidate sets. The VLM curve sorts only the same-class confirmations by original YOLO confidence; it has no VLM confidence score and adds no deployed threshold. A curve begins at its first nonempty prefix, because zero-output risk is undefined. Dotted vertical segments compare the minimal YOLO prefix retaining the same number of correct results with the complete VLM confirmation set. The reference uses GT retrospectively, never for runtime routing. Equal-confidence ties are absent in this 400-item panel. Repeated observations are not asserted independent, and no significance claim is made.

Exports use Python/matplotlib, white backgrounds, editable SVG text, PDF, and 600-dpi PNG. Chinese and English versions share source data and metrics. No new API requests, image selection, retraining, or relabeling occurs.
''',encoding='utf8')
print(json.dumps(audit['scopes'],ensure_ascii=False,indent=2))
