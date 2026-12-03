"""Reproducible manuscript KG figures from the frozen category seed and E4 case.

The category matrix is a display of expert-authored priors, not measured
material properties. The E4 case is an RGB target-only projection after a
human removal, not an autonomous grasp or a Qwen review.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon
from PIL import Image


ROOT = Path(__file__).resolve().parents[2]
CASE = ROOT / "artifacts/e4_windows_capture_model_c_20260926/kg_demo_003218"
SOURCE = ROOT / "artifacts/e4_windows_capture_model_c_20260926/comparison_scene_001_20260717_003218"
CAPTURE = Path(r"E:\博论相关\test_my\windows_e4_capture\comparison_scene_001_20260717_003218\rgb")
OUT = ROOT / "paper_experiments/figures/kg_paper_20260929"
OUT.mkdir(parents=True, exist_ok=True)

graph = json.loads((CASE / "graph_snapshot.json").read_text(encoding="utf-8"))
summary = json.loads((CASE / "summary.json").read_text(encoding="utf-8"))
records = json.loads((SOURCE / "before_yolo_records.json").read_text(encoding="utf-8"))
assert len(graph["categories"]) == 10 and len(graph["instances"]) == 1
assert {e["event_type"] for e in graph["events"]} == {"DetectionEvent", "SceneTransitionEvent"}
assert summary["target_route"] == "direct_yolo_accept" and summary["attempt_count"] == 0
target = next(r for r in records if r["yolo_class_name"] == summary["yolo_class"] and abs(r["yolo_confidence"] - summary["yolo_confidence"]) < 0.00001)

mpl.rcParams.update({"font.family": "Microsoft YaHei", "font.sans-serif": ["Microsoft YaHei", "Arial", "DejaVu Sans"], "svg.fonttype": "none", "pdf.fonttype": 42, "font.size": 9, "savefig.facecolor": "white"})
NAVY, INK, MUTED, LINE = "#17364E", "#203849", "#596F7B", "#B6C7D0"
GREEN, BLUE, PURPLE, AMBER = "#E5F1E9", "#E8F1F7", "#EFEAF7", "#FFF1DD"


def save(fig, stem):
    for extension in ("png", "svg", "pdf"):
        fig.savefig(OUT / f"{stem}.{extension}", dpi=300 if extension == "png" else None, bbox_inches="tight", pad_inches=0.12)
    plt.close(fig)


def card(ax, x, y, w, h, title, subtitle="", fill="white", edge=LINE, title_size=10):
    patch = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.008,rounding_size=0.015", facecolor=fill, edgecolor=edge, linewidth=1, transform=ax.transAxes)
    ax.add_patch(patch)
    ax.text(x + 0.02, y + h - 0.04, title, color=INK, weight="bold", fontsize=title_size, va="top", transform=ax.transAxes)
    if subtitle:
        ax.text(x + 0.02, y + h - 0.086, subtitle, color=MUTED, fontsize=8.2, va="top", transform=ax.transAxes)


def arrow(ax, start, end, label=None):
    ax.add_patch(FancyArrowPatch(start, end, arrowstyle="-|>", mutation_scale=12, color="#617D8B", linewidth=1.2, transform=ax.transAxes))
    if label:
        ax.text((start[0]+end[0])/2, (start[1]+end[1])/2+0.013, label, ha="center", color=MUTED, fontsize=7.8, transform=ax.transAxes)


def figure_schema():
    fig, ax = plt.subplots(figsize=(8.0, 6.0), dpi=160)
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    ax.text(.04, .965, "三层知识图谱：类别先验、实例状态与来源事件", color=NAVY, weight="bold", fontsize=13.0, va="top")
    ax.text(.04, .885, "节点和关系为模式图；图中不表示当前案例发生过VLM复核或机器人抓取。", color=MUTED, fontsize=8.7)
    card(ax, .04, .67, .92, .19, "长期知识层  WasteCategory × 10", "类别先验由人工设定，可查询，不等于当前实例的观测值。", GREEN, "#7BA986", 12)
    ax.text(.07, .705, "category_name     risk_level     fragility     graspability_prior     default_handling_policy", color=INK, fontsize=9, transform=ax.transAxes)
    card(ax, .04, .39, .92, .19, "短期场景层  Scene → ObjectInstance → WasteCategory", "CONTAINS 连接图像与实例；CANDIDATE_OF 记录YOLO假设；确认后增加 CONFIRMED_AS。", BLUE, "#7DA7BE", 12)
    ax.text(.07, .425, "YOLO置信度 · 二维框/掩膜引用 · recognition_status · task_status · 当前处理边界", color=INK, fontsize=9, transform=ax.transAxes)
    card(ax, .04, .11, .92, .19, "追加式事件层  Event → Scene / ObjectInstance", "DetectionEvent 记录检测；VLMReviewEvent 仅在实际调用时产生；SceneTransitionEvent 记录重观测。", PURPLE, "#9B8AB6", 12)
    ax.text(.07, .145, "事件时间 · 来源 · 版本/阈值 · 关联对象 · 原始图像/掩膜证据引用", color=INK, fontsize=9, transform=ax.transAxes)
    arrow(ax, (.5, .665), (.5, .585), "类别查询")
    arrow(ax, (.5, .385), (.5, .305), "状态来源")
    save(fig, "fig3_kg_schema")


def figure_priors():
    cats = graph["categories"]
    names = list(cats)
    fields = [("risk_level", "风险先验"), ("fragility", "易碎性先验"), ("graspability_prior", "可抓取性先验"), ("default_handling_policy", "默认处理边界")]
    cmap = {"low": ("#E4F0E9", "低"), "medium": ("#FFF0D9", "中"), "high": ("#F8E2E0", "高"), "auto_allowed": ("#E4F0E9", "允许自动候选"), "human_confirmation_required": ("#FFF0D9", "需人工确认")}
    fig, ax = plt.subplots(figsize=(8.0, 6.5), dpi=160)
    ax.set_xlim(-.2, 5.0); ax.set_ylim(-1.05, 11.25); ax.axis("off")
    ax.text(-.15, 11.18, "10类建筑废弃物的长期知识先验", color=NAVY, fontsize=13.0, weight="bold", va="top")
    ax.text(-.15, 10.40, "下表直接读取当前KG种子；这些是类别级规则，不是物体级实测或抓取成功率。", color=MUTED, fontsize=8.7)
    xvals = [1.45, 2.35, 3.25, 4.15]
    ax.text(-.1, 9.98, "WasteCategory", weight="bold", color=INK, fontsize=9.2, va="center")
    for x, (_, title) in zip(xvals, fields): ax.text(x, 9.98, title, ha="center", va="center", weight="bold", color=INK, fontsize=9.2)
    for row, name in enumerate(names):
        y = 9.35 - row*.89
        ax.text(-.1, y, name, color=INK, fontsize=9.2, va="center")
        for x, (key, _) in zip(xvals, fields):
            value = cats[name][key]
            fill, label = cmap[value]
            ax.add_patch(FancyBboxPatch((x-.42, y-.32), .84, .64, boxstyle="round,pad=0.02,rounding_size=0.08", facecolor=fill, edgecolor="#DAE3E7", linewidth=.7))
            ax.text(x, y, label, ha="center", va="center", color=INK, fontsize=8.6)
    ax.text(-.1, -.58, "用途：运行时先得到可接受的类别，再查询处理边界；类别先验不授权具体机械臂动作。", color=MUTED, fontsize=8.8)
    save(fig, "fig4_kg_category_priors")


def figure_case():
    before = np.asarray(Image.open(CAPTURE / "C0_fixed_scene.jpg").convert("RGB"))
    after = np.asarray(Image.open(CAPTURE / "C1_variant_scene.jpg").convert("RGB"))
    fig = plt.figure(figsize=(8.0, 7.1), dpi=160)
    ax = fig.add_axes([0,0,1,1]); ax.set_xlim(0,1); ax.set_ylim(0,1); ax.axis("off")
    ax.text(.04, .965, "E4实测案例：RGB重观测与目标级知识状态更新", color=NAVY, weight="bold", fontsize=13.0, va="top")
    ax.text(.04, .895, "人工指定对应目标；模型C检测；人工移除。只展示该目标的图谱投影。", color=MUTED, fontsize=8.7)
    panels = [(.045, .49, .42, .35, before, "Scene C0 · 移除前"), (.535, .49, .42, .35, after, "Scene C1 · 移除后")]
    for x,y,w,h,img,label in panels:
        inner = fig.add_axes([x,y,w,h]); inner.imshow(img); inner.axis("off")
        inner.set_title(label, fontsize=10.2, color=INK, loc="left", pad=5)
    first_ax = fig.axes[1]
    first_ax.add_patch(Polygon(np.asarray(target["mask_polygon"], dtype=float), closed=True, fill=False, edgecolor="#EE2B9F", linewidth=2.3))
    ax.text(.04, .446, "洋红轮廓：已保存的YOLO目标掩膜；后图同位置目标消失。其余物体未作完整场景审计。", color=MUTED, fontsize=8.6)
    card(ax, .045, .26, .91, .13, "类别与实例", fill=BLUE, edge="#7DA7BE", title_size=10.5)
    ax.text(.068, .315, f"YOLO → mineral_aggregate (C={summary['yolo_confidence']:.3f})；高置信直通，未调用VLM。", fontsize=8.8, color=INK, transform=ax.transAxes)
    ax.text(.068, .281, "Scene C0 —CONTAINS→ 实例 —CANDIDATE_OF / CONFIRMED_AS→ 类别", fontsize=8.4, color=INK, transform=ax.transAxes)
    card(ax, .045, .075, .91, .13, "可追溯的事件与结局", fill=PURPLE, edge="#9B8AB6", title_size=10.5)
    ax.text(.068, .130, "DetectionEvent —DETECTED→ 实例；SceneTransitionEvent —UPDATES→ 实例", fontsize=8.7, color=INK, transform=ax.transAxes)
    ax.text(.068, .096, "C0 —NEXT_SCENE→ C1；RGB结局 removed；task_status completed；机器人执行次数 0", fontsize=8.3, color=INK, transform=ax.transAxes)
    save(fig, "fig7_e4_kg_evidence")


def figure_subgraph():
    expected = {"CONTAINS", "CANDIDATE_OF", "IN_SCENE", "DETECTED", "PROPOSED", "CONFIRMED_AS", "FROM_SCENE", "TO_SCENE", "UPDATES", "NEXT_SCENE"}
    actual = {edge["relation"] for edge in graph["edges"]}
    assert len(graph["edges"]) == 10 and actual == expected
    fig, ax = plt.subplots(figsize=(9.2, 5.8), dpi=160)
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    ax.text(.035, .965, "E4单目标实测子图：10条已保存的关系", color=NAVY, fontsize=12.5, weight="bold", va="top")
    ax.text(.035, .875, "为避免交叉线，两个面板重复绘出同一个 Scene C0 和 ObjectInstance；并未创建额外节点。", color=MUTED, fontsize=8.7)
    ax.plot([.5,.5],[.14,.83],color="#D8E2E6",lw=1.1,transform=ax.transAxes)

    def node(x,y,w,label,fill,edge):
        ax.add_patch(FancyBboxPatch((x-w/2,y-.036),w,.072,boxstyle="round,pad=0.006,rounding_size=.015",facecolor=fill,edgecolor=edge,lw=1,transform=ax.transAxes,zorder=3))
        ax.text(x,y,label,ha="center",va="center",fontsize=8.2,color=INK,weight="bold",transform=ax.transAxes,zorder=4)

    def relation(a,b,text_label,label_xy,rad=0):
        ax.add_patch(FancyArrowPatch(a,b,arrowstyle="-|>",mutation_scale=10,lw=1.2,color="#617D8B",connectionstyle=f"arc3,rad={rad}",transform=ax.transAxes,zorder=1))
        if text_label:
            ax.text(*label_xy,text_label,ha="center",va="center",fontsize=7.6,color=INK,bbox=dict(facecolor="white",edgecolor="none",pad=1.2),transform=ax.transAxes,zorder=2)

    ax.text(.045,.81,"A  检测与类别确认",color=NAVY,weight="bold",fontsize=10,transform=ax.transAxes)
    node(.13,.69,.16,"Scene C0",BLUE,"#7DA7BE")
    node(.37,.69,.19,"DetectionEvent",PURPLE,"#9B8AB6")
    node(.13,.43,.18,"ObjectInstance",BLUE,"#7DA7BE")
    node(.37,.43,.18,"mineral_aggregate",GREEN,"#7BA986")
    relation((.27,.69),(.21,.69),"IN_SCENE",(.25,.735))
    relation((.13,.65),(.13,.47),"CONTAINS",(.09,.56))
    relation((.33,.66),(.18,.47),"DETECTED",(.215,.60))
    relation((.37,.65),(.37,.47),"PROPOSED",(.415,.56))
    relation((.22,.45),(.28,.45),"",(.25,.495),-.24)
    relation((.22,.41),(.28,.41),"",(.25,.365),.24)
    ax.text(.25,.315,"实例→类别：CANDIDATE_OF / CONFIRMED_AS",ha="center",fontsize=7.6,color=INK,transform=ax.transAxes)

    ax.text(.545,.81,"B  人工移除后的场景转移",color=NAVY,weight="bold",fontsize=10,transform=ax.transAxes)
    node(.63,.69,.16,"Scene C0",BLUE,"#7DA7BE")
    node(.87,.69,.16,"Scene C1",BLUE,"#7DA7BE")
    node(.63,.43,.19,"SceneTransitionEvent",PURPLE,"#9B8AB6")
    node(.87,.43,.18,"ObjectInstance",BLUE,"#7DA7BE")
    relation((.71,.69),(.79,.69),"NEXT_SCENE",(.75,.735))
    relation((.63,.47),(.63,.65),"FROM_SCENE",(.585,.56))
    relation((.69,.46),(.82,.66),"TO_SCENE",(.785,.57))
    relation((.73,.43),(.78,.43),"UPDATES",(.75,.36))
    ax.text(.045,.18,"对象状态：accepted / completed；处理边界：human_confirmation_required；VLM未调用；机器人尝试 0 次。",color=INK,fontsize=8.6,transform=ax.transAxes)
    ax.text(.045,.125,"来源：已保存的E4 graph_snapshot.json；C0/C1目标对应由人工目检，RGB证据不证明机器人抓取。",color=MUTED,fontsize=8.1,transform=ax.transAxes)
    save(fig,"supp_fig_s1_e4_kg_subgraph")


if __name__ == "__main__":
    figure_schema()
    figure_priors()
    figure_case()
    figure_subgraph()
    print(OUT)
