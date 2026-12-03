"""Replay frozen V3 decisions; risk/coverage plots never relabel candidates."""
from pathlib import Path
import csv
import hashlib
import json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'artifacts/selective_risk_kg_sequences_20261016'
OUT.mkdir(parents=True,exist_ok=True)
SOURCE=ROOT/'artifacts/frozen_v3_r1_r2_val700_20260928/summary.json'
AUDIT=ROOT/'artifacts/current_experiment_logic_audit_20260929/result.json'
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':7,'svg.fonttype':'none','pdf.fonttype':42,
                     'axes.spines.top':False,'axes.spines.right':False,'axes.linewidth':.6})


def count(rows, accepted):
    y=np.array([r['correct'] for r in rows],dtype=bool)
    a=np.array(accepted,dtype=bool)
    tp=int((a&y).sum()); fp=int((a&~y).sum()); fn=int((~a&y).sum()); tn=int((~a&~y).sum())
    div=lambda n,d:n/d if d else None
    return dict(n=len(rows),correct=tp+fn,wrong=fp+tn,accepted=tp+fp,
                correct_accepted=tp,wrong_accepted=fp,correct_deferred=fn,wrong_intercepted=tn,
                coverage=div(tp+fp,len(rows)),risk=div(fp,tp+fp),
                correct_retention=div(tp,tp+fn),wrong_interception=div(tn,fp+tn))


def comparison(rows, policy):
    accepted=[r['vlm_agrees'] if policy=='medium_vlm' else r['r2_accepted'] for r in rows]
    result=count(rows,accepted)
    ordered=sorted(rows,key=lambda r:(-r['confidence'],r['id']))
    target=result['correct_accepted']
    # Minimum confidence prefix retaining the same number of correct results.
    # Labels set the retrospective comparison point, never the runtime selector.
    k=0; hits=0
    while hits<target and k<len(ordered):
        hits+=int(ordered[k]['correct']); k+=1
    same=count(ordered,[i<k for i in range(len(ordered))])
    topk=count(ordered,[i<result['accepted'] for i in range(len(ordered))])
    result['same_correct_retention_yolo']=same
    result['wrong_output_reduction_at_same_correct_retention']=same['wrong_accepted']-result['wrong_accepted']
    result['same_coverage_yolo']=topk
    return result


def curve(rows, policy):
    ordered=sorted(rows,key=lambda r:(-r['confidence'],r['id']))
    points=[]
    for k in range(1,len(ordered)+1):
        q=count(ordered,[i<k for i in range(len(ordered))])
        points.append(dict(selector='YOLO confidence',threshold=ordered[k-1]['confidence'],**q))
    # Only a diagnostic additional confidence cutoff u varies. The deployment
    # thresholds and frozen accept/reject responses are unchanged.
    thresholds=sorted({r['confidence'] for r in rows if .4<=r['confidence']<.8},reverse=True)+[.4]
    for u in thresholds:
        a=[(r['confidence']>=.8) or (.4<=r['confidence']<.8 and r['confidence']>=u and r['vlm_agrees'])
           if policy=='r2' else r['confidence']>=u and r['vlm_agrees'] for r in rows]
        q=count(rows,a)
        if q['accepted']:
            points.append(dict(selector='YOLO + VLM',threshold=u,**q))
    return points


