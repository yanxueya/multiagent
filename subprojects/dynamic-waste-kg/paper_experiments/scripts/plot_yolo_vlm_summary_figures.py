"""Create publication figures for the complete YOLO-VLM experiment report.

All quantitative values are loaded from frozen project artifacts or explicitly
listed source-result tables. The qualitative plate reuses the same source images
for direct-VLM, YOLO, and selective-verification views.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Rectangle
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "paper_experiments" / "figures" / "yolo_vlm_complete_20260917"
OUT.mkdir(parents=True, exist_ok=True)

mpl.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans", "sans-serif"],
    "svg.fonttype": "none",
    "pdf.fonttype": 42,
    "font.size": 7,
    "axes.titlesize": 8,
    "axes.labelsize": 7,
    "xtick.labelsize": 6.5,
    "ytick.labelsize": 6.5,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.linewidth": 0.7,
    "legend.frameon": False,
})

COLORS = {
    "yolo": "#4C78A8",
    "lab": "#72B7B2",
    "mixed": "#F2A65A",
    "qwen": "#8E77B5",
    "confirm": "#4E9F6F",
    "negative": "#C96B67",
    "neutral": "#8A8A8A",
    "dark": "#333333",
}


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def save_all(fig: plt.Figure, stem: str, *, tiff: bool = True) -> None:
    fig.savefig(OUT / f"{stem}.svg", bbox_inches="tight")
    fig.savefig(OUT / f"{stem}.pdf", bbox_inches="tight")
    fig.savefig(OUT / f"{stem}.png", dpi=300, bbox_inches="tight")
    if tiff:
        fig.savefig(OUT / f"{stem}.tiff", dpi=600, bbox_inches="tight")
    plt.close(fig)


def write_csv(name: str, rows: list[dict]) -> None:
    with (OUT / name).open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def panel_label(ax, label: str) -> None:
    ax.text(-0.28, 1.07, label, transform=ax.transAxes, fontsize=9,
            fontweight="bold", va="top")


def figure_model_progression() -> None:
    rows = [
        {"model": "A: public baseline", "domain": "Public test", "mask_map50_95": 76.785},
        {"model": "A: public baseline", "domain": "Laboratory test", "mask_map50_95": 38.353},
        {"model": "B: lab fine-tune", "domain": "Laboratory test", "mask_map50_95": 90.054},
        {"model": "B: lab fine-tune", "domain": "Historical public subset", "mask_map50_95": 29.170},
        {"model": "C: mixed fine-tune", "domain": "Public test", "mask_map50_95": 76.170},
        {"model": "C: mixed fine-tune", "domain": "Laboratory test", "mask_map50_95": 89.620},
        {"model": "C: mixed fine-tune", "domain": "Historical public subset", "mask_map50_95": 63.260},
    ]
    write_csv("fig1_model_progression_source.csv", rows)

    fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.75), gridspec_kw={"wspace": 0.35})
    ax = axes[0]
    models = ["A\npublic", "B\nlab", "C\nmixed"]
    public = [76.785, np.nan, 76.170]
    lab = [38.353, 90.054, 89.620]
    x = np.arange(3)
    w = 0.34
    ax.bar(x - w/2, public, width=w, color=COLORS["yolo"], label="Public test")
    ax.bar(x + w/2, lab, width=w, color=COLORS["lab"], label="Laboratory test")
    for i, val in enumerate(public):
        if np.isfinite(val): ax.text(i-w/2, val+2, f"{val:.1f}", ha="center", fontsize=6.5)
        else: ax.text(i-w/2, 4, "not tested", ha="center", rotation=90, color=COLORS["neutral"], fontsize=6)
    for i, val in enumerate(lab): ax.text(i+w/2, val+2, f"{val:.1f}", ha="center", fontsize=6.5)
    ax.set_xticks(x, models)
    ax.set_ylim(0, 105)
    ax.set_ylabel("Mask mAP50–95 (%)")
    ax.set_title("Domain adaptation and retention")
    ax.legend(loc="upper left")
    panel_label(ax, "a")

    ax = axes[1]
    labels = ["A\npublic", "B\nlab", "C\nmixed"]
    values = [64.93, 29.17, 63.26]
    x = np.arange(3)
    ax.bar(x, values, width=0.62, color=[COLORS["yolo"], COLORS["lab"], COLORS["mixed"]])
    for xi, val in zip(x, values):
        ax.text(xi, val+1.8, f"{val:.1f}", ha="center", fontsize=6.5)
    ax.set_xticks(x, labels)
    ax.set_ylim(0, 80)
    ax.set_ylabel("Mask mAP50–95 (%)")
    ax.set_title("Retention on the same historical public subset")
    ax.text(1, 35, "Lab-only fine-tuning\nforgets public-domain knowledge", ha="center", color=COLORS["negative"], fontsize=6.3)
    panel_label(ax, "b")
    fig.suptitle("Mixed fine-tuning balances laboratory adaptation and public-domain retention", fontsize=9, y=1.01)
    save_all(fig, "fig1_model_progression")


def _font(size=24):
    try:
        return ImageFont.truetype("arial.ttf", size)
    except OSError:
        return ImageFont.load_default()


def draw_normalized_boxes(image: Image.Image, objects: list[dict]) -> Image.Image:
    out = image.copy().convert("RGB")
    draw = ImageDraw.Draw(out)
    w, h = out.size
    palette = ["#E45756", "#4C78A8", "#54A24B", "#B279A2", "#F58518"]
    for idx, obj in enumerate(objects):
        x1, y1, x2, y2 = obj["bbox"]
        box = [x1*w/1000, y1*h/1000, x2*w/1000, y2*h/1000]
        color = palette[idx % len(palette)]
        draw.rectangle(box, outline=color, width=max(3, w//500))
        label = obj["class_name"]
        tx, ty = box[0], max(0, box[1]-22)
        draw.rectangle([tx, ty, tx + max(70, len(label)*11), ty+21], fill=color)
        draw.text((tx+3, ty+2), label, fill="white", font=_font(18))
    return out


def add_banner(image: Image.Image, lines: list[str], color: str) -> Image.Image:
    out = image.copy().convert("RGB")
    draw = ImageDraw.Draw(out, "RGBA")
    height = max(75, int(out.height * 0.13))
    draw.rectangle([0, 0, out.width, height], fill=color + "E6")
    for j, line in enumerate(lines):
        draw.text((12, 8 + j*28), line, fill="white", font=_font(23))
    return out


def figure_qualitative_plate() -> None:
    selection = load_json(ROOT / "artifacts" / "clear_semantic_probe10_v2_20260911" / "selection_manifest.json")
    summary = load_json(ROOT / "artifacts" / "clear10_description_compare_20260911" / "summary.json")
    by_id = {x["id"]: x for x in selection["items"]}
    qwen = {(x["id"], x["provider"], x["variant"]): x for x in summary["rows"]}
    cases = ["S02", "S04"]
    records = []
    fig, axes = plt.subplots(2, 4, figsize=(7.2, 3.65))
    titles = ["Source + GT", "YOLO candidate", "Direct VLM detection", "YOLO + VLM verifier"]
    for col, title in enumerate(titles): axes[0, col].set_title(title, fontsize=8)

    for row, case_id in enumerate(cases):
        item = by_id[case_id]
        raw = Image.open(item["image_path"]).convert("RGB")
        gt_img = raw.copy()
        d = ImageDraw.Draw(gt_img)
        gt_box = item["gt"]["bbox"]
        d.rectangle(gt_box, outline="#4E9F6F", width=max(4, raw.width//400))
        d.text((gt_box[0], max(0, gt_box[1]-28)), f"GT: {item['gt']['class']}", fill="#FFFFFF",
               stroke_width=3, stroke_fill="#2E6B48", font=_font(22))

        yolo_img = Image.open(item["paths"][0]).convert("RGB")
        yolo_img = add_banner(yolo_img,
                              [f"YOLO: {item['yolo_class']}  C={item['confidence']:.2f}"],
                              "#4C78A8")

        direct = load_json(ROOT / "artifacts" / "direct_vlm10_diagnostic_1000" / f"{case_id}.json")
        direct_img = draw_normalized_boxes(raw, direct["result"]["objects"])
        direct_img = add_banner(direct_img,
                                [f"Direct VLM: {len(direct['result']['objects'])} boxes"],
                                "#8E77B5")

        result = qwen[(case_id, "qwen", "reviewed")]
        agree = result["decision"] == "supported" and result["vlm"] == item["yolo_class"]
        status = "ACCEPT YOLO" if agree else "REVIEW REQUIRED"
        combined = add_banner(Image.open(item["paths"][0]).convert("RGB"),
                              [f"Qwen: {result['vlm']} ({result['decision']})", status],
                              "#4E9F6F" if agree else "#C96B67")
        images = [gt_img, yolo_img, direct_img, combined]
        for col, im in enumerate(images):
            axes[row, col].imshow(im)
            axes[row, col].axis("off")
        axes[row, 0].text(-0.03, 0.5, case_id, transform=axes[row, 0].transAxes,
                          rotation=90, va="center", ha="right", fontweight="bold", fontsize=8)
        records.append({
            "case": case_id, "gt": item["gt"]["class"], "yolo": item["yolo_class"],
            "yolo_confidence": item["confidence"], "direct_vlm_boxes": len(direct["result"]["objects"]),
            "qwen": result["vlm"], "qwen_decision": result["decision"],
            "verifier_outcome": status,
        })
    write_csv("fig2_qualitative_cases_source.csv", records)
    fig.suptitle("Representative outcomes using the same source image", fontsize=9, y=0.99)
    fig.text(0.5, 0.01,
             "Magenta contours identify the YOLO-selected target. Direct VLM boxes are rectangular and do not provide instance masks.",
             ha="center", fontsize=6.2)
    plt.tight_layout(rect=(0.02, 0.06, 1, 0.93), h_pad=0.45, w_pad=0.35)
    save_all(fig, "fig2_qualitative_comparison")


def figure_vlm_ablation() -> None:
    full = load_json(ROOT / "artifacts" / "full_medium262_human_review_20260916" / "result.json")
    metrics = full["common_eligible_metrics"]
    rows = [
        {"dataset": "Eligible medium 213", "method": "YOLO", "correct": 146, "total": 213, "accuracy": metrics["yolo"]["accuracy"]},
        {"dataset": "Eligible medium 213", "method": "Qwen Top-1", "correct": 158, "total": 213, "accuracy": metrics["qwen_top1"]["accuracy"]},
        {"dataset": "Eligible medium 213", "method": "Qwen replacement", "correct": 166, "total": 213, "accuracy": metrics["qwen_replacement"]["accuracy"]},
        {"dataset": "Eligible medium 213", "method": "Conservative accepted", "correct": 106, "total": 108, "accuracy": 106/108},
        {"dataset": "Eligible medium 213", "method": "Effective auto coverage", "correct": 106, "total": 213, "accuracy": 106/213},
        {"dataset": "Eligible medium 213", "method": "YOLO error capture", "correct": 65, "total": 67, "accuracy": 65/67},
        {"dataset": "Full validation same-count", "method": "YOLO", "correct": 2148, "total": 2842, "accuracy": 2148/2842},
        {"dataset": "Full validation same-count", "method": "Three-threshold + Qwen", "correct": 2152, "total": 2842, "accuracy": 2152/2842},
    ]
    write_csv("fig3_vlm_ablation_source.csv", rows)
    fig, axes = plt.subplots(1, 3, figsize=(7.2, 2.6), gridspec_kw={"wspace": 0.42})

    ax = axes[0]
    labels = ["YOLO", "Qwen\nTop-1", "Qwen\nreplace"]
    vals = [68.54, 74.18, 77.93]
    cols = [COLORS["yolo"], "#B5A7CF", COLORS["qwen"]]
    ax.bar(np.arange(3), vals, color=cols)
    for i, v in enumerate(vals): ax.text(i, v+2, f"{v:.1f}", ha="center", fontsize=6.5)
    ax.set_xticks(np.arange(3), labels)
    ax.set_ylim(0, 100); ax.set_ylabel("Class accuracy (%)")
    ax.set_title("213 human-eligible medium candidates")

    ax = axes[1]
    labels = ["Accepted\nprecision", "YOLO error\ncapture", "Effective auto\ncoverage"]
    vals = [98.15, 97.01, 49.77]
    ax.bar(np.arange(3), vals, color=[COLORS["confirm"], COLORS["negative"], COLORS["neutral"]])
    for i, v in enumerate(vals): ax.text(i, v+1.8, f"{v:.1f}", ha="center", fontsize=6.5)
    ax.set_xticks(np.arange(3), labels)
    ax.set_ylim(0, 100); ax.set_ylabel("Percent (%)")
    ax.set_title("Conservative confirmation diagnostics")

    ax = axes[2]
    x=np.arange(2); w=0.32
    precision=[75.581,75.721]; recall=[93.922,94.097]
    ax.bar(x-w/2,precision,width=w,color=COLORS["yolo"],label="Accepted precision")
    ax.bar(x+w/2,recall,width=w,color=COLORS["confirm"],label="Correct-GT recall")
    for xx,v in zip(x-w/2,precision): ax.text(xx,v+1.1,f"P {v:.2f}",ha="center",fontsize=6.0)
    for xx,v in zip(x+w/2,recall): ax.text(xx,v+1.1,f"R {v:.2f}",ha="center",fontsize=6.0)
    ax.set_xticks(x,["YOLO\nsame output", "Three-threshold\n+ Qwen"])
    ax.set_ylim(0,105); ax.set_ylabel("Percent (%)")
    ax.set_title("Full validation, 2,842 outputs")
    fig.suptitle("Selective Qwen verification is useful for error triage, while full-set gain remains small", fontsize=9, y=1.02)
    save_all(fig, "fig3_vlm_ablation")


def figure_thresholds() -> None:
    result = load_json(ROOT / "artifacts" / "val_pure_qwen_unweighted_20260916_v2" / "result.json")
    tp = result["tp_scan"]
    ta = result["semantic_cutoffs"]
    write_csv("fig4_tp_scan_source.csv", tp)
    write_csv("fig4_ta_scan_source.csv", ta)

    fig = plt.figure(figsize=(7.2, 4.4))
    gs = fig.add_gridspec(2, 2, height_ratios=[1.0, 0.55], hspace=0.55, wspace=0.38)
    ax = fig.add_subplot(gs[0, 0])
    x = np.array([r["tp"] for r in tp])
    recall = np.array([r["recall"] for r in tp]) * 100
    candidates = np.array([r["retained"] for r in tp])
    ax.plot(x, recall, marker="o", color=COLORS["yolo"], lw=1.5, ms=3.5)
    ax.set_xlabel("Candidate threshold $t$")
    ax.set_ylabel("Candidate GT recall (%)", color=COLORS["yolo"])
    ax.tick_params(axis="y", labelcolor=COLORS["yolo"])
    ax.set_ylim(96.5, 97.85)
    ax2 = ax.twinx()
    ax2.plot(x, candidates, marker="s", color=COLORS["neutral"], lw=1.2, ms=3)
    ax2.set_ylabel("Retained candidates", color=COLORS["neutral"])
    ax2.tick_params(axis="y", labelcolor=COLORS["neutral"])
    ax.axvline(0.10, color=COLORS["negative"], ls="--", lw=1)
    ax.annotate("$T_p=0.10$\n97.55% recall\n3,043 candidates", xy=(0.10, 97.551), xytext=(0.145, 97.63),
                arrowprops={"arrowstyle": "->", "lw": 0.7}, fontsize=6.2)
    ax.set_title("Candidate-retention trade-off")
    panel_label(ax, "a")

    ax = fig.add_subplot(gs[0, 1])
    x = np.array([r["threshold"] for r in ta])
    acc = np.array([r["semantic_accuracy_given_localized"] for r in ta]) * 100
    localized = np.array([r["localized"] for r in ta])
    ax.plot(x, acc, marker="o", color=COLORS["confirm"], lw=1.5, ms=3.5)
    ax.set_xlabel("Direct-accept threshold $t$")
    ax.set_ylabel("Class accuracy | valid localization (%)", color=COLORS["confirm"])
    ax.tick_params(axis="y", labelcolor=COLORS["confirm"])
    ax.set_ylim(98.5, 99.7)
    ax2 = ax.twinx()
    ax2.plot(x, localized, marker="s", color=COLORS["neutral"], lw=1.2, ms=3)
    ax2.set_ylabel("Valid localized candidates", color=COLORS["neutral"])
    ax2.tick_params(axis="y", labelcolor=COLORS["neutral"])
    ax.axvline(0.80, color=COLORS["negative"], ls="--", lw=1)
    ax.annotate("$T_a=0.80$\n99.44%", xy=(0.80, 99.435), xytext=(0.62, 99.50),
                arrowprops={"arrowstyle": "->", "lw": 0.7}, fontsize=6.2)
    ax.text(0.82, 98.62, "+0.087 pp at 0.85\nwith 31 fewer valid candidates", fontsize=5.9)
    ax.set_title("Diminishing returns of higher confidence")
    panel_label(ax, "b")

    ax = fig.add_subplot(gs[1, :])
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    segments = [
        (0.00, 0.10, "Discard", "#D9D9D9"),
        (0.10, 0.20, "Review required", "#F5D6A7"),
        (0.20, 0.80, "Qwen verification\naccept only if Qwen confirms YOLO", "#C9D8EB"),
        (0.80, 1.00, "Directly accept YOLO", "#BFDCC9"),
    ]
    for lo, hi, label, color in segments:
        ax.add_patch(Rectangle((lo, 0.28), hi-lo, 0.35, facecolor=color, edgecolor="white"))
        ax.text((lo+hi)/2, 0.455, label, ha="center", va="center", fontsize=6.5)
    for pos, name in [(0.10, "$T_p$"), (0.20, "$T_r$"), (0.80, "$T_a$")]:
        ax.plot([pos, pos], [0.2, 0.72], color=COLORS["dark"], lw=0.8)
        ax.text(pos, 0.78, f"{name}={pos:.2f}", ha="center", fontsize=6.5, fontweight="bold")
    ax.text(0.18, 0.035, "$T_r=0.20$ is an engineering boundary,\nnot a sharp statistical elbow.",
            ha="center", va="top", fontsize=5.8, color=COLORS["negative"])
    ax.text(0.64, 0.035, "It excludes the lowest-quality region from semantic auto-confirmation\nand defines the cached Qwen review range.",
            ha="center", va="top", fontsize=5.8)
    panel_label(ax, "c")
    fig.suptitle("Validation-set selection of the three routing thresholds", fontsize=9, y=0.99)
    save_all(fig, "fig4_threshold_selection")


def write_contract_and_qa() -> None:
    text = """# Figure contract and QA record

