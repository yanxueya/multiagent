"""Draw traceable quantitative panels and the full 60-image comparison atlas."""
from pathlib import Path
import csv,json,sys
import numpy as np
from PIL import Image,ImageDraw,ImageFont
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
OUT=ROOT/'artifacts/whole_target_v3_same_images_20261016'
FIG=OUT/'figures';FIG.mkdir(exist_ok=True)
result=json.loads((OUT/'result.json').read_text(encoding='utf-8'));assert result['status']=='complete'
details=json.loads((OUT/'visualization_data.json').read_text(encoding='utf-8'))
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':7,'svg.fonttype':'none','pdf.fonttype':42,
                     'axes.spines.top':False,'axes.spines.right':False})
methods=['M0_0.40','M0_0.80','M1_whole_VLM','M1_coordinate_sensitivity','M2_selective']
names=['YOLO ≥0.40','YOLO ≥0.80','Whole VLM strict','Whole VLM units*','Selective YOLO+VLM']
colors=['#7194b1','#b0c3d2','#c2b5d4','#9d87b7','#6a9e8a']
with (FIG/'common_box_source.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow(['domain','method','D','G','M','T','precision','correct_recognition_recall'])
    for domain in ('public','lab'):
        for method in methods:
            z=result['common_box_results'][domain][method]
            w.writerow([domain,method,z['D'],z['G'],z['M'],z['T'],z['output_precision']['value'],z['correct_recognition_recall']['value']])
fig,axs=plt.subplots(1,2,figsize=(183/25.4,90/25.4),layout='constrained')
for ax,domain in zip(axs,['public','lab']):
    x=np.arange(len(methods));width=.36
    for offset,(metric,label,alpha) in zip([-.18,.18],[('output_precision','Output precision',1),('correct_recognition_recall','Correct recognition recall',.48)]):
        vals=[result['common_box_results'][domain][m][metric]['value'] for m in methods]
        bars=ax.bar(x+offset,[100*v if v is not None else 0 for v in vals],width,
                    color=colors,alpha=alpha,label=label,edgecolor='white',linewidth=.4)
        for bar,v in zip(bars,vals):
            ax.text(bar.get_x()+bar.get_width()/2,bar.get_height()+1.3,'NA' if v is None else f'{100*v:.1f}',
                    ha='center',va='bottom',fontsize=5.8,rotation=90)
    ax.set_xticks(x,names,rotation=38,ha='right',fontsize=6)
    ax.set_ylim(0,114);ax.set_yticks([0,20,40,60,80,100]);ax.set_ylabel('Percent (%)')
    ax.set_title(f'{domain.capitalize()} ({48 if domain=="public" else 12} images)',fontsize=8)
    ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True)
axs[0].legend(fontsize=6,loc='upper left',frameon=False)
for ext in ('png','svg','pdf'):fig.savefig(FIG/f'common_box_comparison.{ext}',dpi=600)
fig.savefig(FIG/'common_box_comparison_preview.png',dpi=170);plt.close(fig)

# Same-candidate diagnostic, using only frozen target responses.
fig,axs=plt.subplots(1,2,figsize=(183/25.4,76/25.4),layout='constrained');curve_rows=[]
for ax,(scope,title) in zip(axs,[('medium','All public medium candidates'),('medium_localized','Localization-valid medium subset')]):
    pool=[r for r in result['candidates'] if r['domain']=='public' and .4<=r['confidence']<.8 and (scope=='medium' or r['localized'])]
    for mode,color in [('YOLO confidence','#376c95'),('YOLO + VLM','#8c649d')]:
        rows=sorted([r for r in pool if mode=='YOLO confidence' or r['accepted']],key=lambda r:(-r['confidence'],r['id']))
        hits=np.cumsum([r['correct'] for r in rows]);n=np.arange(1,len(rows)+1)
        ax.plot(100*n/len(pool),100*(n-hits)/n,color=color,label=mode,lw=1.2)
        curve_rows.extend([scope,mode,int(k),int(good),len(pool),float(k/len(pool)),float((k-good)/k)] for k,good in zip(n,hits))
    z=result['same_candidate_mask_results']['public_'+scope]
    if z['accepted']:ax.scatter([100*z['coverage']],[100*z['risk']],marker='*',s=50,color='#663b79',zorder=5)
    ax.set(xlim=(0,103),ylim=(0,None),xlabel='Accepted coverage (%)',ylabel='Accepted error risk (%)')
    ax.set_title(f'{title}\nn={len(pool)}',fontsize=8);ax.grid(alpha=.15)