def make_figure(rows,label,filename):
    fig,axs=plt.subplots(2,2,figsize=(183/25.4,145/25.4),layout='constrained')
    exported=[]
    for col,(condition,pool) in enumerate([('All medium candidates',[r for r in rows if .4<=r['confidence']<.8]),
                                          ('Localization-valid subset',[r for r in rows if .4<=r['confidence']<.8 and r['localized']])]):
        cs=curve(pool,'medium_vlm'); frozen=comparison(pool,'medium_vlm')
        for selector,color in [('YOLO confidence','#376c95'),('YOLO + VLM','#8c649d')]:
            pts=[p for p in cs if p['selector']==selector]
            axs[0,col].plot([100*p['coverage'] for p in pts],[100*p['risk'] for p in pts],color=color,lw=1.2,label=selector)
            axs[1,col].plot([100*p['correct_retention'] for p in pts],[p['wrong_accepted'] for p in pts],color=color,lw=1.2)
        axs[0,col].scatter([100*frozen['coverage']],[100*frozen['risk']],marker='*',s=65,color='#663b79',zorder=5)
        axs[0,col].annotate(f"Frozen rule\n{frozen['wrong_accepted']}/{frozen['accepted']} errors",(100*frozen['coverage'],100*frozen['risk']),xytext=(8,12),textcoords='offset points',fontsize=6.3)
        same=frozen['same_correct_retention_yolo']
        x=100*frozen['correct_retention']
        axs[1,col].scatter([x,x],[same['wrong_accepted'],frozen['wrong_accepted']],color=['#376c95','#8c649d'],s=18,zorder=5)
        axs[1,col].plot([x,x],[same['wrong_accepted'],frozen['wrong_accepted']],color='#7c8793',ls='--',lw=.8)
        axs[1,col].text(.04,.94,f"Same correct retained: {frozen['correct_accepted']}/{frozen['correct']}\nWrong outputs: {same['wrong_accepted']} (YOLO) vs {frozen['wrong_accepted']} (VLM)",transform=axs[1,col].transAxes,va='top',fontsize=6.5)
        for row in (0,1):
            ax=axs[row,col];ax.set_xlim(0,103);ax.grid(alpha=.18,lw=.5)
            ax.set_ylim(bottom=0)
            ax.set_xlabel('Accepted coverage (%)' if row==0 else 'Correct-result retention (%)')
            ax.set_ylabel('Accepted error risk (%)' if row==0 else 'Wrong outputs (count)')
        axs[0,col].set_title(f'{condition} (n = {len(pool)})',fontsize=8)
        for p in cs: exported.append({'scope':condition,**p})
    axs[0,0].legend(fontsize=6.4,loc='lower right')
    fig.suptitle(f'Frozen V3 validation panel — {label}',fontsize=9)
    for ext in ('png','svg','pdf'):
        fig.savefig(OUT/f'{filename}.{ext}',dpi=600)
    fig.savefig(OUT/f'{filename}_preview.png',dpi=170)
    plt.close(fig)
    return exported


def main():
    old=json.loads(SOURCE.read_text(encoding='utf-8'))
    original=old['rows']; revised=json.loads(AUDIT.read_text(encoding='utf-8'))['sensitivity_rows']
    assert len(original)==len(revised)==700
    result={'scope':'Fixed 700-item, seven-stratum validation diagnostic panel; no population weighting or new API calls.',
            'primary':'original frozen pre-E matching', 'sensitivity':'post-E fixed-pool matching',
            'source_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (SOURCE,AUDIT)},
            'deployment_thresholds':{'tp':.02,'tr':.4,'ta':.8},'results':{}}
    all_curves=[]
    for name,rows in [('original',original),('post_E_sensitivity',revised)]:
        scopes={'all700_r2':(rows,'r2'),
                'localized_r2':([r for r in rows if r['localized']],'r2'),
                'medium_vlm':([r for r in rows if .4<=r['confidence']<.8],'medium_vlm'),
                'medium_localized_vlm':([r for r in rows if .4<=r['confidence']<.8 and r['localized']],'medium_vlm')}
        result['results'][name]={scope:comparison(pool,policy) for scope,(pool,policy) in scopes.items()}
        for r in rows:
            assert r['r2_accepted']==(r['confidence']>=.8 or (.4<=r['confidence']<.8 and r['vlm_agrees']))
        all_curves.extend({'matching':name,**p} for p in make_figure(rows,name.replace('_',' '),f'risk_coverage_{name}'))
        # Also export the combined three-threshold diagnostic curve.
        all_curves.extend({'matching':name,'scope':'combined700',**p} for p in curve(rows,'r2'))
    with (OUT/'risk_coverage_points.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(all_curves[0]));w.writeheader();w.writerows(all_curves)
    result['calls']={'new':0,'source_700_known_token_total':old['known_token_totals'],
                     'note':'cached historical cost; curves do not measure new elapsed time'}
    (OUT/'risk_summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result['results'],ensure_ascii=False,indent=2))


if __name__=='__main__':main()
