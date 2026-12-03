from pathlib import Path
import sys,os,csv,json,shutil
O=Path(__file__).parent
sys.path.insert(0,str(O/'python_deps'));os.environ['MPLCONFIGDIR']=str(O/'mplconfig')
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch,Rectangle
from PIL import Image
D=O/'data';F=O/'figures';F.mkdir(exist_ok=True)
plt.rcParams.update({'font.family':'sans-serif','font.sans-serif':['Microsoft YaHei','DejaVu Sans'],'font.size':9,'axes.titlesize':10,'axes.titleweight':'bold','axes.labelsize':9,'xtick.labelsize':8,'ytick.labelsize':8,'axes.spines.top':False,'axes.spines.right':False,'axes.linewidth':.6,'svg.fonttype':'none','pdf.fonttype':42,'legend.frameon':False,'savefig.facecolor':'white'})
blue='#3D6F91';purple='#8C6A9B';green='#357C6E';orange='#C77B57';gray='#7F8D98';light='#EDF3F6';ink='#263D4C'
def read(name):return list(csv.DictReader((D/name).open(encoding='utf-8-sig')))
def jload(name):return json.loads((D/name).read_text(encoding='utf8'))
def save(fig,name):
 if len(sys.argv)>1 and name not in sys.argv[1:]:plt.close(fig);return
 for txt in fig.findobj(match=matplotlib.text.Text):
  s=txt.get_text()
  for a,b in [('Dᵢ',r'$D_i$'),('Bᵢ',r'$B_i$'),('Mᵢ',r'$M_i$'),('cᵢ',r'$c_i^Y$'),('Cᵢ',r'$C_i$'),('t₀',r'$t_0$'),('Tₚ',r'$T_p$')]:s=s.replace(a,b)
  txt.set_text(s)
 for ext in ['pdf','svg','png']:fig.savefig(F/f'{name}.{ext}',dpi=600,bbox_inches='tight',pad_inches=.08)
 fig.savefig(F/f'{name}_preview.png',dpi=160,bbox_inches='tight',pad_inches=.08);plt.close(fig)
def plain(w=7.2,h=4):
 fig,ax=plt.subplots(figsize=(w,h));ax.set(xlim=(0,100),ylim=(0,100));ax.axis('off');return fig,ax
def box(ax,x,y,w,h,text,fc=light,ec=blue,fs=9):
 ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=.4,rounding_size=1.2',fc=fc,ec=ec,lw=.8));ax.text(x+w/2,y+h/2,text,ha='center',va='center',fontsize=fs,color=ink)
def arrow(ax,a,b,color=gray,ls='-'):
 ax.annotate('',xy=b,xytext=a,arrowprops=dict(arrowstyle='-|>',color=color,lw=1,linestyle=ls,shrinkA=2,shrinkB=2))
def title(ax,s):ax.set_title(s,loc='left',pad=10)
def grid(ax):ax.grid(axis='y',color='#DFE5E8',lw=.5);ax.set_axisbelow(True)

# 1. Separate online mechanism from offline evaluation.
fig,ax=plain(h=4.2)
for x,t in [(2,'a  感知识别'),(27,'b  选择性复核'),(52,'c  知识记录'),(77,'d  持续更新')]:ax.text(x,95,t,fontweight='bold',fontsize=10,color=ink)
box(ax,2,66,20,20,'RGB图像\n固定 YOLO11n-seg\n框 / 掩膜 / 类别 / 分数')
box(ax,27,66,20,20,'低分：暂缓\n中分：同类确认\n高分：直接接受',fc='#F0EBF4',ec=purple,fs=8.5)
box(ax,52,66,20,20,'accepted\n或 review_required\n均关联实例与来源',fc='#E8F2EE',ec=green)
box(ax,77,66,21,20,'新观测 / 复核冲突\n更新当前确认\n保留历史事件',fc='#E8F2EE',ec=green)
for x in [22,47,72]:arrow(ax,(x,76),(x+5,76))
box(ax,27,35,20,20,'输入：标记整图＋裁剪\n输出：Top-1＋证据\n保留原类别及几何',fc='#F7F4F8',ec=purple,fs=8.5);arrow(ax,(37,55),(37,66))
box(ax,52,35,46,20,'类别先验 → 实例状态 ← 来源事件\nscene_id · instance_id · detection event\n类别接受、处理资格、任务状态分别查询',fc='#F2F6F5',ec=green,fs=8);arrow(ax,(62,66),(62,55));arrow(ax,(87,66),(87,55))
ax.axhline(26,xmin=.02,xmax=.98,color=gray,ls='--',lw=.7)
ax.text(2,19,'离线评价',fontweight='bold',color=ink)
ax.text(23,17,'冻结 Mask 匹配：完整候选 / 定位有效子集\n最终输出 Box 匹配：五方案比较',fontsize=8.5,va='center')
ax.text(76,17,'GT 仅用于离线评价\n不进入在线路由',fontsize=8.5,va='center',color=orange)
save(fig,'fig01_framework')

