"""Build a blinded review pack for every unaudited 0.20-0.80 candidate."""
from __future__ import annotations

import csv
import hashlib
import json
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "artifacts/val_pure_qwen_unweighted_20260916_v2"
OUT = ROOT / "artifacts/remaining_quality_review132_20260916"


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def sort_key(item):
    name = item["image"].lower()
    numbers = tuple(int(x) for x in re.findall(r"\d+", name))
    source = 0 if name.startswith("instseg") else 1 if name.startswith("codd") else 2
    return source, numbers, item["candidate_index"]


def font(size):
    path = Path("C:/Windows/Fonts/arial.ttf")
    return ImageFont.truetype(str(path), size) if path.exists() else ImageFont.load_default()


def panel(path, size):
    with Image.open(path) as image:
        rgb = image.convert("RGB")
    return ImageOps.pad(rgb, size, method=Image.Resampling.LANCZOS,
                        color=(245, 245, 245), centering=(0.5, 0.5))


def main():
    if OUT.exists():
        raise FileExistsError(OUT)
    (OUT / "sheets").mkdir(parents=True)
    manifest = load(SOURCE / "manifest.json")
    items = sorted([
        item for item in manifest["items"]
        if 0.20 <= item["confidence"] < 0.80 and not item.get("human_audit")
    ], key=sort_key)
    if len(items) != 132:
        raise ValueError(f"Expected 132 unaudited candidates, got {len(items)}")

    public_rows, answers = [], []
    for index, item in enumerate(items, 1):
        review_id = f"Q{index:03d}"
        sheet = (index - 1) // 2 + 1
        row = (index - 1) % 2 + 1
        public_rows.append({
            "review_id": review_id, "sheet": f"sheet_{sheet:03d}.jpg", "row": row,
            "localization_valid_Y_N_U": "", "single_target_Y_N_U": "",
            "mask_complete_Y_N_U": "", "visually_sufficient_Y_N_U": "",
            "human_class_or_unknown": "", "same_object_group_optional": "",
            "review_status_confirmed_uncertain": "", "notes": "",
        })
        response_path = SOURCE / "responses_qwen" / f"{item['id']}.json"
        answers.append({
            "review_id": review_id, "source_candidate_id": item["id"],
            "image": item["image"], "candidate_index": item["candidate_index"],
            "confidence": item["confidence"], "yolo_class": item["yolo_class"],
            "short_side_at_640": item["short_side_at_640"],
            "qwen_response": load(response_path)["result"],
            "pair_hashes": item["hashes"], "response_sha256": sha256(response_path),
        })

    with (OUT / "review_form.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=public_rows[0].keys())
        writer.writeheader(); writer.writerows(public_rows)
    (OUT / "answer_key_DO_NOT_OPEN_BEFORE_REVIEW.json").write_text(
        json.dumps(answers, ensure_ascii=False, indent=2), encoding="utf-8")

    title_font, id_font = font(26), font(22)
    for sheet_number in range(1, 67):
        canvas = Image.new("RGB", (1800, 1200), "white")
        draw = ImageDraw.Draw(canvas)
        draw.text((30, 18), f"Quality review sheet {sheet_number:03d}/066", fill="black", font=title_font)
        for offset in range(2):
            item_index = (sheet_number - 1) * 2 + offset
            if item_index >= len(items):
                break
            item = items[item_index]
            review_id = f"Q{item_index + 1:03d}"
            top = 70 + offset * 555
            draw.text((30, top), f"{review_id}   marked full scene", fill="black", font=id_font)
            draw.text((930, top), "expanded target crop", fill="black", font=id_font)
            left = panel(item["paths"][0], (840, 485))
            right = panel(item["paths"][1], (840, 485))
            canvas.paste(left, (30, top + 35)); canvas.paste(right, (930, top + 35))
            draw.rectangle((29, top + 34, 871, top + 521), outline=(70, 70, 70), width=2)
            draw.rectangle((929, top + 34, 1771, top + 521), outline=(70, 70, 70), width=2)
        canvas.save(OUT / "sheets" / f"sheet_{sheet_number:03d}.jpg", quality=94)

    instructions = """# 剩余132项候选质量盲审

请按`sheets`顺序查看，在`review_form.csv`填写。左图洋红轮廓是待审核实例，右图是30%扩边裁剪。表格隐藏YOLO类别、置信度、Qwen结果和数据集标签。

字段规则：

- `localization_valid_Y_N_U`：轮廓是否主要对应一个真实物体。
- `single_target_Y_N_U`：轮廓是否只对应一个物体；混入两个及以上物体填N。
- `mask_complete_Y_N_U`：是否覆盖目标主要可见区域且没有严重漏出/外溢；遮挡或截断导致无法确认填U。
- `visually_sufficient_Y_N_U`：仅凭双图能否判断11类材料；看不清填N或U。
- `human_class_or_unknown`：填写11类之一或`unknown`。
- `same_object_group_optional`：仅在明确是连续帧同一物体时填写相同组号，如`G001`；不确定留空。
- `review_status_confirmed_uncertain`：填写`confirmed`或`uncertain`。
- `notes`：记录边缘截断、严重遮挡、混合mask等。

11类：`concrete, brick, tile, wood, gypsum_board, foam, metal, soft_plastic, hard_plastic, paperboard, glass`。

不要在审核完成前打开`answer_key_DO_NOT_OPEN_BEFORE_REVIEW.json`。完成后只需告诉代理“132项已审核完成”。
"""
    (OUT / "README.md").write_text(instructions, encoding="utf-8")
    summary = {"status": "ready for blinded human review", "candidates": len(items),
               "sheets": 66, "candidates_per_sheet": 2,
               "confidence_range": [0.20, 0.80],
               "excluded": "all candidates with an existing human audit",
               "review_form": str(OUT / "review_form.csv")}
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
