from pathlib import Path
import json,csv,shutil
import numpy as np
from PIL import Image,ImageDraw
import cv2
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Rectangle,Patch
import matplotlib.patheffects as pe
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'paper_experiments/figure_packages/color_mask_comparison_20261102';OUT.mkdir(parents=True,exist_ok=True)
load=lambda p:json.loads(p.read_text(encoding='utf8'))
vis=load(ROOT/'artifacts/whole_target_v3_same_images_20261016/visualization_data.json');res=load(ROOT/'artifacts/ta80_revision_20261019/result.json')['candidates'];targets=load(ROOT/'artifacts/threshold_mechanism_examples_20261020/inventory.json')['targets']
classes=['mineral_aggregate','tile','wood','gypsum_board','foam','metal','soft_plastic','hard_plastic','paperboard','glass']
colors=dict(zip(classes,['#526DE8','#F19545','#53B795','#EFBDCF','#53D6D0','#EE6267','#DCCB37','#66CF4B','#AE62D7','#58B8E7']))
names={c:c.replace('_',' ') for c in classes};names['mineral_aggregate']='mineral aggregate'
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9,'svg.fonttype':'none','pdf.fonttype':42})
records=[];audit=[]
for iid,tid in [('I045','I045_p034'),('I026','I026_p033')]:
 v=next(x for x in vis if x['id']==iid);tar=next(t for t in targets if t['id']==tid);rr=[r for r in res if r['image_id']==iid];accepted={r['id'] for r in rr if r['accepted']};allp=v['methods']['M0_Tp'];pure=[p for p in allp if p['confidence']>=.25];selected=[p for p in allp if p['id'] in accepted];whole=v['methods']['M1_whole_VLM'];raw=Image.open(v['image']).convert('RGB');w,h=raw.size
 pred=next(p for p in allp if p['id']==tid);assert tid not in accepted and tar['vlm_top1']==tar['gt_class']
 box=np.array(tar['bbox'])*[w,h,w,h];cx=(box[0]+box[2])/2;cy=(box[1]+box[3])/2;rw=min(w,max(box[2]-box[0]+90,430));rh=min(h,max(box[3]-box[1]+70,rw*.43));l=max(0,min(w-rw,cx-rw/2));t=max(0,min(h-rh,cy-rh/2));roi=[l,t,l+rw,t+rh]
 rec={'id':iid,'target':tar,'methods':[pure,whole,selected],'roi':roi,'raw':raw,'original_target':pred};records.append(rec);raw.save(OUT/f'{iid}_original.png')
 audit.append({'image':iid,'target':tar,'output_counts':[len(pure),len(whole),len(selected)],'methods':{'yolo':pure,'whole_vlm':whole,'selective':selected},'roi':roi,'case_selection':'Existing post-hoc mechanism examples from fixed 60-image experiment; not new independent evidence.'})
 for p in allp:
  r=next((r for r in rr if r['id']==p['id']),{})
  if 'mask_polygon' in p and p['id'] in accepted:
   assert next(q for q in selected if q['id']==p['id'])['mask_polygon']==p['mask_polygon']
 # Save all candidates as an inspectable review table.
 with (OUT/f'{iid}_candidate_audit.csv').open('w',encoding='utf-8-sig',newline='') as f:
  wr=csv.writer(f);wr.writerow(['candidate_id','yolo_class','confidence','display_yolo_conf025','selective_accepted','route','vlm_top1','fixed_match_correct','localization_valid'])
  for p in allp:
   r=next((r for r in rr if r['id']==p['id']),{});wr.writerow([p['id'],p['class_name'],p['confidence'],p['confidence']>=.25,p['id'] in accepted,r.get('route'),r.get('vlm_top1'),r.get('correct'),r.get('localized',r.get('localization_valid'))])

def anchor(poly,w,h):
 mask=np.zeros((h,w),np.uint8);cv2.fillPoly(mask,[np.asarray(poly,dtype=np.int32)],1);dist=cv2.distanceTransform(mask,cv2.DIST_L2,3);yy,xx=np.unravel_index(np.argmax(dist),dist.shape);return xx,yy