# 2. Routing rather than generic YOLO textbook architecture.
fig,ax=plain(h=3.8)
box(ax,2,62,26,22,'RGB → 固定视觉前端\nconf 筛选 → NMS → max_det\n返回候选 Dᵢ=(Bᵢ,Mᵢ,cᵢ,Cᵢ)',fs=8.5)
box(ax,2,17,26,26,'开发：t₀=0.01 缓存\n运行：conf 与 Tₚ 对齐\nNMS IoU=0.70\n匹配 IoU=0.50（离线）',fs=8.5)
arrow(ax,(15,43),(15,62))
for y,t in [(77,'Cᵢ ≥ 0.80'),(47,'0.40 ≤ Cᵢ < 0.80'),(17,'Tₚ ≤ Cᵢ < 0.40')]:
 box(ax,36,y,23,15,t,fs=8.5);arrow(ax,(28,73),(36,y+7.5))
box(ax,70,77,28,15,'直接采用原类别\naccepted',fc='#E8F2EE',ec=green)
box(ax,70,42,28,25,'合法 Top-1 同类 → accepted\n分歧 / unknown / 失败\n→ review_required',fc='#F0EBF4',ec=purple,fs=8)
box(ax,70,12,28,20,'直接暂缓，不调用 VLM\nreview_required',fc='#F8EEE7',ec=orange,fs=8.5)
for y,z in [(84.5,84.5),(54.5,54.5),(24.5,22)]:arrow(ax,(59,y),(70,z))
ax.text(50,2,'Cᵢ 为未校准类别分数；复核不改框、掩膜、原类别及分数。',ha='center',fontsize=8.5,color=ink)
save(fig,'fig02_routing')

# 3. Relationship and state semantics.
fig,axs=plt.subplots(1,3,figsize=(7.2,3.6))
for ax in axs:ax.set(xlim=(0,100),ylim=(0,100));ax.axis('off')
for ax,tt in zip(axs,['a  候选观测','b  同场景确认','c  人工移除后观测']):title(ax,tt)
for ax in axs[:2]:
 box(ax,3,68,33,14,'Scene 0',fs=8);box(ax,62,68,33,14,'O1 实例',fc='#E8F2EE',ec=green,fs=8);arrow(ax,(36,75),(62,75));ax.text(49,83,'CONTAINS',ha='center',fontsize=6.5)
 box(ax,3,32,33,14,'D0 检测',fc='#F0EBF4',ec=purple,fs=8);arrow(ax,(19,46),(19,68));arrow(ax,(36,39),(70,68))
 box(ax,62,32,33,14,'wood',fc='#F9F0DD',ec=orange,fs=8);arrow(ax,(36,39),(62,39));ax.text(49,29,'PROPOSED',ha='center',fontsize=6.5)
arrow(axs[0],(78,68),(78,46));axs[0].text(81,57,'候选',fontsize=7)
arrow(axs[1],(78,68),(78,46),green);axs[1].text(80,56,'确认',fontsize=7,color=green)
axs[1].text(49,14,'R0 复核：关联 O1、当次检测与 wood\n合法同类响应 → 唯一当前确认',ha='center',fontsize=7)
ax=axs[2];box(ax,2,68,34,14,'Scene 0',fs=8);box(ax,64,68,34,14,'Scene 1',fs=8);arrow(ax,(36,75),(64,75));ax.text(50,84,'NEXT_SCENE',ha='center',fontsize=6.5)
box(ax,32,40,36,15,'T01 变化事件',fc='#F0EBF4',ec=purple,fs=8);arrow(ax,(36,55),(19,68));arrow(ax,(65,55),(81,68))
box(ax,32,9,36,16,'O1：completed',fc='#E8F2EE',ec=green,fs=8);arrow(ax,(50,40),(50,25));ax.text(54,31,'UPDATES',fontsize=6.5)
axs[0].text(50,10,'review_required / pending',ha='center',fontsize=7)
fig.text(.5,.01,'移除记录不新增 Scene 1—CONTAINS—O1；已有类别确认及 D0、R0 历史来源保留。',ha='center',fontsize=8)
fig.tight_layout(rect=(0,.06,1,1));save(fig,'fig03_knowledge')