## Figure contract

- Core conclusion: target-domain supervision produces the dominant gain, while Qwen is most defensible as a selective verifier that trades coverage for accepted-result precision.
- Archetypes: quantitative grid (Figures 1, 3, 4) and image plate + quantification (Figure 2).
- Backend: Python/matplotlib only.
- Final size: double-column, approximately 183 mm wide.
- Source data: frozen JSON artifacts and CSV files exported beside the figures.
- Statistics: single-run descriptive results; no confidence intervals or significance tests are claimed.
- Image integrity: no local retouching, object removal, or generative editing. Source images are resized only by matplotlib for display. Direct-VLM boxes are reconstructed from its normalized cached coordinates. YOLO target contours are existing cached overlays.

## Review-risk checks

- Figures distinguish development validation, diagnostic subsets, and independent public/laboratory tests.
- Missing cross-domain evaluations are shown as not tested, not imputed as zero.
- Figure 2 uses the same source image within each row; direct VLM boxes are not presented as masks.
- Figure 4 calls Tr an engineering boundary because the evidence does not contain a sharp independent elbow.
- SVG and PDF retain editable text; PNG is a preview; TIFF is exported at 600 dpi.
"""
    (OUT / "figure_contract_and_qa.md").write_text(text, encoding="utf-8")


def main() -> None:
    figure_model_progression()
    figure_qualitative_plate()
    figure_vlm_ablation()
    figure_thresholds()
    write_contract_and_qa()
    print(json.dumps({"output": str(OUT), "figures": 4}, ensure_ascii=False))


if __name__ == "__main__":
    main()
