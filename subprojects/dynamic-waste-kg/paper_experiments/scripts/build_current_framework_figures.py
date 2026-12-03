"""Draw the frozen 10-class visual pipeline and evidence-bounded KG framework.

These are method schematics, not performance plots. The E4 RGB-pair analysis and
S0 deterministic mock replay are shown as separate evidence paths. The diagrams
do not imply tested robot grasping, depth alignment, or VLM mask correction.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Rectangle


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "paper_experiments" / "figures" / "current_framework_20260929"
OUT.mkdir(parents=True, exist_ok=True)

FONT = FontProperties(fname=r"C:\Windows\Fonts\msyh.ttc")
FONT_BOLD = FontProperties(fname=r"C:\Windows\Fonts\msyhbd.ttc")

mpl.rcParams.update({
    "svg.fonttype": "none",
    "pdf.fonttype": 42,
    "figure.facecolor": "white",
    "savefig.facecolor": "white",
})

NAVY = "#183753"
BLUE = "#DCEBF5"
BLUE_EDGE = "#6B93B0"
TEAL = "#DFF1ED"
TEAL_EDGE = "#5B9C90"
AMBER = "#FFF0D8"
AMBER_EDGE = "#D6A563"
LILAC = "#EDE8F6"
LILAC_EDGE = "#9682B6"
RED = "#FCE9E5"
RED_EDGE = "#C97E70"
GREEN = "#E5F3E7"
GREEN_EDGE = "#70A77A"
INK = "#203747"
MUTED = "#557080"
LINE = "#667F8E"


def canvas(figsize: tuple[float, float], title: str, subtitle: str):
    fig, ax = plt.subplots(figsize=figsize)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.set_axis_off()
    ax.text(2, 96.5, title, fontproperties=FONT_BOLD, fontsize=23, color=NAVY,
            va="center")
    ax.text(2, 91.8, subtitle, fontproperties=FONT, fontsize=12.7, color=MUTED,
            va="center")
    ax.plot([2, 98], [88.5, 88.5], lw=1.7, color=BLUE_EDGE)
    return fig, ax


def panel(ax, x, y, w, h, label, edge=BLUE_EDGE, fill="#FBFDFE"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.25,rounding_size=1.0",
                                linewidth=1.35, edgecolor=edge, facecolor=fill))
    ax.add_patch(FancyBboxPatch((x, y + h - 8), w, 8,
                                boxstyle="round,pad=0.25,rounding_size=1.0",
                                linewidth=0, facecolor=NAVY))
    ax.add_patch(Rectangle((x, y + h - 8.2), w, 1.3, linewidth=0, facecolor=NAVY))
    ax.text(x + 1.25, y + h - 3.9, label, fontproperties=FONT_BOLD,
            fontsize=15.2, color="white", va="center")


def card(ax, x, y, w, h, title, lines=(), fill=BLUE, edge=BLUE_EDGE,
         title_size=15.3, body_size=12.3, align="center", lw=1.2):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.30,rounding_size=1.0",
                                linewidth=lw, edgecolor=edge, facecolor=fill))
    tx = x + (w / 2 if align == "center" else 1.5)
    ha = "center" if align == "center" else "left"
    if lines:
        ax.text(tx, y + h * .72, title, fontproperties=FONT_BOLD,
                fontsize=title_size, ha=ha, va="center", color=INK)
        ax.text(tx, y + h * .35, "\n".join(lines), fontproperties=FONT,
                fontsize=body_size, ha=ha, va="center", color=INK,
                linespacing=1.45)
    else:
        ax.text(tx, y + h / 2, title, fontproperties=FONT_BOLD,
                fontsize=title_size, ha=ha, va="center", color=INK)


def arrow(ax, x1, y1, x2, y2, label=None, color=LINE, lw=1.7,
          style="-|>", dash=False, label_dy=2.0):
    patch = FancyArrowPatch((x1, y1), (x2, y2), arrowstyle=style,
                            mutation_scale=16, linewidth=lw, color=color,
                            linestyle="--" if dash else "-")
    ax.add_patch(patch)
    if label:
        ax.text((x1 + x2) / 2, (y1 + y2) / 2 + label_dy, label,
                fontproperties=FONT, fontsize=11.5, ha="center", color=MUTED)


def save(fig, basename):
    fig.savefig(OUT / f"{basename}.svg", bbox_inches="tight", pad_inches=.10)
    fig.savefig(OUT / f"{basename}.pdf", bbox_inches="tight", pad_inches=.10)
    fig.savefig(OUT / f"{basename}.png", dpi=300, bbox_inches="tight", pad_inches=.10)
    plt.close(fig)


def visual_pipeline():
    fig, ax = canvas(
        (17.3, 9.1),
        "固定分割前端与选择性语义确认流程",
        "当前10类模型C · 输入640 · 三阈值(0.02 / 0.40 / 0.80) · Qwen V3只确认YOLO原类别",
    )
    panel(ax, 2.1, 13.5, 21.7, 72.2, "1  YOLO生成候选")
    panel(ax, 25.5, 13.5, 22.4, 72.2, "2  置信度路由")
    panel(ax, 49.6, 13.5, 24.5, 72.2, "3  目标级Qwen复核", edge=LILAC_EDGE)
    panel(ax, 75.8, 13.5, 22.1, 72.2, "4  保守输出与写入", edge=TEAL_EDGE)

    card(ax, 4.2, 64.5, 17.5, 12.0, "RGB场景图像", ["固定相机 / 待处理场景"],
         fill="#F3F7F9", title_size=16.0)
    arrow(ax, 13, 64.1, 13, 59.5)
    card(ax, 4.2, 45.0, 17.5, 14.0, "YOLO11n-seg", ["模型C · 10个视觉类别", "NMS IoU=0.70；max_det=300"],
         fill=BLUE, title_size=16.5, body_size=12.0)
    arrow(ax, 13, 44.8, 13, 40.5)
    card(ax, 4.2, 22.0, 17.5, 17.5, "实例候选 D_i", ["框 B_i · 掩膜 M_i", "类别 c_i · 置信度 C_i", "候选间掩膜去重 IoU=0.50"],
         fill=BLUE, title_size=16.0, body_size=12.3)
    ax.text(4.2, 16.8, "unknown不是YOLO训练类别", fontproperties=FONT,
            fontsize=11.3, color=MUTED)
    arrow(ax, 21.8, 30.0, 26.9, 49.5, color=BLUE_EDGE)

    route_rows = [
        (64.0, "C_i < 0.02", "丢弃：不写入实例", "#F1F3F4", "#A7B0B7"),
        (48.4, "0.02 ≤ C_i < 0.40", "保留：review_required", AMBER, AMBER_EDGE),
        (32.8, "0.40 ≤ C_i < 0.80", "仅此区间调用Qwen", LILAC, LILAC_EDGE),
        (17.2, "C_i ≥ 0.80", "直接接受YOLO", GREEN, GREEN_EDGE),
    ]
    for y, cond, result, fill, edge in route_rows:
        card(ax, 27.5, y, 18.5, 12.0, cond, [result], fill=fill, edge=edge,
             title_size=14.4, body_size=12.0)
    arrow(ax, 46.2, 38.8, 50.8, 38.8, "仅中置信", color=LILAC_EDGE,
          label_dy=3.0)

    # Two different views of one marked instance, not two model predictions.
    card(ax, 51.6, 62.0, 10.0, 14.2, "图像1", ["洋红轮廓原图", "保留目标位置"],
         fill="#F5F4F9", edge=LILAC_EDGE, title_size=14.8, body_size=11.3)
    card(ax, 62.5, 62.0, 9.7, 14.2, "图像2", ["外扩30%裁剪", "无标记"],
         fill="#F5F4F9", edge=LILAC_EDGE, title_size=14.8, body_size=11.3)
    arrow(ax, 61.7, 61.0, 61.7, 56.6)
    card(ax, 51.6, 43.0, 20.6, 13.0, "Qwen V3独立判断", ["输入10类名称和视觉参考描述", "不告知YOLO类别、分数或GT"],
         fill=LILAC, edge=LILAC_EDGE, title_size=15.5, body_size=12.0)
    arrow(ax, 61.7, 42.5, 61.7, 38.5)
    card(ax, 51.6, 24.3, 20.6, 13.5, "结构化响应", ["Top-1 / Top-2 / 可见证据", "无VLM自报置信度"],
         fill="#F5F4F9", edge=LILAC_EDGE, title_size=15.2, body_size=12.1)
    ax.text(51.6, 17.2, "Top-2及证据仅供审计，不参加融合打分", fontproperties=FONT,
            fontsize=11.2, color=MUTED)
    ax.plot([72.4, 75.2, 75.2], [31.0, 31.0, 50.9], color=LILAC_EDGE, linewidth=1.8)
    arrow(ax, 75.2, 50.9, 77.3, 50.9, color=LILAC_EDGE)
    arrow(ax, 75.2, 31.0, 77.3, 31.0, color=LILAC_EDGE)

    card(ax, 77.6, 63.0, 18.6, 13.3, "高置信直通", ["C_i ≥ 0.80", "接受YOLO原类别"],
         fill=GREEN, edge=GREEN_EDGE, title_size=15.2, body_size=12.0)
    card(ax, 77.6, 44.0, 18.6, 13.8, "中置信同类确认", ["合法Top-1 = YOLO类别", "接受YOLO原类别"],
         fill=GREEN, edge=GREEN_EDGE, title_size=15.0, body_size=11.7)
    card(ax, 77.6, 25.0, 18.6, 13.8, "其余保留候选", ["不一致 / unknown / 调用失败", "review_required"],
         fill=AMBER, edge=AMBER_EDGE, title_size=15.0, body_size=11.7)
    card(ax, 77.6, 16.0, 18.6, 6.0, "掩膜与YOLO类别均不自动更改", (),
         fill=TEAL, edge=TEAL_EDGE, title_size=11.8)

    ax.add_patch(FancyBboxPatch((2.3, 3.0), 95.4, 7.0,
                                boxstyle="round,pad=0.25,rounding_size=0.8",
                                facecolor="#F1F5F7", edgecolor="#B8C8D1", linewidth=1))
    ax.text(50, 6.5,
            "运行时只依据候选与VLM响应路由；GT掩膜IoU≥0.50仅用于离线评价，不是在线“定位合格”门控。",
            fontproperties=FONT, fontsize=12.5, color=INK, ha="center", va="center")
    save(fig, "fig1_selective_visual_pipeline")


def kg_framework():
    fig, ax = canvas(
        (17.3, 9.1),
        "三层知识状态与单目标场景更新框架",
        "KG保存类别先验、实例假设和事件证据；视觉精度来自模型，动作验证目前来自RGB图像与软件回放两条独立证据",
    )
    panel(ax, 2.0, 14.0, 47.0, 71.5, "A  可查询的三层知识状态", edge=BLUE_EDGE)
    panel(ax, 51.0, 14.0, 47.0, 71.5, "B  从感知到单目标状态更新", edge=TEAL_EDGE)

    # KG: the three horizontal bands correspond to node semantics, not Layer nodes.
    card(ax, 4.0, 61.6, 43.0, 16.0, "长期知识层  WasteCategory × 10",
         ["类别风险 · 易碎性 · 可抓取性等材料先验",
          "mineral_aggregate / tile / wood / … / glass"],
         fill=GREEN, edge=GREEN_EDGE, title_size=16.0, body_size=12.4)
    card(ax, 4.0, 39.0, 43.0, 18.8, "短期记忆层  Scene_t  /  ObjectInstance_i",
         ["Scene_t ─CONTAINS→ 实例_i ─CANDIDATE_OF→ 类别",
          "accepted才增加CONFIRMED_AS；待复核只保留候选关系",
          "实例保留mask引用、YOLO分数和识别／任务状态"],
         fill=BLUE, edge=BLUE_EDGE, title_size=15.2, body_size=11.9)
    card(ax, 4.0, 17.0, 43.0, 18.0, "事件日志层  append-only",
         ["DetectionEvent → VLMReviewEvent（仅真实调用时）",
          "Planning / Execution / SceneTransitionEvent（按发生写入）",
          "记录来源、输入、结果与状态变更；旧事件不覆盖"],
         fill=LILAC, edge=LILAC_EDGE, title_size=15.5, body_size=12.0)
    arrow(ax, 25.5, 61.3, 25.5, 58.2, color=LINE)
    arrow(ax, 25.5, 38.7, 25.5, 35.5, color=LINE)

    card(ax, 53.0, 63.4, 12.8, 13.8, "RGB当前帧", ["YOLO模型C", "十类候选"],
         fill=BLUE, edge=BLUE_EDGE, title_size=14.5, body_size=11.8)
    arrow(ax, 66.1, 70.2, 69.2, 70.2)
    card(ax, 69.4, 63.4, 12.6, 13.8, "三阈值+Qwen", ["仅中置信调用", "同类才确认"],
         fill=LILAC, edge=LILAC_EDGE, title_size=14.0, body_size=11.5)
    arrow(ax, 82.2, 70.2, 85.3, 70.2)
    card(ax, 85.5, 63.4, 10.5, 13.8, "VisionPacket", ["写入Scene", "与实例状态"],
         fill=TEAL, edge=TEAL_EDGE, title_size=13.1, body_size=11.5)
    ax.plot([90.8, 90.8, 63.3], [63.0, 61.0, 61.0], color=TEAL_EDGE, linewidth=1.8)
    arrow(ax, 63.3, 61.0, 63.3, 59.3, color=TEAL_EDGE)

    card(ax, 53.0, 45.0, 20.7, 14.0, "KG查询与资格门控", ["accepted／review_required分离", "类别风险与可抓取性为先验"],
         fill=TEAL, edge=TEAL_EDGE, title_size=14.5, body_size=11.6)
    arrow(ax, 74.0, 52.0, 77.0, 52.0)
    card(ax, 77.2, 45.0, 18.8, 14.0, "单目标一步规划", ["硬约束过滤；仅选一个目标", "结构化ActionPlan"],
         fill=AMBER, edge=AMBER_EDGE, title_size=14.2, body_size=11.6)

    ax.text(53.0, 40.6, "两组独立验证，不合并为真机实验", fontproperties=FONT_BOLD,
            fontsize=12.0, ha="left", color=NAVY)
    card(ax, 53.0, 18.0, 20.7, 19.3, "E4：真实RGB前后帧",
         ["固定视角，人工移除一件物体", "已知目标掩膜与下一帧候选比对", "17组中16组出现预期方向事件"],
         fill="#EFF5FA", edge=BLUE_EDGE, title_size=14.2, body_size=11.7)
    card(ax, 77.2, 18.0, 18.8, 19.3, "S0：确定性软件回放",
         ["mock执行器，不用真实图像推理", "50/50状态转移符合预设", "冲突／失败不误标完成"],
         fill="#F6F2E9", edge=AMBER_EDGE, title_size=14.0, body_size=11.5)
    arrow(ax, 86.6, 44.5, 86.6, 37.8, color=AMBER_EDGE, dash=True)

    ax.add_patch(FancyBboxPatch((2.3, 3.0), 95.4, 7.0,
                                boxstyle="round,pad=0.25,rounding_size=0.8",
                                facecolor="#F1F5F7", edgecolor="#B8C8D1", linewidth=1))
    ax.text(50, 6.5,
            "Scene_t → Scene_(t+1)只记录目标变化证据；D435i深度配准、ROS2机械臂抓取与真实动作成功率尚未验证。",
            fontproperties=FONT, fontsize=12.3, color=INK, ha="center", va="center")
    save(fig, "fig3_kg_framework")


if __name__ == "__main__":
    visual_pipeline()
    kg_framework()
    print(OUT)