# 4. Candidate count, matching loss and two conditional working points.
tp=[r for r in read('public_threshold_curve.csv') if float(r['threshold'])<=.05]
cal=jload('threshold_calibration.json')
fig,axs=plt.subplots(2,2,figsize=(7.2,5.5),layout='constrained')
a,b,c,d=axs.flat;x=np.arange(5)
a.barh(x,[int(r['candidates']) for r in tp],color=[gray,green,gray,gray,gray],height=.58)
for i,r in enumerate(tp):a.text(int(r['candidates'])+500,i,f"{int(r['candidates']):,}",va='center',fontsize=8)
a.set(yticks=x,yticklabels=[r['threshold'] for r in tp],xlabel='候选数',ylabel='$T_p$',xlim=(0,49000));a.invert_yaxis();title(a,'a  入口提高，返回候选减少')
loss=[19272-int(r['matched']) for r in tp];b.hlines(x,0,loss,color=gray);b.scatter(loss,x,c=[gray,green,orange,orange,orange],s=38,zorder=3)
for i,z in enumerate(loss):b.text(z+8,i,str(z),va='center',fontsize=8)
b.axvline(206,ls='--',color=orange,lw=1);b.text(210,4.65,'预算 206',fontsize=8,color=orange)
b.set(yticks=x,yticklabels=[r['threshold'] for r in tp],xlabel='相对 $T_p$=0.01 新增损失的 GT 数',xlim=(-10,405),ylim=(-.6,5));b.invert_yaxis();title(b,'b  已测可行最大入口为 0.02')
for ax,vals,is_high in [(c,[.7,.8,.85],True),(d,[.3,.4,.5,.6,.7],False)]:
 rs=[next(r for r in cal['grid'] if r['ta']==v) if is_high else next(r for r in cal['grid'] if r['ta']==.8 and r['tr']==v) for v in vals]
 prefix='high' if is_high else 'review';yp=[100*r[prefix+'_precision'] for r in rs];sel=.8 if is_high else .4
 ax.scatter(vals,yp,s=46,color=[green if v==sel else blue if is_high else purple for v in vals],zorder=4)
 for v,y,r in zip(vals,yp,rs):ax.annotate(f"{r[prefix+'_t']}/{r[prefix+'_n']}\n{y:.2f}%",(v,y),xytext=(0,10),textcoords='offset points',ha='center',fontsize=7.5)
 ax.axhline(95,color=gray,ls='--',lw=.8);ax.set(xticks=vals,ylim=(88,100),ylabel='条件接受精度 / %',xlabel='$T_a$' if is_high else '$T_r$（固定 $T_a$=0.80）');grid(ax)
title(c,'c  高分直接接受分支');title(d,'d  复核分支：精度并非单调增加')
c.set_xlim(.68,.875);d.set_xlim(.27,.73)
save(fig,'fig04_thresholds')

def candidates(name):
 rs=read(name)
 for r in rs:
  r['confidence']=float(r['confidence'])
  for k in ['correct','localized','accepted','vlm_required']:
   if k in r:r[k]=r[k]=='True'
 return rs
def curves(rows):
 order=sorted(rows,key=lambda r:(-r['confidence'],r['id']));out=[]
 for name,rr in [('置信度排序',order),('同类确认后排序',[r for r in order if r['accepted']])]:
  good=0
  for i,r in enumerate(rr,1):
   good+=r['correct'];out.append(dict(method=name,k=i,correct=good,wrong=i-good,coverage=100*i/len(rows),risk=100*(i-good)/i))
 return out
