from pathlib import Path
import json
import cv2
import numpy as np
from ultralytics import YOLO
from ultralytics.utils.plotting import colors

ROOT=Path(r"C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg")
WEIGHTS=ROOT/"artifacts"/"replay_bc60_evaluation_20260908"/"c"/"frozen"/"last.pt"
SRC=ROOT/"datasets"/"waste11_public_nocdw_20260904_v1"/"images"/"val"
OUT=ROOT/"paper_experiments"/"figures"/"yolo_vlm_complete_20260917"/"full_yolo_cases"
OUT.mkdir(parents=True,exist_ok=True)
cases={"S01":"codd_2937.jpg","S03":"codd_2958.jpg","S07":"instseg_mix07_rgb_0144_png_jpg.rf.645e3f4659bb5cfbfbbeaa254d7939f1.jpg"}
manifest=json.loads((ROOT/"artifacts"/"clear_semantic_probe10_v2_20260911"/"selection_manifest.json").read_text(encoding="utf-8"))
items={item["id"]:item for item in manifest["items"]}


def box_iou(box, ref):
    x1=max(float(box[0]),float(ref[0])); y1=max(float(box[1]),float(ref[1]))
    x2=min(float(box[2]),float(ref[2])); y2=min(float(box[3]),float(ref[3]))
    inter=max(0.0,x2-x1)*max(0.0,y2-y1)
    area=(float(box[2])-float(box[0]))*(float(box[3])-float(box[1]))
    ref_area=(float(ref[2])-float(ref[0]))*(float(ref[3])-float(ref[1]))
    return inter/max(area+ref_area-inter,1e-9)


def draw_target_label(image,result,target_box,target_class):
    """Label only the audited mask; class colors are explained by a shared legend."""
    boxes=result.boxes.xyxy.cpu().numpy()
    classes=result.boxes.cls.cpu().numpy().astype(int)
    if not len(boxes):
        return image
    eligible=[idx for idx,cls_id in enumerate(classes) if str(result.names[int(cls_id)])==target_class]
    pool=eligible if eligible else list(range(len(boxes)))
    audited=max(pool,key=lambda idx:box_iou(boxes[idx],target_box))
    x1,y1,x2,y2=boxes[audited]
    label=f"* {str(result.names[int(classes[audited])]).replace('_',' ')}"
    scale,thickness,color=1.65,3,(0,255,255)
    (tw,th),baseline=cv2.getTextSize(label,cv2.FONT_HERSHEY_SIMPLEX,scale,thickness)
    x=int(np.clip((x1+x2)/2-tw/2,8,max(8,image.shape[1]-tw-8)))
    y=int(np.clip((y1+y2)/2,th+8,image.shape[0]-baseline-8))
    cv2.putText(image,label,(x,y),cv2.FONT_HERSHEY_SIMPLEX,scale,(0,0,0),thickness+4,cv2.LINE_AA)
    cv2.putText(image,label,(x,y),cv2.FONT_HERSHEY_SIMPLEX,scale,color,thickness,cv2.LINE_AA)
    return image


model=YOLO(str(WEIGHTS))
summary={"display_conf":0.25,"cases":{},"class_legend":{}}
for cid,name in cases.items():
    # conf=0.25 is used only for the qualitative comparison and is shared by
    # all three scenes; it does
    # not replace the frozen thresholds used in the quantitative experiment.
    result=model.predict(str(SRC/name),imgsz=640,conf=0.25,iou=0.7,max_det=100,device=0,rect=False,verbose=False)[0]
    plotted=result.plot(boxes=False,labels=False,conf=False,masks=True)
    plotted=draw_target_label(plotted,result,items[cid]["gt"]["bbox"],items[cid]["yolo_class"])
    path=OUT/f"{cid}_yolo.png"
    cv2.imwrite(str(path),plotted,[cv2.IMWRITE_PNG_COMPRESSION,2])
    summary["cases"][cid]={"mask_count":len(result.boxes),"image":str(path)}
    if not summary["class_legend"]:
        summary["class_legend"]={str(result.names[i]):list(colors(i,bgr=False)) for i in sorted(result.names)}
    print(cid,len(result.boxes),path)
(OUT/"render_summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