def render(ax,rec,method,detail=False):
 raw=rec['raw'];w,h=raw.size;roi=rec['roi'] if detail else [0,0,w,h];preds=rec['methods'][method];ax.imshow(raw)
 for p in sorted(preds,key=lambda p:(p['bbox'][2]-p['bbox'][0])*(p['bbox'][3]-p['bbox'][1]),reverse=True):
  x1,y1,x2,y2=np.array(p['bbox'])*[w,h,w,h]
  if x2<roi[0] or x1>roi[2] or y2<roi[1] or y1>roi[3]:continue
  col=colors.get(p['class_name'],'#C5CDD1');poly=p.get('mask_polygon')
  if method!=1 and poly:
   ax.add_patch(Polygon(poly,fc=col,ec='none',alpha=.56,zorder=2));ax.add_patch(Polygon(poly,fill=False,ec=col,alpha=.95,lw=.7,zorder=3));cx,cy=anchor(poly,w,h)
  else:
   ax.add_patch(Rectangle((x1,y1),x2-x1,y2-y1,fill=False,ec=col,lw=.9,zorder=3));cx=(x1+x2)/2;cy=(y1+y2)/2
  if not (roi[0]<=cx<=roi[2] and roi[1]<=cy<=roi[3]):continue
  label=names.get(p['class_name'],p['class_name']);
  if detail and 'confidence' in p:label+=f" {p['confidence']:.2f}"
  # Keep labels attached to their actual masks; never shift geometry to improve appearance.
  cy=max(roi[1]+(roi[3]-roi[1])*.055,min(roi[3]-(roi[3]-roi[1])*.055,cy))
  margin=(roi[2]-roi[0])*.13;ha='left' if cx<roi[0]+margin else ('right' if cx>roi[2]-margin else 'center')
  tt=ax.text(cx,cy,label,color='white',fontsize=7.7 if detail else 5.6,ha=ha,va='center',zorder=8,clip_on=True)
  tt.set_path_effects([pe.withStroke(linewidth=1.7,foreground='#18202A')])
 if method==2:
  poly=rec['original_target']['mask_polygon'];ax.add_patch(Polygon(poly,fill=False,ec='#FFF044',ls=(0,(3,2)),lw=1.2,zorder=10))
  if detail:ax.text(.5,.025,'review_required — not an automatic output',transform=ax.transAxes,ha='center',va='bottom',fontsize=8,color='#343434',bbox=dict(fc='white',ec='none',alpha=.92),zorder=12)
 ax.set_xlim(roi[0],roi[2]);ax.set_ylim(roi[3],roi[1]);ax.axis('off')

def legend(fig,y):
 fig.legend(handles=[Patch(facecolor=colors[c],label=names[c]) for c in classes],loc='lower center',bbox_to_anchor=(.5,y),ncol=5,frameon=False,fontsize=8,handlelength=1.15,columnspacing=1.7)
def save(fig,name):
 for ext in ['png','pdf','svg']:fig.savefig(OUT/f'{name}.{ext}',dpi=450,facecolor='white',bbox_inches='tight')
 fig.savefig(OUT/f'{name}_preview.png',dpi=130,facecolor='white',bbox_inches='tight');plt.close(fig)

fig,axs=plt.subplots(3,2,figsize=(13,11.2));fig.subplots_adjust(left=.145,right=.99,top=.94,bottom=.10,wspace=.035,hspace=.15)
labels=['YOLO11-seg\nconf = 0.25','Whole-image\nQwen VLM','YOLO + Qwen\nselective confirmation']
for j,rec in enumerate(records):
 for k in range(3):
  ax=axs[k,j];render(ax,rec,k)
  if k==0:ax.set_title(f"Scene {rec['id']}  |  target reference: {names[rec['target']['gt_class']]}",fontsize=11,pad=9)
  if j==0:ax.text(-.035,.5,labels[k],transform=ax.transAxes,ha='right',va='center',fontsize=10,fontweight='bold')
  ax.text(.01,-.045,f"{len(rec['methods'][k])} {'boxes; no masks' if k==1 else 'output masks'}",transform=ax.transAxes,fontsize=8,color='#43515D')
legend(fig,.025);fig.text(.145,.008,'Shared class colours. Yellow dashed contours mark withheld targets only; accepted masks and labels are unchanged.',fontsize=8,color='#52616B')
save(fig,'两场景三方法_彩色掩膜总览')
for rec in records:
 fig,axs=plt.subplots(2,3,figsize=(15,7.8),gridspec_kw={'height_ratios':[1,.62]});fig.subplots_adjust(left=.015,right=.985,top=.90,bottom=.17,wspace=.035,hspace=.18)
 titles=['YOLO11-seg (conf = 0.25)','Whole-image Qwen VLM','Selective confirmation']
 for j in range(3):
  render(axs[0,j],rec,j);axs[0,j].set_title(f"{titles[j]}\n{len(rec['methods'][j])} outputs",fontsize=11,pad=8)
  roi=rec['roi'];axs[0,j].add_patch(Rectangle((roi[0],roi[1]),roi[2]-roi[0],roi[3]-roi[1],fill=False,ec='#FFF044',ls=(0,(3,2)),lw=1,zorder=11))
  render(axs[1,j],rec,j,True);axs[1,j].set_title('Same-region detail',fontsize=9,pad=5)
 tar=rec['target'];fig.suptitle(f"Scene {rec['id']}: semantic disagreement with unchanged instance geometry",fontsize=13,y=.99)
 fig.text(.025,.115,f"Target {tar['id']}  |  YOLO: {names[tar['yolo_class']]} ({tar['confidence']:.3f})  |  Target verifier: {names[tar['vlm_top1']]}  |  Decision: review_required",fontsize=10)
 fig.text(.025,.087,f"Dataset reference: {names[tar['gt_class']]}  |  Original mask IoU: {tar['mask_iou']:.3f}  |  Target-verifier response is separate from whole-image VLM outputs.",fontsize=9,color='#52616B')
 legend(fig,.012);save(fig,f"{rec['id']}_三方法_彩色掩膜与局部放大")
(OUT/'evidence.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf8')
print([(x['image'],x['output_counts']) for x in audit])