def risk(ax,rows,name):
 pts=curves(rows)
 for method,col in [('置信度排序',blue),('同类确认后排序',purple)]:
  z=[r for r in pts if r['method']==method];ax.plot([r['coverage'] for r in z],[r['risk'] for r in z],color=col,lw=1,label=method)
 z=[r for r in pts if r['method']=='同类确认后排序'][-1];ax.scatter(z['coverage'],z['risk'],marker='*',s=95,color=purple,zorder=6)
 ax.annotate(f"{z['wrong']}/{z['k']} 错误\n{z['risk']:.2f}%",(z['coverage'],z['risk']),xytext=(8,14),textcoords='offset points',fontsize=8,color=purple)
 ax.set(xlim=(0,100),ylim=(0,100),xlabel='接受覆盖率 / %',ylabel='接受错误率 / %');title(ax,name);grid(ax)
 return pts
test=candidates('test400_candidates.csv');loc=[r for r in test if r['localized']]
fig,axs=plt.subplots(2,2,figsize=(7.2,5.7),layout='constrained');a,b,c,d=axs.flat
pts=risk(a,test,'a  完整 Test400（N=400）');pts2=risk(b,loc,'b  定位有效子集（N=237）');a.legend(fontsize=7,loc='upper left')
for y,yy,v in [(1,69,72),(0,18,8)]:
 c.plot([yy,v],[y,y],color=gray,lw=2);c.scatter(yy,y,color=blue,s=48);c.scatter(v,y,color=purple,s=48,marker='D')
 c.annotate(str(yy),(yy,y),xytext=(-3,10),textcoords='offset points',ha='right',fontsize=9,color=blue);c.annotate(str(v),(v,y),xytext=(3,-16),textcoords='offset points',ha='left',fontsize=9,color=purple)
c.set(yticks=[0,1],yticklabels=['定位有效237项','完整400项'],xlim=(0,85),ylim=(-.6,1.6),xlabel='错误接受数（均保留122项正确候选）');title(c,'c  等正确保留量：两个集合结论不同')
vals=[122,8,64];left=0
for value,col,label in zip(vals,[green,orange,gray],['正确 122','类别错误 8','定位配对无效 64']):
 d.barh([0],[value],left=left,color=col,height=.5,label=label);d.text(left+value/2,0,str(value),ha='center',va='center',color='white',fontsize=8);left+=value
d.set(yticks=[],xlabel='完整 Test400 的接受候选数',xlim=(0,205),ylim=(-.8,1.3));d.legend(loc='upper left',fontsize=7,ncol=1);title(d,'d  194项接受结果的构成')
save(fig,'fig05_test400')
with (D/'risk_curve_points.csv').open('w',encoding='utf-8-sig',newline='') as f:
 rows=[dict(scope=s,**r) for s,pp in [('test_all',pts),('test_localized',pts2)] for r in pp];w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)

# 6. Comparisons on Box, then attribution on fixed Mask.
boxdata=read('box_comparison.csv');cols=[gray,'#B6BEC4',blue,purple,green]
fig=plt.figure(figsize=(7.2,5.5),layout='constrained');gs=fig.add_gridspec(2,2,height_ratios=[1.2,1]);a=fig.add_subplot(gs[0,0]);b=fig.add_subplot(gs[0,1]);c=fig.add_subplot(gs[1,:])
for r,col in zip(boxdata,cols):
 x,y=float(r['recall']),float(r['precision']);a.scatter(x,y,c=col,s=58);a.annotate(r['method'],(x,y),xytext=(5,5),textcoords='offset points',fontsize=9,color=col)
