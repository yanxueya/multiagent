"""Prepare ten clear, complete validation targets for semantic-review diagnosis."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import argparse

from PIL import Image, ImageDraw
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES
from wastekg.paper.attribute_pilot import match_boxes
from wastekg.yolo.image_pipeline import records_from_yolo_result
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime


OUT = ROOT / "artifacts" / "clear_semantic_probe10_v2_20260911"
WEIGHTS = ROOT / "artifacts" / "replay_bc60_evaluation_20260908" / "c" / "frozen" / "last.pt"
DATASETS = (
    ("lab_val", ROOT / "datasets" / "waste11_lab_20260904" / "data.yaml"),
    ("public_val", ROOT / "datasets" / "waste11_public_nocdw_20260904_v1" / "data.yaml"),
)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def labels(path: Path, size: tuple[int, int]) -> list[dict]:
    width, height = size
    rows = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        values = line.split()
        if len(values) < 7:
            continue
        cls = int(float(values[0])); coords = list(map(float, values[1:]))
        xs = coords[0::2]; ys = coords[1::2]
        rows.append({"line": line_no, "class": KNOWN_VISUAL_CLASSES[cls],
                     "bbox": [min(xs)*width, min(ys)*height, max(xs)*width, max(ys)*height]})
    return rows


def quality(box: list[float], polygon: list[list[float]], size: tuple[int, int]) -> tuple[bool, dict]:
    width, height = size; x1, y1, x2, y2 = box
    bw, bh = x2-x1, y2-y1
    margin = min(x1, y1, width-x2, height-y2)
    if polygon:
        px=[p[0] for p in polygon]; py=[p[1] for p in polygon]
        mask_box=[min(px),min(py),max(px),max(py)]
        inter=max(0,min(x2,mask_box[2])-max(x1,mask_box[0]))*max(0,min(y2,mask_box[3])-max(y1,mask_box[1]))
        union=bw*bh+max(0,mask_box[2]-mask_box[0])*max(0,mask_box[3]-mask_box[1])-inter
        mask_box_iou=inter/union if union else 0
    else: mask_box_iou=0
    info = {"bbox_width_px": bw, "bbox_height_px": bh,
            "bbox_area_ratio": bw*bh/(width*height), "edge_margin_ratio": margin/min(width,height)}
    info["mask_box_iou"]=mask_box_iou
    ok = min(bw, bh) >= 180 and info["bbox_area_ratio"] >= .04 and info["edge_margin_ratio"] >= .025 and mask_box_iou >= .75
    return ok, info


def render_sheet(items: list[dict], output: Path) -> None:
    sheet=Image.new("RGB",(1200,5*420),"white")
    for idx,item in enumerate(items):
        with Image.open(item["paths"][0]) as full, Image.open(item["paths"][1]) as crop:
            original_crop_size=crop.size
            a=full.copy(); b=crop.copy(); a.thumbnail((280,350)); b.thumbnail((280,350))
            y=(idx//2)*420; x=(idx%2)*600
            sheet.paste(a,(x+(290-a.width)//2,y+(350-a.height)//2))
            sheet.paste(b,(x+300+(290-b.width)//2,y+(350-b.height)//2))
            d=ImageDraw.Draw(sheet)
            d.text((x+5,y+355),"marked full image",fill="black")
            d.text((x+305,y+355),"expanded crop",fill="black")
            d.text((x+5,y+380),f"{item['id']} crop={original_crop_size[0]}x{original_crop_size[1]} C={item['confidence']:.3f}",fill="black")
    sheet.save(output,quality=92)


def main() -> None:
    parser=argparse.ArgumentParser(); parser.add_argument("--render-only",action="store_true"); args=parser.parse_args()
    if args.render_only:
        manifest=json.loads((OUT/"selection_manifest.json").read_text(encoding="utf-8"))
        render_sheet(manifest["items"],OUT/"contact_sheet_side_by_side.jpg")
        return
    if OUT.exists():
        raise FileExistsError(f"Refusing overwrite: {OUT}")
    OUT.mkdir(parents=True)
    prepare_ultralytics_runtime(ROOT)
    from ultralytics import YOLO
    model = YOLO(str(WEIGHTS))
    candidates = []
    for domain, yaml_path in DATASETS:
        data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
        data_root = Path(data["path"])
        image_dir = data_root / data["val"]
        label_dir = data_root / "labels" / "val"
        image_paths = sorted(p for p in image_dir.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"})
        for start in range(0, len(image_paths), 8):
            batch = image_paths[start:start+8]
            results = model.predict([str(p) for p in batch], imgsz=640, conf=.05, iou=.7,
                                    max_det=100, device=0, verbose=False)
            for image_path, result in zip(batch, results):
                with Image.open(image_path) as im:
                    size = im.size
                label_path = label_dir / f"{image_path.stem}.txt"
                gt = labels(label_path, size)
                records = records_from_yolo_result(result)
                pairs = match_boxes([x["bbox"] for x in gt], [x["bbox_xyxy"] for x in records])
                per_image = []
                for gi, pi in pairs.items():
                    pred = records[pi]; conf = pred["yolo_confidence"]
                    if not .30 <= conf < .85:
                        continue
                    ok, q = quality(pred["bbox_xyxy"], pred.get("mask_polygon") or [], size)
                    if not ok:
                        continue
                    per_image.append({"domain": domain, "image_path": str(image_path.resolve()),
                                      "label_path": str(label_path.resolve()), "image_size": size,
                                      "gt": gt[gi], "record": pred, "candidate_index": pi,
                                      "correct": gt[gi]["class"] == pred["yolo_class_name"], **q})
                if per_image:
                    # One target per image; prioritize larger, better centered evidence.
                    candidates.append(max(per_image, key=lambda x: (x["bbox_area_ratio"], x["edge_margin_ratio"])))

    # Diagnostic balance: errors test interception; correct cases test false rejection.
    correct = sorted((x for x in candidates if x["correct"]), key=lambda x: (-x["bbox_area_ratio"], -x["edge_margin_ratio"]))
    wrong = sorted((x for x in candidates if not x["correct"]), key=lambda x: (-x["bbox_area_ratio"], -x["edge_margin_ratio"]))
    def diverse(pool, count):
        chosen=[]
        for prefer_new in (True,False):
            for item in pool:
                if item in chosen: continue
                seen={x["gt"]["class"] for x in chosen}
                if prefer_new and item["gt"]["class"] in seen: continue
                chosen.append(item)
                if len(chosen)==count: return chosen
        return chosen
    selected = diverse(wrong,5) + diverse(correct,5)
    if len(selected) < 10:
        used = {x["image_path"] for x in selected}
        selected += [x for x in wrong[5:] + correct[5:] if x["image_path"] not in used][:10-len(selected)]
    if len(selected) != 10:
        raise RuntimeError(f"Only {len(selected)} eligible images")
    selected.sort(key=lambda x: (x["domain"], Path(x["image_path"]).name))

    items=[]
    for number, row in enumerate(selected, 1):
        folder=OUT/f"S{number:02d}"; folder.mkdir()
        with Image.open(row["image_path"]) as im: rgb=im.convert("RGB")
        x1,y1,x2,y2=row["record"]["bbox_xyxy"]; bw=x2-x1; bh=y2-y1
        crop_box=[max(0,int(x1-.3*bw)),max(0,int(y1-.3*bh)),min(rgb.width,int(x2+.3*bw+1)),min(rgb.height,int(y2+.3*bh+1))]
        crop=rgb.crop(crop_box); crop.save(folder/"crop.png")
        full=rgb.copy(); draw=ImageDraw.Draw(full); poly=row["record"].get("mask_polygon")
        if poly:
            pts=[tuple(p) for p in poly]; draw.line(pts+[pts[0]],fill=(255,0,255),width=max(3,round(max(rgb.size)/300)))
        else: draw.rectangle((x1,y1,x2,y2),outline=(255,0,255),width=3)
        full.save(folder/"full.png")
        item={k:v for k,v in row.items() if k != "record"}
        item.update(id=folder.name, yolo_class=row["record"]["yolo_class_name"],
                    confidence=row["record"]["yolo_confidence"], crop_box=crop_box,
                    paths=[str((folder/"full.png").resolve()),str((folder/"crop.png").resolve())])
        item["hashes"]=[sha256(Path(p)) for p in item["paths"]]
        item["image_sha256"]=sha256(Path(item["image_path"])); item["label_sha256"]=sha256(Path(item["label_path"]))
        items.append(item)

    (OUT/"selection_manifest.json").write_text(json.dumps({
        "status":"development_diagnostic_not_unseen_test", "weights":str(WEIGHTS.resolve()),
        "weights_sha256":sha256(WEIGHTS), "inference":{"imgsz":640,"conf":.05,"iou":.7,"max_det":100},
        "eligibility":{"yolo_confidence":"0.30 <= C < 0.85","min_bbox_short_side_px":180,
                       "min_bbox_area_ratio":.04,"min_edge_margin_ratio":.025,"min_mask_box_iou":.75,"one_target_per_image":True},
        "sampling":"up to five wrong and five correct YOLO hypotheses, then fill from remaining eligible candidates",
        "eligible_image_count":len(candidates), "eligible_correct":len(correct), "eligible_wrong":len(wrong),
        "items":items}, ensure_ascii=False, indent=2), encoding="utf-8")

    render_sheet(items,OUT/"contact_sheet_side_by_side.jpg")
    print(json.dumps({"eligible":len(candidates),"correct":len(correct),"wrong":len(wrong),
                      "selected":[[x["id"],x["domain"],x["gt"]["class"],x["yolo_class"],round(x["confidence"],3),x["crop_box"]] for x in items]},ensure_ascii=False,indent=2))


if __name__ == "__main__":
    main()
