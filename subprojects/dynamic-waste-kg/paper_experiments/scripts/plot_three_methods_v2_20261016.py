"""Three-method full-panel figures and updated original-YOLO image atlas."""
from pathlib import Path
import csv,json,sys
import numpy as np
from PIL import Image,ImageDraw,ImageFont
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'artifacts/whole_target_v3_same_images_20261016'
OUT=BASE/'presentation_v3';FIG=OUT/'figures';FIG.mkdir(exist_ok=True)
data=json.loads((OUT/'summary.json').read_text(encoding='utf-8'))
raw=json.loads((BASE/'result.json').read_text(encoding='utf-8'))
details=json.loads((BASE/'visualization_data.json').read_text(encoding='utf-8'))
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':8,'svg.fonttype':'none','pdf.fonttype':42,
                     'axes.spines.top':False,'axes.spines.right':False})
methods=['M0_standard025','M1_whole_VLM','M2_selective'];names=['YOLO (conf >= 0.25)','Whole-image VLM','Selective YOLO + VLM']
colors=['#7194b1','#a38abb','#6a9e8a']
def export(fig,name):
    for ext in ('png','svg','pdf'):fig.savefig(FIG/f'{name}.{ext}',dpi=600)
    fig.savefig(FIG/f'{name}_preview.png',dpi=170);plt.close(fig)

fig,ax=plt.subplots(figsize=(160/25.4,90/25.4),layout='constrained');x=np.arange(3)
for offset,metric,label,alpha in [(-.18,'precision','Output precision',1),(.18,'correct_recognition_recall','Correct recognition recall',.48)]:
    vals=[100*data['methods'][m][metric]['value'] for m in methods]
    bars=ax.bar(x+offset,vals,.36,color=colors,alpha=alpha,label=label,edgecolor='white')
    for b,v in zip(bars,vals):ax.text(b.get_x()+b.get_width()/2,v+1,f'{v:.2f}',ha='center',fontsize=8)
ax.set_xticks(x,names);ax.set(ylim=(0,110),ylabel='Percent (%)',title='Same 60-image panel (1,052 original GT instances)')
ax.set_yticks([0,20,40,60,80,100]);ax.grid(axis='y',alpha=.16);ax.set_axisbelow(True);ax.legend(frameon=False,loc='upper left',fontsize=7)
export(fig,'three_method_comparison')

fig,axs=plt.subplots(1,2,figsize=(183/25.4,80/25.4),layout='constrained')
for ax,scope,title in zip(axs,['medium','medium_localized'],['All medium candidates','GT-localization-matched diagnostic subset']):
    pool=[r for r in raw['candidates'] if r['vlm_required'] and (scope=='medium' or r['localized'])]
    for label,color in [('YOLO confidence','#376c95'),('YOLO + VLM','#8c649d')]:
        ordered=sorted([r for r in pool if label=='YOLO confidence' or r['accepted']],key=lambda r:(-r['confidence'],r['id']))
        n=np.arange(1,len(ordered)+1);hits=np.cumsum([r['correct'] for r in ordered])
        ax.plot(100*n/len(pool),100*(n-hits)/n,label=label,color=color,lw=1.2)
    z=data['selection'][scope];ax.scatter(100*z['coverage'],100*z['risk'],marker='*',s=65,color='#663b79',zorder=5)
    ax.set(xlim=(0,103),ylim=(0,105),xlabel='Accepted coverage (%)',ylabel='Accepted error risk (%)',title=f'{title}\nn={len(pool)}')
    ax.grid(alpha=.15)
axs[0].legend(frameon=False,fontsize=7,loc='lower right');export(fig,'medium_risk_coverage')