a.set(xlim=(60,96),ylim=(50,102),xlabel='正确实例召回 $R_{out}$ / %',ylabel='输出精度 $P_{out}$ / %');grid(a);title(a,'a  五个固定配置：精度—召回取舍')
yy=np.arange(5);u=np.array([int(r['unmatched']) for r in boxdata]);m=np.array([int(r['misclassified']) for r in boxdata]);b.barh(yy,u,color=gray,label='未匹配');b.barh(yy,m,left=u,color=orange,label='已匹配但类别错')
for i,z in enumerate(u+m):b.text(z+10,i,str(z),va='center',fontsize=8)
b.set(yticks=yy,yticklabels=[r['method'] for r in boxdata],xlim=(0,710),xlabel='错误输出数（各方案最终 Box 匹配）');b.invert_yaxis();b.legend(fontsize=7);title(b,'b  最终输出的错误来源')
fates=read('fixed_mask_fates.csv');left=np.zeros(2)
for key,label,col in [('low_deferred','低分暂缓',gray),('vlm_deferred','VLM额外暂缓',purple),('accepted','最终接受',green)]:
 v=np.array([int(r[key]) for r in fates]);c.barh([1,0],v,left=left,color=col,height=.5,label=label)
 for y,l,z in zip([1,0],left,v):c.text(l+z/2,y,str(z),ha='center',va='center',color='white',fontsize=8)
 left+=v
c.set(yticks=[1,0],yticklabels=['原正确 937项','原错误 629项'],xlabel='候选数（1566项固定 Mask 匹配）',xlim=(0,990),ylim=(-.6,1.6));c.legend(loc='upper right',ncol=3,fontsize=8);title(c,'c  冻结候选去向：VLM暂缓77项错误，同时暂缓37项正确')
save(fig,'fig06_outputs')

# 7. Representative cases: identical recorded images, no generative manipulation.
cases=jload('representative_cases.json');fig,axs=plt.subplots(2,4,figsize=(7.2,5.2),gridspec_kw={'height_ratios':[1,.6]})
decision_labels={(True,True):'正确接受',(True,False):'错误暂缓',(False,True):'错误接受',(False,False):'正确暂缓'}
labels=[f"{chr(97+k)}  {decision_labels[(bool(r['correct']),bool(r['accepted']))]}" for k,r in enumerate(cases)]
for k,(r,label) in enumerate(zip(cases,labels)):
 ax=axs[0,k];ax.imshow(Image.open(D/r['image_path']));ax.axis('off');title(ax,label)
 ax=axs[1,k];ax.imshow(Image.open(D/r['crop_path']));ax.axis('off')
 s=f"{r['id']}\nYOLO: {r['yolo_class']}\nC={r['confidence']:.3f}\nVLM: {r['vlm_top1']}\nGT: {r['gt_class']}"
 ax.text(.5,-.07,s,transform=ax.transAxes,ha='center',va='top',fontsize=7.3)
fig.subplots_adjust(left=.01,right=.99,top=.92,bottom=.26,wspace=.09,hspace=.08)
save(fig,'fig07_cases')

# 8. Redraw from the saved image and final predictions, with enlarged same-region panels.
v=jload('I026_visualization.json');im=Image.open(D/v['image']);W,H=im.size
allpred=v['methods']['M0_Tp'];accepted={r['id'] for r in candidates('same60_candidates.csv') if r['accepted']}
config=[('M0 · YOLO 0.25',[r for r in allpred if r['confidence']>=.25],blue),('M3 · 整图VLM',v['methods']['M1_whole_VLM'],purple),('M4 · 选择性',[r for r in allpred if r['id'] in accepted],green)]
assert [len(r) for _,r,_ in config]==[38,35,31]
target=next(r for r in allpred if r['id']=='I026_p033');bb=np.array(target['bbox'])*[W,H,W,H];cx=(bb[0]+bb[2])/2;cy=(bb[1]+bb[3])/2;rw=(bb[2]-bb[0])*1.8;rh=max((bb[3]-bb[1])*2.3,rw*.55)
fig,axs=plt.subplots(2,3,figsize=(7.2,4.5))
for k,(name,rr,col) in enumerate(config):
 for row in [0,1]:
  ax=axs[row,k];ax.imshow(im);ax.axis('off')
  for r in rr:
   x1,y1,x2,y2=np.array(r['bbox'])*[W,H,W,H];ax.add_patch(Rectangle((x1,y1),x2-x1,y2-y1,fill=False,ec=col,lw=.55))
  if row==0:
   ax.set_title(f'{name}\n{len(rr)}项输出',fontsize=9,loc='left');ax.add_patch(Rectangle((cx-rw/2,cy-rh/2),rw,rh,fill=False,ec='#DFB34F',ls='--',lw=.8))
  else:
   ax.set(xlim=(max(0,cx-rw/2),min(W,cx+rw/2)),ylim=(min(H,cy+rh/2),max(0,cy-rh/2)))
   if k==2:ax.add_patch(Rectangle((bb[0],bb[1]),bb[2]-bb[0],bb[3]-bb[1],fill=False,ec=orange,ls='--',lw=1))
 for ax in axs[:,k]:ax.set_aspect('equal',adjustable='box')
