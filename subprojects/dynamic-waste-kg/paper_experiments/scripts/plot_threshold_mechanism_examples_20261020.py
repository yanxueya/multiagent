"""Reproduce threshold-count mechanisms and cached, confirmation-only examples."""
from pathlib import Path
import json, csv
import numpy as np
from PIL import Image
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle
import matplotlib.patheffects as pe

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"artifacts/threshold_mechanism_examples_20261020"
FIG=OUT/"figures";FIG.mkdir(exist_ok=True)
load=lambda p:json.loads(p.read_text(encoding="utf8"))
cal=load(ROOT/"artifacts/joint_threshold_revision_20261019/calibration.json")
inv=load(OUT/"inventory.json")
result=load(ROOT/"artifacts/ta80_revision_20261019/result.json")
vis=load(ROOT/"artifacts/whole_target_v3_same_images_20261016/visualization_data.json")
key=load(ROOT/"artifacts/whole_target_v3_same_images_20261016/evaluation_key.json")
plt.rcParams.update({"font.family":"DejaVu Sans","font.size":9,"axes.titlesize":10,
                     "axes.spines.top":False,"axes.spines.right":False,
                     "svg.fonttype":"none","pdf.fonttype":42})
GREEN="#277C67";RED="#C36B52";BLUE="#35678F";PURPLE="#8660A0"
def save(fig,name):
    for ext in ["png","pdf","svg"]:
        fig.savefig(FIG/f"{name}.{ext}",dpi=420,bbox_inches="tight",facecolor="white")
    fig.savefig(FIG/f"{name}_preview.jpg",dpi=130,bbox_inches="tight",facecolor="white")
    plt.close(fig)

fig,axs=plt.subplots(2,2,figsize=(10.4,7.4),layout="constrained")
ta=[next(r for r in cal["grid"] if r["ta"]==t) for t in [.7,.8,.85]]
ax=axs[0,0];ax.plot([r["ta"] for r in ta],[100*r["high_precision"] for r in ta],"-o",color=BLUE)
for r in ta:
    ax.annotate(f'{r["high_t"]}/{r["high_n"]}\n{100*r["high_precision"]:.2f}%',
                (r["ta"],100*r["high_precision"]),xytext=(0,9),textcoords="offset points",ha="center",fontsize=8)
ax.axhline(95,color="#888888",ls="--",lw=1)
ax.set(title="a  Direct acceptance: choose Ta",xlabel="Direct-accept lower bound Ta",
       ylabel="Correct / directly accepted (%)",xticks=[.7,.8,.85],ylim=(90.5,99.5),xlim=(.68,.87))
ax.text(.02,.97,"95%: development target",transform=ax.transAxes,va="top",fontsize=8,color="#555555")
trs=[r for r in cal["grid"] if r["ta"]==.8 and r["tr"]<=.7]
ax=axs[0,1];ax.plot([r["tr"] for r in trs],[100*r["review_precision"] for r in trs],"-o",color=PURPLE)
for r in trs:
    ax.annotate(f'{r["review_t"]}/{r["review_n"]}\n{100*r["review_precision"]:.2f}%',
                (r["tr"],100*r["review_precision"]),xytext=(0,9),textcoords="offset points",ha="center",fontsize=8)
ax.axhline(95,color="#888888",ls="--",lw=1)
ax.set(title="b  Confirmation: vary Tr, hold Ta = 0.80",xlabel="Review lower bound Tr",
       ylabel="Correct / VLM-confirmed (%)",xticks=[.3,.4,.5,.6,.7],ylim=(88,99.5),xlim=(.27,.73))
ax.text(.03,.04,"Nested intervals [Tr, 0.80); not independent samples",
        transform=ax.transAxes,fontsize=7.8,color="#555555")
ax=axs[1,0];bands=inv["bands"];yy=np.arange(len(bands))
a=np.array([b["correct"] for b in bands]);b=np.array([b["wrong"] for b in bands])
ax.barh(yy,a,color=GREEN,label="Correctly confirmed")
ax.barh(yy,b,left=a,color=RED,label="Wrongly confirmed")
for i,(x,y) in enumerate(zip(a,b)):
    ax.text(x/2,i,str(x),ha="center",va="center",color="white",fontweight="bold")
    ax.text(x+y+1,i,f"+ {y} wrong",va="center",fontsize=8,color=RED)
ax.set(yticks=yy,yticklabels=[f'[{z["lower"]:.2f}, {z["upper"]:.2f})' for z in bands],
       xlabel="VLM-confirmed candidates (count)",ylabel="Disjoint YOLO confidence band",
       title="c  Why raising Tr can lower precision",xlim=(0,57))
