"""Plot the sequential selection evidence for Tp, Ta and Tr.

All panels use frozen validation artifacts. No model inference or API request is made.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
import numpy as np


ROOT = Path(__file__).resolve().parents[2]
TP_DIR = ROOT / "artifacts" / "waste10_full_C_validation_thresholds_20260923"
SEM_DIR = ROOT / "artifacts" / "top1_agreement_threshold_reassessment_20260924"
OUT_DIR = ROOT / "paper_experiments" / "figures"
OUT_STEM = OUT_DIR / "three_threshold_selection_20260924"
SOURCE_DATA = OUT_DIR / "three_threshold_selection_source_data_20260924.csv"


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def f(row: dict, key: str) -> float:
    return float(row[key])


def font_properties() -> FontProperties:
    candidates = [
        Path(r"C:\Windows\Fonts\msyh.ttc"),
        Path(r"C:\Windows\Fonts\simhei.ttf"),
    ]
    for path in candidates:
        if path.exists():
            return FontProperties(fname=str(path))
    return FontProperties(family="DejaVu Sans")


def main() -> int:
    public = read_csv(TP_DIR / "public_threshold_curve.csv")
    lab = read_csv(TP_DIR / "lab_threshold_curve.csv")
    grid = read_csv(SEM_DIR / "threshold_grid.csv")
    selection = json.loads((TP_DIR / "selection.json").read_text(encoding="utf-8"))

    # Panel A only needs the low-confidence range where Tp is decided.
    public_low = [row for row in public if f(row, "threshold") <= 0.10]
    lab_low = [row for row in lab if f(row, "threshold") <= 0.10]

    # Direct branch precision depends only on Ta. Use one row per Ta and exclude
    # Ta=0.90 because the stratified cache stops below 0.90, leaving no direct branch.
    ta_rows: dict[float, dict] = {}
    for row in grid:
        ta = f(row, "ta")
        if row["high_direct_precision"] and ta < 0.90:
            ta_rows.setdefault(ta, row)

    tr_rows = sorted(
        (row for row in grid if f(row, "ta") == 0.80),
        key=lambda row: f(row, "tr"),
    )
    pareto = [row for row in grid if row["high_direct_precision"]]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    source_rows: list[dict] = []
    for domain, rows in (("public", public_low), ("lab", lab_low)):
        for row in rows:
            source_rows.append({
                "panel": "A_Tp", "series": domain,
                "x": row["threshold"], "y": row["mask_recall_at_iou50"],
                "n1": row["candidates"], "n2": row["matched"], "note": "",
            })
    for ta, row in sorted(ta_rows.items()):
        source_rows.append({
            "panel": "B_Ta", "series": "direct_yolo_precision",
            "x": ta, "y": row["high_direct_precision"],
            "n1": row["high_direct"], "n2": row["high_direct_correct"], "note": "",
        })
    for row in tr_rows:
        source_rows.append({
            "panel": "C_Tr", "series": "vlm_agreement_precision",
            "x": row["tr"], "y": row["review_accept_precision"],
            "n1": row["review_accepted"], "n2": row["review_accepted_correct"], "note": "Ta=0.80",
        })
    for row in pareto:
        source_rows.append({
            "panel": "D_tradeoff", "series": f"Tr={row['tr']},Ta={row['ta']}",
            "x": float(row["accepted"]) / float(row["eligible"]),
            "y": row["accept_precision"], "n1": row["vlm_calls"],
            "n2": row["delta_correct_at_equal_coverage"], "note": "",
        })
    with SOURCE_DATA.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["panel", "series", "x", "y", "n1", "n2", "note"])
        writer.writeheader()
        writer.writerows(source_rows)

    fp = font_properties()
    mpl.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Microsoft YaHei", "SimHei", "Arial", "DejaVu Sans"],
        "svg.fonttype": "none",
        "pdf.fonttype": 42,
        "font.size": 7,
        "axes.linewidth": 0.7,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "legend.frameon": False,
        "xtick.major.width": 0.6,
        "ytick.major.width": 0.6,
    })

    fig, axes = plt.subplots(2, 2, figsize=(7.2, 5.5), constrained_layout=True)
    ax_a, ax_b, ax_c, ax_d = axes.flat
    blue, orange, teal, red, gray = "#3F6F9F", "#D98C4A", "#4F8A75", "#B84A4A", "#6E7479"

    # A: Tp from two-domain recall preservation.
    for rows, label, color, marker in (
        (public_low, "公开验证域", blue, "o"),
        (lab_low, "实验室验证域", orange, "s"),
    ):
        xs = [f(row, "threshold") for row in rows]
        ys = [100 * f(row, "mask_recall_at_iou50") for row in rows]
        ax_a.plot(xs, ys, marker=marker, ms=3.2, lw=1.3, color=color, label=label)
    public_floor = 100 * (f(public_low[0], "mask_recall_at_iou50") - 0.01)
    lab_floor = 100 * (f(lab_low[0], "mask_recall_at_iou50") - 0.01)
    ax_a.axhline(public_floor, color=blue, ls="--", lw=0.8, alpha=0.65)
    ax_a.axhline(lab_floor, color=orange, ls="--", lw=0.8, alpha=0.65)
    ax_a.axvline(0.02, color=red, ls=":", lw=1.2)
    ax_a.annotate("$T_p=0.02$\n公开域损失0.67 pp",
                  xy=(0.02, 92.8426), xytext=(0.045, 94.4),
                  arrowprops=dict(arrowstyle="->", lw=0.7, color=red),
                  color=red, fontproperties=fp, fontsize=6.5)
    ax_a.set(xlabel="候选置信度阈值", ylabel="Mask IoU50定位召回率（%）",
             title="a  候选阈值：两域召回约束")
    ax_a.set_ylim(90, 99)
    ax_a.legend(loc="lower left", prop=fp, fontsize=6.2)

    # B: Ta is the first direct-branch point reaching the precision floor.
    tas = sorted(ta_rows)
    p_high = [100 * f(ta_rows[x], "high_direct_precision") for x in tas]
    ax_b.plot(tas, p_high, color=blue, marker="o", ms=4, lw=1.4)
    ax_b.axhline(95, color=gray, ls="--", lw=0.9)
    ax_b.axvline(0.80, color=red, ls=":", lw=1.2)
    for x, y in zip(tas, p_high):
        ax_b.text(x, y + 0.35, f"{y:.2f}%", ha="center", va="bottom", fontsize=6.2)
    ax_b.annotate("最低合格点\n$T_a=0.80$", xy=(0.80, p_high[tas.index(0.80)]),
                  xytext=(0.765, 97.0), arrowprops=dict(arrowstyle="->", lw=0.7, color=red),
                  color=red, ha="center", fontproperties=fp, fontsize=6.5)
    ax_b.set(xlabel="$T_a$", ylabel="直接YOLO分支精度（%）",
             title="b  自动接受阈值：高置信分支可靠性")
    ax_b.set_xticks(tas)
    ax_b.set_ylim(91.5, 98.2)

    # C: Tr is chosen after Ta has been fixed.
    trs = [f(row, "tr") for row in tr_rows]
    p_review = [100 * f(row, "review_accept_precision") for row in tr_rows]
    ax_c.plot(trs, p_review, color=teal, marker="o", ms=4, lw=1.4)
    ax_c.axhline(95, color=gray, ls="--", lw=0.9)
    ax_c.axvline(0.40, color=red, ls=":", lw=1.2)
    for x, y in zip(trs, p_review):
        ax_c.text(x, y + 0.45, f"{y:.2f}%", ha="center", va="bottom", fontsize=6.2)
    ax_c.annotate("最低合格下界\n$T_r=0.40$", xy=(0.40, p_review[trs.index(0.40)]),
                  xytext=(0.47, 98.8), arrowprops=dict(arrowstyle="->", lw=0.7, color=red),
                  color=red, ha="center", fontproperties=fp, fontsize=6.5)
    ax_c.set(xlabel="$T_r$（固定 $T_a=0.80$）", ylabel="Top-1一致确认精度（%）",
             title="c  VLM复核下界：一致确认可靠性")
    ax_c.set_xticks(trs)
    ax_c.set_ylim(88.5, 101.5)

    # D: precision/coverage/call-cost trade-off across the tested grid.
    cover = np.array([100 * float(row["accepted"]) / float(row["eligible"]) for row in pareto])
    precision = np.array([100 * f(row, "accept_precision") for row in pareto])
    calls = np.array([f(row, "vlm_calls") for row in pareto])
    delta = np.array([f(row, "delta_correct_at_equal_coverage") for row in pareto])
    scatter = ax_d.scatter(cover, precision, s=18 + calls * 0.18, c=delta,
                           cmap="viridis", vmin=0, vmax=max(delta), alpha=0.78,
                           edgecolor="white", linewidth=0.45)
    selected = next(row for row in pareto if f(row, "tr") == 0.40 and f(row, "ta") == 0.80)
    sx = 100 * float(selected["accepted"]) / float(selected["eligible"])
    sy = 100 * f(selected, "accept_precision")
    ax_d.scatter([sx], [sy], marker="*", s=150, color=red, edgecolor="white", linewidth=0.7, zorder=5)
    ax_d.annotate("0.40/0.80\n95.34%, 覆盖75.41%\n调用199, $\\Delta N@K=+13$",
                  xy=(sx, sy), xytext=(58, 94.0),
                  arrowprops=dict(arrowstyle="->", lw=0.7, color=red),
                  color=red, fontproperties=fp, fontsize=6.2)
    old = next(row for row in pareto if f(row, "tr") == 0.80 and f(row, "ta") == 0.85)
    ox = 100 * float(old["accepted"]) / float(old["eligible"])
    oy = 100 * f(old, "accept_precision")
    ax_d.annotate("旧窄区间0.80/0.85\n$\\Delta N@K=+2$",
                  xy=(ox, oy), xytext=(75, 97.3),
                  arrowprops=dict(arrowstyle="->", lw=0.6, color=gray),
                  color=gray, fontproperties=fp, fontsize=5.9)
    cbar = fig.colorbar(scatter, ax=ax_d, fraction=0.055, pad=0.03)
    cbar.set_label("同覆盖正确数增量 $\\Delta N@K$", fontproperties=fp, fontsize=6.2)
    ax_d.set(xlabel="自动覆盖率（%）", ylabel="总自动接受精度（%）",
             title="d  精度—覆盖—调用成本权衡")
    ax_d.set_xlim(55, 96)
    ax_d.set_ylim(92.5, 98.2)

    for ax in axes.flat:
        ax.title.set_fontproperties(fp)
        ax.xaxis.label.set_fontproperties(fp)
        ax.yaxis.label.set_fontproperties(fp)
        ax.grid(axis="y", color="#D9DDE1", lw=0.5, alpha=0.65)
        ax.tick_params(labelsize=6.3)

    fig.suptitle("三阈值的顺序确定：先保定位召回，再控制自动接受风险，最后确定VLM复核区间",
                 fontproperties=fp, fontsize=9.2, fontweight="bold")
    fig.savefig(OUT_STEM.with_suffix(".svg"), bbox_inches="tight")
    fig.savefig(OUT_STEM.with_suffix(".pdf"), bbox_inches="tight")
    fig.savefig(OUT_STEM.with_suffix(".png"), dpi=300, bbox_inches="tight")
    fig.savefig(OUT_STEM.with_suffix(".tiff"), dpi=600, bbox_inches="tight")
    plt.close(fig)
    print(OUT_STEM)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