axs[1,0].text(.5,-.08,'目标原预测：hard_plastic\nC=0.770；GT：metal',transform=axs[1,0].transAxes,ha='center',va='top',fontsize=8)
axs[1,1].text(.5,-.08,'整图方案独立输出\n框与目标级候选分别评价',transform=axs[1,1].transAxes,ha='center',va='top',fontsize=8)
axs[1,2].text(.5,-.08,'目标级VLM：metal → 暂缓\n橙色虚框仅作位置提示',transform=axs[1,2].transAxes,ha='center',va='top',fontsize=8)
fig.subplots_adjust(left=.01,right=.99,top=.92,bottom=.14,hspace=.05,wspace=.05);save(fig,'fig08_I026')

# 10. Crop the two empirical panels from the original composite without retouching pixels.
original=Image.open(O/'original_media'/'image10.png');w,h=original.size
rgb=[original.crop((round(w*.061),round(h*.171),round(w*.464),round(h*.511))),original.crop((round(w*.537),round(h*.171),round(w*.940),round(h*.511)))]
fig=plt.figure(figsize=(7.2,4.6));gs=fig.add_gridspec(2,2,height_ratios=[1.5,1]);a=fig.add_subplot(gs[0,0]);b=fig.add_subplot(gs[0,1]);c=fig.add_subplot(gs[1,:])
for ax,img,tt in [(a,rgb[0],'a  Scene C0 · 人工移除前'),(b,rgb[1],'b  Scene C1 · 人工移除后')]:ax.imshow(img);ax.axis('off');title(ax,tt)
c.set(xlim=(0,100),ylim=(0,100));c.axis('off')
box(c,1,38,29,45,'类别接受\nmineral_aggregate\nC=0.930 → 高分直通',fc=light,fs=8.5)
box(c,36,38,29,45,'来源关联\nC0 → C1\n变化事件关联指定目标',fc='#F0EBF4',ec=purple,fs=8.5)
box(c,71,38,28,45,'任务更新\nremoved → completed\nattempt_count=0',fc='#E8F2EE',ec=green,fs=8.5)
arrow(c,(30,60),(36,60));arrow(c,(65,60),(71,60));c.text(50,12,'洋红轮廓沿用原预测掩膜；跨帧目标由人工指定；该例未调用VLM，也未执行机器人动作。',ha='center',fontsize=8)
fig.subplots_adjust(left=.02,right=.98,top=.91,bottom=.01,hspace=.1,wspace=.08);save(fig,'fig10_RGB')

# Preserve the actual application screenshot in the appendix.
for n,src in [('figB1_interface','image12.png')]:
 im=Image.open(O/'original_media'/src)
 fig,ax=plt.subplots(figsize=(7.2,7.2*im.height/im.width));ax.imshow(im);ax.axis('off');fig.subplots_adjust(0,0,1,1);save(fig,n)

# 9. Per-image distributions and matched points; no synthetic replicates.
cost=read('api_per_image.csv');whole=np.array([float(r['whole_seconds']) for r in cost]);target=np.array([float(r['target_seconds']) for r in cost])
fig,axs=plt.subplots(1,3,figsize=(7.2,3.3),layout='constrained');a,b,c=axs
bp=a.boxplot([whole,target],positions=[0,1],widths=.48,showfliers=False,patch_artist=True,medianprops={'color':'black','linewidth':1})
for patch,col in zip(bp['boxes'],[purple,green]):patch.set(facecolor=col,alpha=.3)
for x,values,col in [(0,whole,purple),(1,target,green)]:
 offsets=(np.arange(len(values))%9-4)*.025;a.scatter(x+offsets,values,s=8,alpha=.65,color=col,linewidths=0)