axs[0].legend(fontsize=6,loc='lower right')
for ext in ('png','svg','pdf'):fig.savefig(FIG/f'medium_risk_coverage.{ext}',dpi=600)
fig.savefig(FIG/'medium_risk_coverage_preview.png',dpi=170);plt.close(fig)
with (FIG/'medium_risk_source.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow(['scope','selector','accepted','correct','N','coverage','risk']);w.writerows(curve_rows)
if '--quant-only' in sys.argv:sys.exit(0)

palette={'mineral_aggregate':'#d99871','tile':'#8f93cf','wood':'#92ac67','gypsum_board':'#c9b7dc',
 'foam':'#86c5c0','metal':'#b1bdcf','soft_plastic':'#d7a7c9','hard_plastic':'#7dadd0',
 'paperboard':'#cfb56e','glass':'#a2d1a1','unknown':'#909090'}
fontpath=Path('C:/Windows/Fonts/arial.ttf')
font=lambda size:ImageFont.truetype(str(fontpath),size)

def label_layout(draw,items,size):
    occupied=[]
    W,H=size
    for text,point,color in items:
        f=font(21);w=int(draw.textlength(text,font=f))+10;h=28
        cx,cy=point;x=min(max(2,cx-w/2),W-w-2);y=min(max(2,cy-h/2),H-h-2)
        options=[(x,y)]+[(min(max(2,cx-w/2+dx),W-w-2),min(max(2,cy+dy),H-h-2))
                        for dy in (-38,38,-72,72,-108,108) for dx in (0,-45,45)]
        def overlap(p):
            a,b=p;return sum(max(0,min(a+w,c+w2)-max(a,c))*max(0,min(b+h,d+h2)-max(b,d))
                            for c,d,w2,h2 in occupied)
        x,y=min(options,key=overlap);occupied.append((x,y,w,h))
        if abs(x+w/2-cx)+abs(y+h/2-cy)>30:draw.line((cx,cy,x+w/2,y+h/2),fill=color,width=1)
        draw.rounded_rectangle((x,y,x+w,y+h),radius=3,fill=(255,255,255,235),outline=color,width=2)
        draw.text((x+5,y+2),text,font=f,fill=(15,15,15))


def panel(original,preds,kind,title):
    im=original.copy().convert('RGBA');W,H=im.size;overlay=Image.new('RGBA',im.size)
    d=ImageDraw.Draw(overlay);labels=[]
    for i,p in enumerate(preds,1):
        color=palette[p['class_name']];rgb=tuple(int(color[j:j+2],16) for j in (1,3,5))
        b=p['bbox'];box=[b[0]*W,b[1]*H,b[2]*W,b[3]*H]
        if kind=='mask':
            points=[(x*W/original.info['raw_w'],y*H/original.info['raw_h']) for x,y in p['mask_polygon']]
            if len(points)>=3:d.polygon(points,fill=rgb+(88,),outline=rgb+(255,));d.line(points+[points[0]],fill=rgb+(255,),width=2)
        elif kind=='gt':
            points=[(x*W/original.info['raw_w'],y*H/original.info['raw_h']) for x,y in p['polygon']]
            if len(points)>=3:d.polygon(points,fill=rgb+(70,),outline=rgb+(255,))
        else:d.rectangle(box,outline=rgb+(255,),width=3)
        pid=p.get('id',f'o{i:02d}').split('_')[-1]
        labels.append((pid+' '+p['class_name'],((box[0]+box[2])/2,(box[1]+box[3])/2),rgb))
    im=Image.alpha_composite(im,overlay);d=ImageDraw.Draw(im);label_layout(d,labels,im.size)
    canvas=Image.new('RGB',(W,H+54),'white');canvas.paste(im.convert('RGB'),(0,54))
    ImageDraw.Draw(canvas).text((14,11),title,font=font(26),fill='black')
    return canvas


atlas=OUT/'image_comparisons';atlas.mkdir(exist_ok=True)
index=[]
for row in details:
    with Image.open(row['image']) as raw:
        original=raw.convert('RGB');rw,rh=original.size;original.thumbnail((1600,1200),Image.Resampling.LANCZOS)
    original.info.update(raw_w=rw,raw_h=rh)
    meth=row['methods']
    selected=[('YOLO >=0.40',meth['M0_0.40'],'mask'),
              ('Whole VLM strict',meth['M1_whole_VLM'],'box'),
              ('Selective YOLO + VLM',meth['M2_selective'],'mask')]
    panels=[panel(original,p,k,f'{title} | n={len(p)}') for title,p,k in selected]
    W,H=panels[0].size;canvas=Image.new('RGB',(3*W+24,H+48),'white');draw=ImageDraw.Draw(canvas)
    draw.text((12,8),f'{row["id"]} | {row["source"]} | original GT={len(row["gt"])} | whole response: {row["whole_state"]}',font=font(25),fill='black')
    for i,p in enumerate(panels):canvas.paste(p,(i*(W+12),48))
    path=atlas/f'{row["id"]}_three_methods.png';canvas.save(path,optimize=True)
    # Separate native GT + coordinate diagnostic, never substitute it silently.
    panels=[panel(original,row['gt'],'gt',f'Original GT | n={len(row["gt"])}'),
            panel(original,meth['M1_coordinate_sensitivity'],'box','Whole VLM coordinate-units sensitivity')]
    check=Image.new('RGB',(2*W+12,H),'white')
    for i,p in enumerate(panels):check.paste(p,(i*(W+12),0))
    check.save(atlas/f'{row["id"]}_gt_units.png',optimize=True)
    index.append({'id':row['id'],'source':row['source'],'file':path.name})

html='<!doctype html><meta charset="utf-8"><title>Frozen same-image comparison</title><style>body{font-family:Arial;margin:24px;background:#f6f7f9}img{width:100%;height:auto;background:white}section{padding:16px;margin-bottom:24px;background:white}a{color:#234e77}</style><h1>V3 同图比较 全部60张</h1><p>三列：YOLO≥0.40、整图VLM严格输出、选择性YOLO+VLM。掩膜来自YOLO；VLM不改类、不改掩膜。GT与坐标单位诊断另列。</p>'
for row in index:
    html+=f'<section><h2>{row["id"]} {row["source"]}</h2><a href="{row["file"]}">打开原尺寸三方法图</a> | <a href="{row["id"]}_gt_units.png">GT与坐标单位诊断</a><img loading="lazy" src="{row["file"]}"></section>'
(atlas/'index.html').write_text(html,encoding='utf-8')
# Report examples are fixed by original selection rank, not outcome.
chosen=[next(r for r in details if r['source']==s) for s in ('codd','instseg','glassdebris','lab')]
for row in chosen:
    with Image.open(atlas/f'{row["id"]}_three_methods.png') as im:
        im.thumbnail((2400,1600),Image.Resampling.LANCZOS);im.save(FIG/f'example_{row["source"]}.png')
(FIG/'figure_contract.json').write_text(json.dumps({'backend':'Python','examples':[r['id'] for r in chosen],
    'selection':'first frozen hash-ranked image from each source, before reading outcomes',
    'all60_available':True,'mask_origin':'YOLO only; VLM never provides masks',
    'whole_compatibility':'secondary diagnostic, not silently substituted'},indent=2),encoding='utf-8')
print('Figures and 60-image atlas ready:',FIG)