ax.set_ylim(5.35,-.6);ax.legend(loc="lower left",fontsize=7.4,frameon=False)
ax=axs[1,1];a=[164,105,82];b=[8,5,44];yy=np.arange(3)
ax.barh(yy,a,color=GREEN,label="YOLO class correct")
ax.barh(yy,b,left=a,color=RED,label="YOLO class wrong")
for i,(x,y) in enumerate(zip(a,b)):
    ax.text(x/2,i,str(x),ha="center",va="center",color="white",fontweight="bold")
    ax.text(x+y+3,i,f"{y} wrong",va="center",color=RED,fontsize=8)
ax.set(yticks=yy,yticklabels=["Directly accepted","VLM-confirmed","Withheld"],
       xlabel="Candidates (count)",title="d  Selected policy: account for all 408",xlim=(0,218))
ax.invert_yaxis();ax.legend(loc="lower right",fontsize=7.4,frameon=False)
ax.text(.03,.96,"Accepted: (164 + 105) / (172 + 110) = 95.39%",
        transform=ax.transAxes,fontsize=8,va="top",
        bbox=dict(fc="white",ec="none",alpha=.85))
ax.set_ylim(2.8,-.85)
for idx,ax in enumerate(axs.flat):ax.grid(axis="x" if idx>=2 else "y",alpha=.14);ax.set_axisbelow(True)
fig.supxlabel("Offline localization-valid diagnostic only; GT never gates API calls.\n"
              "Actual review: 400 of 700 sampled candidates, including 197 localization failures.",
              fontsize=9)
save(fig,"figure5_count_mechanism")
with (OUT/"threshold_band_counts.csv").open("w",newline="",encoding="utf-8-sig") as f:
    w=csv.DictWriter(f,fieldnames=bands[0]);w.writeheader();w.writerows(bands)

classes=["mineral_aggregate","tile","wood","gypsum_board","foam","metal","soft_plastic","hard_plastic","paperboard","glass"]
colors=dict(zip(classes,["#CEB740","#DE7B49","#78AC48","#EFB5CB","#83DDC8","#619ADD","#A785E2","#E0699B","#A87B4D","#4BBBC6"]))
names={c:c.replace("_"," ") for c in classes}
def render(ax,raw,preds,kind,roi=None):
    W,H=raw.size;ax.imshow(raw);positions=[]
    for p in preds:
        bbox=p["bbox"];x1,y1,x2,y2=np.array(bbox)*[W,H,W,H]
        if roi and (x2<roi[0] or x1>roi[2] or y2<roi[1] or y1>roi[3]):continue
        col=colors.get(p["class_name"],"#BBBBBB")
        poly=p.get("mask_polygon")
        if kind=="mask" and poly:
            ax.add_patch(Polygon(poly,fc=col,ec=col,alpha=.32,lw=.65))
        else:ax.add_patch(Rectangle((x1,y1),x2-x1,y2-y1,fill=False,ec=col,lw=1.1))
        cx=(x1+x2)/2;cy=(y1+y2)/2
        if roi and not (roi[0]<=cx<=roi[2] and roi[1]<=cy<=roi[3]):
            continue  # Keep intersecting geometry, avoid irrelevant clipped labels.
        # Avoid exactly coincident labels without moving any masks or boxes.
        for px,py in positions:
            if abs(cx-px)<95 and abs(cy-py)<19:cy+=21
        cy=max(18,min(H-18,cy));positions.append((cx,cy))
        label=names.get(p["class_name"],p["class_name"])
        if roi and "confidence" in p:label+=f' {p["confidence"]:.2f}'
        xmin,xmax=(roi[0],roi[2]) if roi else (0,W)
        margin=(xmax-xmin)*.14
        align="left" if cx<xmin+margin else ("right" if cx>xmax-margin else "center")
        cx=max(xmin+6,min(xmax-6,cx))
        t=ax.text(cx,cy,label,ha=align,va="center",color="white",fontsize=10 if roi else 5.7,
                  clip_on=True,zorder=10)
        t.set_path_effects([pe.withStroke(linewidth=2.1,foreground="#202020")])
    if roi:ax.set_xlim(roi[0],roi[2]);ax.set_ylim(roi[3],roi[1])
    else:ax.set_xlim(0,W);ax.set_ylim(H,0)
    ax.axis("off")