a.set(xticks=[0,1],xticklabels=['整图VLM','选择性'],ylabel='每图累计请求耗时 / s',ylim=(0,max(whole.max(),target.max())*1.13));title(a,'a  各60张图像的耗时分布');grid(a)
mx=max(whole.max(),target.max())*1.06;b.plot([0,mx],[0,mx],ls='--',lw=.8,color=gray);b.scatter(whole,target,s=18,c=green,alpha=.75);b.set(xlim=(0,mx),ylim=(0,mx),xlabel='整图VLM / s',ylabel='选择性 / s');b.set_aspect('equal',adjustable='box');title(b,'b  同图配对累计耗时')
ins=np.array([92020,336437])/1000;outs=np.array([127781,31907])/1000;c.bar([0,1],ins,color=blue,width=.55,label='输入');c.bar([0,1],outs,bottom=ins,color=orange,width=.55,label='输出')
for x,z in enumerate(ins+outs):c.text(x,z+8,f'{z:.1f}',ha='center',fontsize=8)
c.set(xticks=[0,1],xticklabels=['整图VLM','选择性'],ylabel='已记录总 token / 千',ylim=(0,425));c.legend(fontsize=8);title(c,'c  总 token 及输入输出构成')
save(fig,'fig09_resources')

# 11. Categorical matrix, three separate status dimensions per sequence.
seq=jload('knowledge_sequences.json');fig,ax=plt.subplots(figsize=(7.2,4.3));ax.set(xlim=(-2.9,8),ylim=(-.9,10.3));ax.axis('off')
stages=['候选\nS0','确认\nS0','新观测\nS1','冲突/失败\nS1','计划重观测\nS1','重观测\nS2','再确认\nS2','人工移除\nS3']
for i,t in enumerate(stages):ax.text(i+.5,9.7,t,ha='center',va='center',fontsize=7.5)
short={'wood':'wood','hard_plastic':'hard\nplastic','soft_plastic':'soft\nplastic','tile':'tile',None:'无'}
for k,case in enumerate(seq):
 base=8-k*3;ax.text(-2.8,base-.6,case['name'].replace('_','\n'),fontsize=8,va='center')
 for j,(key,label) in enumerate([('confirmed_category','当前确认'),('recognition_status','识别状态'),('task_status','任务状态')]):
  y=base-j*.75;ax.text(-.1,y+.27,label,ha='right',va='center',fontsize=7.5)
  for i,s in enumerate(case['steps']):
   v=s['B_current'][key];col=('#E8F2EE' if v in ['accepted','completed','wood','tile','hard_plastic','soft_plastic'] else '#EEE7F2' if v=='processing' else '#EEF0F2')
   ax.add_patch(Rectangle((i+.03,y),.94,.57,fc=col,ec='white',lw=.6))
   tx=short.get(v,v);tx={'review_required':'待复核','accepted':'已接受','pending':'待处理','processing':'处理中','completed':'已完成'}.get(tx,tx)
   ax.text(i+.5,y+.285,tx,ha='center',va='center',fontsize=6.8)
ax.text(2.6,-.7,'A 与 B 当前状态：24/24 一致；B 追加24条事件，3/3序列可回查历史依据。',ha='center',fontsize=8)
fig.subplots_adjust(left=.01,right=.99,top=.99,bottom=.02);save(fig,'fig11_states')
med=[r for r in candidates('same60_candidates.csv') if r['vlm_required']];fig,axs=plt.subplots(1,2,figsize=(7.2,3.2),layout='constrained');risk(axs[0],med,'a  完整复核候选（N=221）');risk(axs[1],[r for r in med if r['localized']],'b  定位有效子集（N=135）');axs[0].legend(fontsize=7);save(fig,'figD1_same60_risk')

# Contact sheets for QA.
ims=[]
for p in sorted(F.glob('*_preview.png')):
 im=Image.open(p).convert('RGB');im.thumbnail((710,500));tile=Image.new('RGB',(730,530),'#eeeeee');tile.paste(im,((730-im.width)//2,20));ims.append((p.name,tile))
from PIL import ImageDraw
for start in range(0,len(ims),4):
 sheet=Image.new('RGB',(1460,1060),'white')
 for i,(name,tile) in enumerate(ims[start:start+4]):ImageDraw.Draw(tile).text((5,510),name,fill='black');sheet.paste(tile,((i%2)*730,(i//2)*530))
 sheet.save(O/f'new_contact_{start//4}.jpg')
print('Exported',len(ims),'figures in PNG/PDF/SVG.')
