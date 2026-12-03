"""Publication figures for the frozen 10-class YOLO–Qwen–KG manuscript.

Figure contract
---------------
Fig. 1 claim: YOLO owns localization; confidence routes candidates; only the
medium band receives independent Qwen classification; Python confirms the
original category on Top-1 agreement and leaves the mask unchanged.
Fig. 3 claim: the KG separates category priors, current instance state, and
append-only evidence; RGB change and deterministic replay are separate tests,
not evidence of a physical robot grasp.

The E4 RGB photographs and model-rendered mask image are used without
brightness, contrast, or color changes. The magenta outline in Fig. 1 is the
saved model polygon for one real candidate; the crop follows the documented
30-percent-per-side rule. No Qwen response is invented for the example image.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Polygon
from PIL import Image


ROOT = Path(r"C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg")
E4_ROOT = Path(r"E:\博论相关\test_my\windows_e4_capture")
OUT = ROOT / "paper_experiments" / "figures" / "manuscript_framework_final_20260929"
OUT.mkdir(parents=True, exist_ok=True)

CASE_MEDIUM = "comparison_scene_001_20260717_003408"
CASE_TRANSITION = "comparison_scene_001_20260717_003218"
RAW_MEDIUM = E4_ROOT / CASE_MEDIUM / "rgb" / "C0_fixed_scene.jpg"
PRED_MEDIUM = ROOT / "artifacts" / "e4_windows_capture_model_c_20260926" / CASE_MEDIUM / "before_prediction.jpg"
RECORDS_MEDIUM = ROOT / "artifacts" / "e4_windows_capture_model_c_20260926" / CASE_MEDIUM / "before_yolo_records.json"
BEFORE = E4_ROOT / CASE_TRANSITION / "rgb" / "C0_fixed_scene.jpg"
AFTER = E4_ROOT / CASE_TRANSITION / "rgb" / "C1_variant_scene.jpg"

for required in (RAW_MEDIUM, PRED_MEDIUM, RECORDS_MEDIUM, BEFORE, AFTER):
    if not required.is_file():
        raise FileNotFoundError(required)

with RECORDS_MEDIUM.open(encoding="utf-8") as stream:
    records = json.load(stream)
sample = next(item for item in records if item["temp_id"] == "det_004")
assert sample["yolo_class_name"] == "tile"
assert 0.40 <= float(sample["yolo_confidence"]) < 0.80

raw_medium = np.asarray(Image.open(RAW_MEDIUM).convert("RGB"))
pred_medium = np.asarray(Image.open(PRED_MEDIUM).convert("RGB"))
before = np.asarray(Image.open(BEFORE).convert("RGB"))
after = np.asarray(Image.open(AFTER).convert("RGB"))

x1, y1, x2, y2 = [float(value) for value in sample["bbox_xyxy"]]
bw, bh = x2 - x1, y2 - y1
crop_box = (
    max(0, math.floor(x1 - 0.30 * bw)),
    max(0, math.floor(y1 - 0.30 * bh)),
    min(raw_medium.shape[1], math.ceil(x2 + 0.30 * bw)),
    min(raw_medium.shape[0], math.ceil(y2 + 0.30 * bh)),
)
crop = np.asarray(Image.open(RAW_MEDIUM).convert("RGB").crop(crop_box))
polygon = np.asarray(sample["mask_polygon"], dtype=float)

mpl.rcParams.update({
    "font.family": "Microsoft YaHei",
    "font.sans-serif": ["Microsoft YaHei", "Arial", "DejaVu Sans"],
    "svg.fonttype": "none",
    "pdf.fonttype": 42,
    "font.size": 9,
    "savefig.facecolor": "white",
})

NAVY = "#17364E"
INK = "#203849"
MUTED = "#536A79"
LINE = "#A8BBC7"
BLUE = "#E8F1F7"
BLUE_EDGE = "#6D9AB5"
GREEN = "#E8F3EC"
GREEN_EDGE = "#6FA17A"
AMBER = "#FFF3E2"
AMBER_EDGE = "#C5914D"
PURPLE = "#F0ECF7"
PURPLE_EDGE = "#9783B4"
GRAY = "#F2F5F6"
MAGENTA = "#D027A6"


def canvas(title: str, subtitle: str):
    fig = plt.figure(figsize=(6.75, 8.10), dpi=160, facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    ax.text(0.055, 0.965, title, fontsize=16.2, weight="bold", color=NAVY, va="top")
    ax.text(0.055, 0.927, subtitle, fontsize=8.0, color=MUTED, va="top")
    ax.plot([0.055, 0.945], [0.906, 0.906], color=BLUE_EDGE, lw=1.2)
    return fig, ax


def box(ax, x, y, w, h, fill="white", edge=LINE, radius=0.012, lw=0.9):
    patch = FancyBboxPatch(
        (x, y), w, h, boxstyle=f"round,pad=0,rounding_size={radius}",
        linewidth=lw, edgecolor=edge, facecolor=fill, transform=ax.transAxes,
    )
    ax.add_patch(patch)
    return patch


def label(ax, x, y, value, size=9.0, weight="normal", color=INK, ha="left", va="top"):
    return ax.text(x, y, value, fontsize=size, weight=weight, color=color,
                   ha=ha, va=va, transform=ax.transAxes)


def arrow(ax, start, end, color=MUTED, lw=1.2, style="-|>", dashed=False):
    patch = FancyArrowPatch(
        start, end, arrowstyle=style, mutation_scale=9.5, linewidth=lw,
        color=color, linestyle="--" if dashed else "-",
        transform=ax.transAxes, zorder=10,
    )
    ax.add_patch(patch)


def photo(fig, ax, rect, data, *, magenta_polygon=None):
    x, y, w, h = rect
    child = fig.add_axes([x, y, w, h])
    child.imshow(data, interpolation="nearest")
    if magenta_polygon is not None:
        child.add_patch(Polygon(magenta_polygon, closed=True, fill=False,
                                edgecolor=MAGENTA, linewidth=2.4, joinstyle="round"))
    child.set_xticks([])
    child.set_yticks([])
    for spine in child.spines.values():
        spine.set_color(LINE)
        spine.set_linewidth(0.8)
    return child


def section(ax, y, number, title, color=BLUE_EDGE):
    box(ax, 0.055, y, 0.89, 0.040, fill=NAVY, edge=NAVY, radius=0.008)
    label(ax, 0.071, y + 0.028, f"{number}  {title}", size=10.0, weight="bold", color="white")


def save(fig, stem):
    for ext in ("png", "svg", "pdf"):
        kwargs = {"dpi": 400} if ext == "png" else {}
        fig.savefig(OUT / f"{stem}.{ext}", **kwargs)
    plt.close(fig)


def build_visual_pipeline():
    fig, ax = canvas(
        "选择性视觉确认流程",
        "固定模型C · 640像素 · 10类 · Tp=0.02，Tr=0.40，Ta=0.80",
    )

    section(ax, 0.849, "A", "YOLO11n-seg生成实例掩膜与类别假设")
    photo(fig, ax, (0.073, 0.682, 0.245, 0.137), raw_medium)
    photo(fig, ax, (0.358, 0.682, 0.245, 0.137), pred_medium)
    label(ax, 0.073, 0.837, "RGB输入", size=8.2, weight="bold")
    label(ax, 0.358, 0.837, "模型C掩膜输出", size=8.2, weight="bold")
    arrow(ax, (0.320, 0.757), (0.355, 0.757), BLUE_EDGE)
    arrow(ax, (0.606, 0.757), (0.642, 0.757), BLUE_EDGE)
    box(ax, 0.644, 0.690, 0.282, 0.137, fill=BLUE, edge=BLUE_EDGE)
    label(ax, 0.661, 0.810, "实例候选 D_i", size=10, weight="bold")
    label(ax, 0.661, 0.787, "B_i：框    M_i：掩膜", size=8.5)
    label(ax, 0.661, 0.764, "c_i：tile", size=8.4)
    label(ax, 0.661, 0.741, "C_i：0.745（本图示例）", size=8.4)
    label(ax, 0.073, 0.670, "图像仅用于说明候选与双图构造；未给该实例虚构Qwen判断。", size=7.4, color=MUTED)

    section(ax, 0.612, "B", "按YOLO置信度进行三阈值路由")
    route = [
        (0.073, 0.210, GRAY, LINE, "C_i < 0.02", "丢弃", "不进入短期图谱"),
        (0.291, 0.210, AMBER, AMBER_EDGE, "0.02 ≤ C_i < 0.40", "待复核", "保留候选，不调用Qwen"),
        (0.509, 0.210, PURPLE, PURPLE_EDGE, "0.40 ≤ C_i < 0.80", "调用Qwen", "仅此区间语义复核"),
        (0.727, 0.200, GREEN, GREEN_EDGE, "C_i ≥ 0.80", "直接接受", "保持YOLO原类别"),
    ]
    for x, w, fill, edge, condition, action, detail in route:
        box(ax, x, 0.475, w, 0.115, fill=fill, edge=edge)
        label(ax, x + w/2, 0.568, condition, size=8.1, weight="bold", ha="center")
        label(ax, x + w/2, 0.538, action, size=9.0, weight="bold", ha="center")
        label(ax, x + w/2, 0.505, detail, size=7.1, ha="center")
    arrow(ax, (0.617, 0.475), (0.617, 0.448), PURPLE_EDGE)
    label(ax, 0.073, 0.461, "阈值在验证集形成并冻结；GT掩膜IoU仅用于离线评价。", size=7.4, color=MUTED)

    section(ax, 0.397, "C", "仅对中置信目标构造双图输入，Qwen独立判断")
    photo(fig, ax, (0.072, 0.242, 0.252, 0.121), raw_medium, magenta_polygon=polygon)
    photo(fig, ax, (0.356, 0.242, 0.168, 0.121), crop)
    label(ax, 0.072, 0.382, "图像1：洋红轮廓定位", size=7.7, weight="bold")
    label(ax, 0.356, 0.382, "图像2：外扩30%裁剪", size=7.7, weight="bold")
    arrow(ax, (0.527, 0.308), (0.558, 0.308), PURPLE_EDGE)
    box(ax, 0.561, 0.246, 0.366, 0.127, fill=PURPLE, edge=PURPLE_EDGE)
    label(ax, 0.578, 0.355, "Qwen V3：10类视觉参考描述", size=8.8, weight="bold")
    label(ax, 0.578, 0.328, "不告知YOLO类别、分数或GT", size=8.1)
    label(ax, 0.578, 0.303, "返回Top-1 / Top-2 / 可见证据", size=8.1)
    label(ax, 0.578, 0.278, "无自报置信度；证据只供审计", size=7.9)
    label(ax, 0.072, 0.228, "裁剪保留邻近上下文，不以掩膜抠图替代原始像素。", size=7.4, color=MUTED)

    section(ax, 0.170, "D", "Python裁决并写入实例状态；VLM不修改类别或掩膜")
    box(ax, 0.073, 0.050, 0.414, 0.095, fill=GREEN, edge=GREEN_EDGE)
    label(ax, 0.091, 0.132, "中置信：合法Top-1 = YOLO类别", size=8.4, weight="bold")
    label(ax, 0.091, 0.105, "accepted；CONFIRMED_AS原类别", size=8.2)
    label(ax, 0.091, 0.077, "高置信分支直接确认YOLO", size=7.6, color=MUTED)
    box(ax, 0.514, 0.050, 0.413, 0.095, fill=AMBER, edge=AMBER_EDGE)
    label(ax, 0.532, 0.132, "不同类 / unknown / 响应无效", size=8.5, weight="bold")
    label(ax, 0.532, 0.105, "review_required；仅CANDIDATE_OF", size=8.0)
    label(ax, 0.532, 0.077, "不把VLM答案自动写成新类别", size=7.6, color=MUTED)
    save(fig, "fig1_visual_pipeline")


def build_kg_framework():
    fig, ax = canvas(
        "三层知识状态与单目标更新框架",
        "属性图保存类别先验、当前实例和来源事件；规划与变化判定在程序中执行",
    )
    # Column headers.
    box(ax, 0.055, 0.855, 0.536, 0.040, fill=NAVY, edge=NAVY)
    box(ax, 0.609, 0.855, 0.336, 0.040, fill=NAVY, edge=NAVY)
    label(ax, 0.071, 0.883, "A  可查询的三层KG结构", size=10.0, weight="bold", color="white")
    label(ax, 0.624, 0.883, "B  状态写入与单步使用", size=9.6, weight="bold", color="white")

    # A: category priors.
    box(ax, 0.055, 0.684, 0.536, 0.150, fill=GREEN, edge=GREEN_EDGE)
    label(ax, 0.071, 0.818, "长期知识  WasteCategory × 10", size=9.8, weight="bold")
    names = [(0.141, "tile"), (0.304, "glass"), (0.473, "mineral_\naggregate")]
    for x, name in names:
        circle = Circle((x, 0.752), 0.034, facecolor="white", edgecolor=GREEN_EDGE,
                        linewidth=1.0, transform=ax.transAxes)
        ax.add_patch(circle)
        label(ax, x, 0.753, name, size=5.8 if "mineral" in name else 7.8,
              weight="bold", ha="center", va="center")
    label(ax, 0.071, 0.705, "类别先验：风险 · 易碎性 · 可抓取性 · 默认处理边界", size=7.7)
    arrow(ax, (0.323, 0.684), (0.323, 0.657), GREEN_EDGE)

    # A: current scene and relations.
    box(ax, 0.055, 0.465, 0.536, 0.191, fill=BLUE, edge=BLUE_EDGE)
    label(ax, 0.071, 0.639, "短期记忆  Scene_t 与 ObjectInstance", size=9.8, weight="bold")
    box(ax, 0.077, 0.563, 0.105, 0.045, fill="white", edge=BLUE_EDGE)
    label(ax, 0.129, 0.591, "Scene_t", size=8.0, weight="bold", ha="center")
    for x, name, state in [(0.267, "obj_01", "accepted"),
                           (0.485, "obj_02", "review")]:
        box(ax, x - 0.050, 0.562, 0.102, 0.046, fill="white", edge=BLUE_EDGE)
        label(ax, x, 0.592, name, size=7.7, weight="bold", ha="center")
        label(ax, x, 0.573, state, size=6.9, ha="center", color=MUTED)
    arrow(ax, (0.182, 0.586), (0.215, 0.586), BLUE_EDGE)
    ax.plot([0.182, 0.182], [0.616, 0.608], color=BLUE_EDGE, lw=1.0, transform=ax.transAxes)
    ax.plot([0.182, 0.485], [0.616, 0.616], color=BLUE_EDGE, lw=1.0, transform=ax.transAxes)
    arrow(ax, (0.267, 0.616), (0.267, 0.608), BLUE_EDGE)
    arrow(ax, (0.485, 0.616), (0.485, 0.608), BLUE_EDGE)
    label(ax, 0.081, 0.533, "Scene —CONTAINS→ 实例 —CANDIDATE_OF→ 类别", size=7.8)
    label(ax, 0.081, 0.510, "仅accepted增加CONFIRMED_AS；待复核不改类", size=7.8)
    label(ax, 0.081, 0.486, "保存掩膜引用、YOLO分数、识别/任务状态", size=7.7)
    arrow(ax, (0.323, 0.465), (0.323, 0.438), PURPLE_EDGE)

    # A: event provenance.
    box(ax, 0.055, 0.272, 0.536, 0.165, fill=PURPLE, edge=PURPLE_EDGE)
    label(ax, 0.071, 0.419, "追加式事件日志  只记录实际发生的操作", size=9.6, weight="bold")
    event_positions = [(0.140, "检测"), (0.307, "VLM复核*"), (0.476, "场景变化")]
    for x, name in event_positions:
        circle = Circle((x, 0.358), 0.039, facecolor="white", edgecolor=PURPLE_EDGE,
                        linewidth=1.0, transform=ax.transAxes)
        ax.add_patch(circle)
        label(ax, x, 0.360, name, size=7.2, weight="bold", ha="center", va="center")
    label(ax, 0.071, 0.309, "每类事件独立关联来源图像、候选与状态变更", size=7.7)
    label(ax, 0.071, 0.287, "* VLMReviewEvent仅在实际调用Qwen时创建", size=7.3, color=MUTED)

    # B: measured RGB pair (photo-only, no robot inference implied).
    photo(fig, ax, (0.623, 0.735, 0.143, 0.101), before)
    photo(fig, ax, (0.791, 0.735, 0.143, 0.101), after)
    label(ax, 0.623, 0.844, "动作前RGB", size=7.7, weight="bold")
    label(ax, 0.791, 0.844, "人工移除后", size=7.7, weight="bold")
    arrow(ax, (0.768, 0.787), (0.789, 0.787), MUTED)
    label(ax, 0.623, 0.721, "E4独立照片对：人工移除", size=7.0, color=MUTED)

    process = [
        (0.615, BLUE, BLUE_EDGE, "视觉结果入图", "YOLO候选 / Qwen同类确认"),
        (0.516, GREEN, GREEN_EDGE, "查询类别先验", "accepted与review_required分流"),
        (0.417, AMBER, AMBER_EDGE, "单目标一步规划", "硬约束过滤；输出结构化计划"),
        (0.318, BLUE, BLUE_EDGE, "动作后重新观测", "新Scene；目标掩膜变化事件"),
    ]
    for y, fill, edge, title, detail in process:
        box(ax, 0.623, y, 0.311, 0.080, fill=fill, edge=edge)
        label(ax, 0.639, y + 0.066, title, size=8.5, weight="bold")
        label(ax, 0.639, y + 0.032, detail, size=7.2)
    for top in (0.615, 0.516, 0.417):
        arrow(ax, (0.778, top), (0.778, top - 0.020), MUTED)

    # Explicitly separate the two evaluation tracks.
    box(ax, 0.609, 0.251, 0.336, 0.060, fill=GRAY, edge=LINE)
    label(ax, 0.625, 0.296, "两组独立验证", size=8.5, weight="bold")
    label(ax, 0.625, 0.272, "E4：17组RGB变化；S0：50组软件回放", size=7.3)

    box(ax, 0.055, 0.080, 0.890, 0.154, fill=GRAY, edge=LINE)
    label(ax, 0.073, 0.215, "知识图谱的作用边界", size=10.0, weight="bold")
    label(ax, 0.073, 0.184, "类别知识供规划查询；短期实例和事件可追溯到输入图像与程序裁决。", size=8.0)
    label(ax, 0.073, 0.155, "当前Qwen V3独立判类，不读取历史视觉属性原型或KG处理策略。", size=8.0)
    label(ax, 0.073, 0.126, "E4验证人工移除后的RGB重观测；S0验证软件状态迁移；真机执行属于后续研究。", size=8.0)
    label(ax, 0.073, 0.097, "节点与关系为模式示意；右上角照片为真实采集。", size=7.4, color=MUTED)
    save(fig, "fig3_kg_state")


if __name__ == "__main__":
    build_visual_pipeline()
    build_kg_framework()
    print(OUT)