fig,axs=plt.subplots(1,2,figsize=(183/25.4,80/25.4),layout='constrained')
for ax,vals,title,unit in [
    (axs[0],[0,data['costs']['whole']['image_api_seconds_mean'],data['costs']['target']['image_api_seconds_mean']],
     'Summed API request time per image','Seconds / image'),
    (axs[1],[0,data['costs']['whole']['tokens_per_image_known'],data['costs']['target']['tokens_per_image_known']],
     'Reported token usage per image','Known tokens / image')]:
    bars=ax.bar(x,vals,color=colors,width=.6)
    for b,v in zip(bars,vals):ax.annotate(f'{v:,.2f}',(b.get_x()+b.get_width()/2,v),xytext=(0,5),textcoords='offset points',ha='center',fontsize=8)
    ax.set_xticks(x,names,rotation=20,ha='right');ax.set(title=title,ylabel=unit,ylim=(0,max(vals)*1.2));ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True)
export(fig,'api_cost_comparison')

with (FIG/'three_method_source.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow(['method','D','G','M','T','precision','correct_recognition_recall'])
    for k,z in data['methods'].items():w.writerow([k,z['D'],z['G'],z['M'],z['T'],z['precision']['value'],z['correct_recognition_recall']['value']])
if '--quant-only' in sys.argv:sys.exit(0)

# Reuse the inspected rendering functions only; execute no old plotting entrypoint.
source=(ROOT/'paper_experiments/scripts/plot_whole_target_ablation_20261016.py').read_text(encoding='utf-8')
functions=source[source.index('palette={'):source.index("atlas=OUT/'image_comparisons'")]
exec(compile(functions,'inspected_pillow_render_helpers','exec'),globals())
atlas=OUT/'image_comparisons';atlas.mkdir(exist_ok=True);index=[]
for row in details:
    with Image.open(row['image']) as im:
        original=im.convert('RGB');rw,rh=im.size;original.thumbnail((1600,1200),Image.Resampling.LANCZOS)
    original.info.update(raw_w=rw,raw_h=rh);m=row['methods']
    selected=[('YOLO conf >= 0.25',[p for p in m['M0_Tp'] if p['confidence']>=.25],'mask'),('Whole-image VLM',m['M1_whole_VLM'],'box'),
              ('Selective YOLO + VLM',m['M2_selective'],'mask')]
    panels=[panel(original,p,k,f'{title} | n={len(p)}') for title,p,k in selected]
    W,H=panels[0].size;canvas=Image.new('RGB',(3*W+24,H+48),'white')
    ImageDraw.Draw(canvas).text((12,8),f'{row["id"]} | original GT={len(row["gt"])} | YOLO baseline=0.25; M2 candidate floor=0.02',font=font(25),fill='black')
    for i,p in enumerate(panels):canvas.paste(p,(i*(W+12),48))
    path=atlas/f'{row["id"]}_three_methods.png';canvas.save(path,optimize=True)
    index.append({'id':row['id'],'file':path.name})
html='<!doctype html><meta charset="utf-8"><title>Three methods on 60 images</title><style>body{font-family:Arial;margin:24px;background:#f6f7f9}img{width:100%;height:auto}section{padding:16px;margin-bottom:24px;background:white}</style><h1>同图三方法对照 全部60张</h1><p>左：常规YOLO输出（conf≥0.25）；中：直接整图VLM；右：三阈值YOLO＋VLM（候选入口0.02，复核0.40—0.80）。掩膜全部来自YOLO。此图只调整展示工作点，不更改原预测。</p>'
for row in index:html+=f'<section><h2>{row["id"]}</h2><a href="{row["file"]}">打开原尺寸图</a> | <a href="../../image_comparisons/{row["id"]}_gt_units.png">原GT与单位诊断</a><img loading="lazy" src="{row["file"]}"></section>'
(atlas/'index.html').write_text(html,encoding='utf-8')
chosen=json.loads((BASE/'figures/figure_contract.json').read_text(encoding='utf-8'))['examples']
for iid in chosen:
    with Image.open(atlas/f'{iid}_three_methods.png') as im:
        im.thumbnail((3200,1800),Image.Resampling.LANCZOS);im.save(FIG/f'example_{iid}.png')
(FIG/'figure_contract.json').write_text(json.dumps({'methods':methods,'panel_images':60,'example_ids':chosen,
    'baseline_yolo_output_conf':.25,'shared_candidate_floor':.02,'new_image_selection':False,'new_api_calls':0},indent=2),encoding='utf-8')
print('Updated three-method figures and 60-image atlas')