audit=[]
for fnum,tid in [(7,"I045_p034"),(8,"I026_p033")]:
    iid=tid.split("_p")[0];v=next(v for v in vis if v["id"]==iid)
    image=next(x for x in key["images"] if x["id"]==iid)
    tar=next(x for x in inv["targets"] if x["id"]==tid)
    rs=[r for r in result["candidates"] if r["image_id"]==iid]
    raw=Image.open(v["image"]).convert("RGB");W,H=raw.size
    allp=v["methods"]["M0_Tp"];pure=[p for p in allp if p["confidence"]>=.25]
    accepted={r["id"] for r in rs if r["accepted"]}
    selected=[p for p in allp if p["id"] in accepted];whole=v["methods"]["M1_whole_VLM"]
    assert tid not in accepted and tar["vlm_top1"]==tar["gt_class"]
    assert any(p["id"]==tid for p in pure)
    box=np.array(tar["bbox"])*[W,H,W,H]
    # Shared rectangular detail region; these guides are not model predictions.
    cx=(box[0]+box[2])/2;cy=(box[1]+box[3])/2
    rw=min(W,max(box[2]-box[0]+60,380));rh=min(H,max(box[3]-box[1]+50,rw*.43))
    left=max(0,min(W-rw,cx-rw/2));top=max(0,min(H-rh,cy-rh/2))
    roi=[left,top,left+rw,top+rh]
    fig=plt.figure(figsize=(13.5,8.1))
    gs=fig.add_gridspec(3,3,height_ratios=[1.3,1,.68],hspace=.18,wspace=.035,
                       left=.015,right=.985,top=.92,bottom=.04)
    titles=[f"a  YOLO (conf = 0.25), {len(pure)} outputs",
            f"b  Whole-image VLM, {len(whole)} outputs",
            f"c  Selective confirmation, {len(selected)} outputs"]
    for j,(pp,kind,title) in enumerate(zip([pure,whole,selected],["mask","box","mask"],titles)):
        ax=fig.add_subplot(gs[0,j]);render(ax,raw,pp,kind);ax.set_title(title,fontsize=10)
        ax.add_patch(Rectangle((roi[0],roi[1]),roi[2]-roi[0],roi[3]-roi[1],
                              ec="#FFFF00",fc="none",ls="--",lw=1))
        ax=fig.add_subplot(gs[1,j]);render(ax,raw,pp,kind,roi)
        ax.set_title("Same-region detail",fontsize=9)
        if j==2:
            pred=next(p for p in allp if p["id"]==tid)
            ax.add_patch(Polygon(pred["mask_polygon"],fill=False,ec="#FFFF00",ls="--",lw=1.2))
            ax.text(.5,.02,"review_required: not an automatic output",transform=ax.transAxes,
                    ha="center",fontsize=8,color="black",bbox=dict(fc="white",ec="none",alpha=.95))
    targetinfo=(
        f"Target {tid}: GT = {names[tar['gt_class']]} (offline reference)\n"
        f"YOLO: {names[tar['yolo_class']]}  |  confidence {tar['confidence']:.3f}\n"
        f"Original predicted mask IoU with GT: {tar['mask_iou']:.3f}")
    midinfo=(
        "Target-level VLM response (separate from panel b):\n"
        f"Top-1 = {names[tar['vlm_top1']]}  !=  YOLO class\n"
        "Action: withhold the YOLO label; no automatic relabeling.")
    good=sum(r["correct"] and r["accepted"] for r in rs)
    wrong=sum(not r["correct"] and r["accepted"] for r in rs)
    held=sum(r["correct"] and not r["accepted"] for r in rs)
    auditinfo=(
        f"Whole-scene audit (fixed candidate-mask matching):\n"
        f"Accepted: {good} correct, {wrong} incorrect; {held} correct withheld.\n"
        "Dashed yellow guides explain the example; not model outputs.")
    for j,txt in enumerate([targetinfo,midinfo,auditinfo]):
        ax=fig.add_subplot(gs[2,j]);ax.axis("off");ax.text(.02,.9,txt,va="top",fontsize=9.1,
                linespacing=1.65,transform=ax.transAxes)
    fig.suptitle(f"Complex scene {iid}: error interception with unchanged YOLO masks",
                 fontsize=13,y=.98)
    save(fig,f"figure{fnum}_{iid}_three_methods")
    audit.append({"figure":fnum,"image_id":iid,"target_id":tid,"gt_count":len(image["gt"]),
                  "target":tar,"outputs":[len(pure),len(whole),len(selected)],
                  "correct_accepted":good,"wrong_accepted":wrong,"correct_withheld":held,
                  "accepted_ids":sorted(accepted),
                  "response":str(ROOT/"artifacts/whole_target_v3_same_images_20261016/responses_qwen"/f"{tid}.json"),
                  "selection":"Post-hoc mechanism illustration from unchanged fixed-60 set; not an independent performance sample."})
(OUT/"example_evidence.json").write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding="utf8")
print("Saved count-based Figure 5 and cached three-method Figures 7/8.")
for a in audit:print(a["image_id"],a["outputs"],a["correct_accepted"],a["wrong_accepted"],a["correct_withheld"])
