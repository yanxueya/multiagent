"""Build the standalone KG Atlas from the archived E4 view and pinned E4 snapshot.

Usage: python scripts/graph/polish_e4_layered_view.py SOURCE.html OUTPUT.html \\
  --current-snapshot CURRENT.json
SOURCE must be the archived 11-class HTML, not an already polished output.
The current view is pinned to one measured E4 target; do not silently swap cases.
"""

from __future__ import annotations

import argparse
from collections import Counter
from html import escape
import json
from pathlib import Path
import re


STYLE = r"""
  :root { color-scheme: dark; --ink:#eaf3ff; --muted:#a5b5ce; --line:rgba(153,191,242,.2); --surface:rgba(15,25,46,.91); --cyan:#6bd8e4; --blue:#74aaff; }
  html,body { background:#081321; font-family:"Microsoft YaHei","Segoe UI",sans-serif; }
  #app { background:radial-gradient(circle at 48% 35%,#173051 0%,#0a1729 58%,#081321 100%); }
  #title { left:22px; top:16px; transform:none; padding:0; border:0; background:none; font-size:19px; letter-spacing:.02em; text-shadow:none; color:#f4f8ff; }
  #title small { display:block; margin-top:5px; color:var(--muted); font-size:11px; font-weight:400; letter-spacing:.08em; }
  #archive-badge { position:absolute;top:18px;right:22px;z-index:12;padding:7px 12px;border:1px solid rgba(238,191,108,.45);border-radius:999px;background:rgba(53,36,20,.83);color:#f7d8a3;font-size:11px;letter-spacing:.03em; }
  #panel,#legend,#inspector { border:1px solid var(--line);background:var(--surface);backdrop-filter:blur(16px);box-shadow:0 20px 50px rgba(0,0,0,.28);border-radius:14px; }
  #panel { left:18px;right:auto;top:86px;width:278px;padding:16px;max-height:calc(100vh - 176px);overflow:auto; }
  #panel h3,#legend h3,#inspector h3 { color:#eaf3ff;font-size:13px;letter-spacing:.08em;border-bottom:1px solid var(--line);padding-bottom:9px;margin:0 0 12px; }
  #panel h3 small { color:var(--cyan);font-size:10px;font-weight:500;margin-left:8px; }
  #panel .row { margin:9px 0;gap:9px; }
  #panel label { font-size:12px;color:#d6e3f3; }
  #panel input[type=checkbox] { width:16px;height:16px;accent-color:#6bd8e4; }
  #panel select,#panel input[type=search] { width:100%;padding:9px 10px;background:#101e34;border:1px solid rgba(149,183,226,.27);border-radius:8px;color:#eaf3ff;font-size:12px;outline:none; }
  #panel select:focus,#panel input[type=search]:focus { border-color:#6bd8e4;box-shadow:0 0 0 2px rgba(107,216,228,.12); }
  #panel button { background:#1a3656;border:1px solid rgba(117,176,239,.4);border-radius:8px;color:#eaf3ff;font-size:12px;min-height:34px; }
  #panel button:hover { background:#26507e; }
  #panel .primary-btn { background:linear-gradient(125deg,#297da1,#3562b2);border-color:#72c3e7; }
  .control-caption { display:block;margin:15px 0 7px;color:#8fa7c5;font-size:10px;font-weight:700;letter-spacing:.12em;text-transform:uppercase; }
  .control-note { margin:8px 0 0;color:#a5b5ce;font-size:11px;line-height:1.5; }
  .panel-actions { display:grid;grid-template-columns:1fr 1fr;gap:8px; }
  .panel-actions button { margin:0!important; }
  #timeline { width:100%;margin:8px 0 2px;accent-color:#6bd8e4; }
  #timeline-label { display:flex;justify-content:space-between;color:#a5b5ce;font-size:10px; }
  #stats { border-top:1px solid var(--line);margin-top:14px;padding-top:10px;color:#b3c5db;line-height:1.7; }
  #stats b { color:#91deeb; }
  #legend { right:18px;left:auto;bottom:18px;padding:13px 15px;width:248px;max-height:230px;overflow:auto; }
  #legend h3 { margin-bottom:7px; }
  #legend .lg-item { color:#b6c6dc;font-size:11px;margin:5px 0; }
  #legend .sw { width:11px;height:11px;flex:none;border-radius:50%;box-shadow:none; }
  #inspector { position:absolute;top:86px;right:18px;z-index:11;width:272px;padding:15px;max-height:calc(100vh - 340px);overflow:auto; }
  #inspector .empty { color:#9caec7;font-size:12px;line-height:1.7; }
  #inspector .node-title { color:#f4f8ff;font-size:14px;font-weight:700;word-break:break-word;line-height:1.5; }
  #inspector .node-kind { display:inline-block;color:#82d9e4;font-size:10px;margin:7px 0;letter-spacing:.06em; }
  #inspector dl { margin:7px 0 0; }
  #inspector dl div { display:flex;justify-content:space-between;gap:10px;padding:6px 0;border-top:1px solid rgba(153,191,242,.1);font-size:11px; }
  #inspector dt { flex:none;color:#8fa7c5; }
  #inspector dd { margin:0;color:#e1ebf8;text-align:right;word-break:break-word; }
  #inspector .relation-list { list-style:none;padding:0;margin:8px 0 0; }
  #inspector .relation-list li { border-top:1px solid rgba(153,191,242,.1);padding:6px 0;color:#b8c9dd;font-size:10px;word-break:break-word; }
  #inspector .relation-list strong { color:#8bcfe8; }
  #inspector .hint { color:#93a9c5; }
  #bottom-help { position:absolute;bottom:18px;left:18px;z-index:9;width:278px;padding:9px 12px;border:1px solid var(--line);border-radius:10px;background:rgba(15,25,46,.82);color:#a6bad3;font-size:10px;line-height:1.5; }
  #tooltip { border:1px solid rgba(112,190,225,.6);background:rgba(10,24,43,.97);border-radius:9px;box-shadow:0 14px 34px rgba(0,0,0,.35); }
  #tooltip .tt-type { background:#275e86; }
  #tooltip b { color:#f0f6ff; }
  @media (max-width:900px) { #panel{width:230px;} #inspector{width:220px;} #legend{width:220px;} #bottom-help{width:230px;} }
  @media (max-width:650px) { #title{font-size:14px;max-width:62%;}#archive-badge{font-size:9px;max-width:34%;white-space:normal;}#panel{top:70px;width:188px;padding:10px;}#inspector{top:70px;width:170px;padding:10px;max-height:36vh;}#legend{width:170px;max-height:24vh;}#bottom-help{width:188px;} }
"""

RESEARCH_STYLE = r"""
  #view-tabs {position:absolute;top:66px;left:50%;transform:translateX(-50%);z-index:30;display:flex;gap:5px;padding:5px;border:1px solid var(--line);border-radius:12px;background:rgba(10,22,39,.94);box-shadow:0 12px 34px rgba(0,0,0,.22)}
  #view-tabs button {border:0;border-radius:8px;background:transparent;color:#a9bfd7;padding:8px 16px;white-space:nowrap;font-size:12px;cursor:pointer}
  #view-tabs button.active {background:#204768;color:#fff;box-shadow:inset 0 0 0 1px rgba(137,202,237,.35)}
  #view-tabs button:hover {color:#fff}
  #panel,#inspector {top:120px;max-height:calc(100vh - 200px)}
  #research-view {display:none;position:absolute;inset:113px 16px 16px;z-index:20;overflow:auto;padding:22px 26px;border:1px solid var(--line);border-radius:16px;background:linear-gradient(155deg,rgba(13,28,49,.97),rgba(8,20,36,.98));box-shadow:0 20px 56px rgba(0,0,0,.3)}
  body.content-mode #research-view {display:block}
  body.content-mode #panel,body.content-mode #inspector,body.content-mode #legend,body.content-mode #bottom-help,body.content-mode #tooltip {display:none!important}
  .rv-wrap {max-width:1280px;margin:0 auto}
  .rv-header {display:flex;align-items:flex-start;justify-content:space-between;gap:18px;margin:0 0 22px}
  .rv-header h2 {font-size:24px;line-height:1.3;margin:0 0 8px;color:#f2f7ff}
  .rv-header p {font-size:12px;line-height:1.7;color:#a8bfd7;margin:0;max-width:780px}
  .rv-kicker {color:#68d2dc;letter-spacing:.16em;font-size:10px;font-weight:700;margin-bottom:7px}
  .rv-badge {display:inline-flex;align-items:center;gap:6px;border:1px solid rgba(108,206,219,.32);border-radius:999px;background:rgba(25,74,88,.35);color:#c5eef0;padding:7px 11px;font-size:10px;white-space:nowrap}
  .rv-grid {display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}
  .rv-grid.two {grid-template-columns:repeat(2,minmax(0,1fr))}
  .rv-grid.three {grid-template-columns:repeat(3,minmax(0,1fr))}
  .rv-card,.rv-stage,.rv-evidence,.rv-section {border:1px solid rgba(139,184,227,.18);border-radius:13px;background:rgba(22,42,66,.68)}
  .rv-card {padding:15px;min-height:124px}
  .rv-card h4 {margin:0 0 8px;font-size:14px;color:#f2f7ff}
  .rv-card p {margin:0;color:#b4c7da;font-size:11px;line-height:1.65}
  .rv-card code {display:block;color:#7fd5e5;font-size:10px;margin-bottom:7px;word-break:break-all}
  .rv-card .rv-state {margin-top:12px}
  .rv-state {display:inline-block;border-radius:999px;padding:3px 8px;font-size:10px;color:#eccb98;background:rgba(101,69,27,.35);border:1px solid rgba(227,174,95,.2)}
  .rv-state.actual {color:#9de8cc;background:rgba(26,97,73,.31);border-color:rgba(90,202,151,.28)}
  .rv-state.schema {color:#b4caed;background:rgba(57,86,136,.26);border-color:rgba(117,154,215,.24)}
  .rv-section {padding:17px;margin-top:16px}
  .rv-section h3 {color:#e8f2ff;font-size:15px;margin:0 0 12px}
  .rv-subtle {color:#98adc6;font-size:11px;line-height:1.65;margin:0 0 12px}
  .rv-flow {display:flex;gap:8px;align-items:stretch;overflow-x:auto;padding:2px 0 5px}
  .rv-stage {flex:1 0 150px;min-width:150px;padding:13px}
  .rv-stage b {display:block;color:#e6f4ff;font-size:12px;margin-bottom:7px}
  .rv-stage span {font-size:10px;color:#adc5db;line-height:1.6}
  .rv-arrow {align-self:center;color:#78cddc;font-size:19px;flex:none}
  .rv-chip-list {display:flex;flex-wrap:wrap;gap:7px}
  .rv-chip {border:1px solid rgba(120,188,224,.27);border-radius:999px;background:#142f4b;color:#c9dfef;padding:7px 10px;font-size:11px}
  .rv-photos {display:grid;grid-template-columns:1fr 1fr;gap:12px}
  .rv-photo {margin:0;border:1px solid rgba(139,184,227,.17);border-radius:10px;overflow:hidden;background:#102238}
  .rv-photo img {display:block;width:100%;height:250px;object-fit:contain;background:#0b1625}
  .rv-photo figcaption {font-size:11px;color:#c5d7e6;padding:9px 12px}
  .rv-table {width:100%;border-collapse:collapse;font-size:11px}
  .rv-table th {color:#85cfe0;text-align:left;font-weight:600;border-bottom:1px solid rgba(139,184,227,.25);padding:11px 9px}
  .rv-table td {color:#cfdeee;border-bottom:1px solid rgba(139,184,227,.1);padding:10px 9px}
  .rv-table tr:hover td {background:rgba(52,101,143,.13)}
  .rv-table-wrap {overflow-x:auto}
  .rv-event {border:1px solid rgba(139,184,227,.18);border-radius:12px;padding:13px 15px;background:rgba(22,42,66,.55)}
  .rv-event summary {cursor:pointer;display:flex;align-items:center;gap:9px;list-style:none}
  .rv-event summary::-webkit-details-marker {display:none}
  .rv-event strong {color:#e8f4ff;font-size:12px}
  .rv-event .rv-count {margin-left:auto;color:#9fc5de;font-size:10px}
  .rv-event p,.rv-event li {color:#b7cade;font-size:11px;line-height:1.65}
  .rv-event ul {padding-left:18px;margin:6px 0}
  .rv-note {border-left:3px solid #63bfd0;padding:10px 12px;background:rgba(38,98,120,.16);border-radius:0 9px 9px 0;color:#c2d8e8;font-size:11px;line-height:1.7}
  @media(max-width:1000px){.rv-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.rv-grid.three{grid-template-columns:repeat(2,minmax(0,1fr))}}
  @media(max-width:650px){#view-tabs{top:66px;width:calc(100% - 20px);justify-content:space-around}#view-tabs button{padding:8px 6px;font-size:10px}#research-view{inset:114px 8px 8px;padding:15px}.rv-grid,.rv-grid.two,.rv-grid.three,.rv-photos{grid-template-columns:1fr}.rv-header{display:block}.rv-badge{margin-top:10px}}
"""

OLD_PANEL = '''<div id="panel">
  <h3>控制面板</h3>
  <div class="row"><input type="checkbox" id="lyr-long" checked><label for="lyr-long">长期知识层 (Y=0)</label></div>
  <div class="row"><input type="checkbox" id="lyr-short" checked><label for="lyr-short">短期记忆层 (Y=60)</label></div>
  <div class="row"><input type="checkbox" id="lyr-event" checked><label for="lyr-event">事件日志层 (Y=120)</label></div>
  <button id="play-btn">▶ 播放时间轴动画</button>
  <div class="row" style="margin-top:8px;"><label for="scene-sel" style="margin:0;">跳转场景:</label></div>
  <select id="scene-sel"><option value="-1">-- 选择场景 --</option></select>
  <div id="stats"></div>
  <div class="hint">左键拖拽旋转 · 滚轮缩放 · 右键拖拽平移 · 悬停查看 · 点击高亮</div>
</div>'''

NEW_PANEL = '''<div id="panel">
  <h3>图谱探索 <small>EXPLORER</small></h3>
  <span class="control-caption">数据版本</span>
  <select id="dataset-sel" aria-label="选择图谱快照"><option value="current">当前 E4 目标投影 · 10 类</option><option value="historical">历史 E4 演示 · 11 类</option></select>
  <span class="control-caption">语义层</span>
  <div class="row"><input type="checkbox" id="lyr-long" checked><label for="lyr-long">长期知识 · 类别先验</label></div>
  <div class="row"><input type="checkbox" id="lyr-short" checked><label for="lyr-short">短期记忆 · 场景与实例</label></div>
  <div class="row"><input type="checkbox" id="lyr-event" checked><label for="lyr-event">事件日志 · 观测与变化</label></div>
  <span class="control-caption">场景聚焦</span>
  <select id="scene-sel" aria-label="选择场景"><option value="-1">全部场景</option></select>
  <p class="control-note">聚焦单组场景可看清节点关系；选择全部场景可查看总体分布。</p>
  <span class="control-caption">节点查找</span>
  <input id="node-search" type="search" placeholder="类别 / 实例 ID / 事件" aria-label="查找节点">
  <span class="control-caption">时间轴</span>
  <input id="timeline" type="range" min="0" max="3" value="3" aria-label="时间轴揭示步骤">
  <div id="timeline-label"><span>长期知识</span><span>动作前 → 事件 → 动作后</span></div>
  <div class="panel-actions"><button class="primary-btn" id="play-btn">▶ 播放</button><button id="reset-btn">重置视角</button></div>
  <div id="stats"></div>
</div>'''


def replace_once(source: str, old: str, new: str) -> str:
    count = source.count(old)
    if count != 1:
        raise ValueError(f"Expected one matching insertion site, found {count}: {old[:80]!r}")
    return source.replace(old, new, 1)


def current_graph(snapshot: dict) -> dict:
    case = snapshot.get("ui_case", {})
    if (case.get("case_id") != "comparison_scene_001_20260717_003218"
            or case.get("physical_robot_attempt") is not False
            or len(snapshot.get("scenes", {})) != 2
            or len(snapshot.get("instances", {})) != 1):
        raise ValueError("Current snapshot is not the pinned measured E4 target case")
    categories = snapshot["categories"]
    scenes = snapshot["scenes"]
    instances = snapshot["instances"]
    events = snapshot["events"]
    raw_edges = snapshot["edges"]
    scene_ids = list(scenes)
    group_id = "measured_e4_scene"
    nodes = []
    for name, category in categories.items():
        nodes.append({"id": f"cat:{name}", "label": name, "type": "category", "layer": "longTerm",
                      "risk": category.get("risk_level"), "fragility": category.get("fragility"),
                      "graspability": category.get("graspability_prior"),
                      "handling_policy": category.get("default_handling_policy")})
    for index, scene_id in enumerate(scene_ids):
        nodes.append({"id": scene_id, "label": scene_id, "type": "scene", "layer": "shortTerm",
                      "scene_id": group_id, "frame": "before" if index == 0 else "after",
                      "captured_at": scenes[scene_id].get("captured_at")})
    for instance_id, instance in instances.items():
        nodes.append({"id": instance_id, "label": instance_id, "type": "instance", "layer": "shortTerm",
                      "scene_id": group_id, "status": instance.get("recognition_status"),
                      "confidence": instance.get("yolo_confidence"),
                      "vlm": instance.get("vlm_consistency"),
                      "task_status": instance.get("task_status")})
    for event in events:
        event_type = event.get("event_type")
        is_detection = event_type == "DetectionEvent"
        nodes.append({"id": event["event_id"], "label": "检测" if is_detection else "场景转移",
                      "type": "detection_event" if is_detection else "frame_transition",
                      "layer": "eventLog", "scene_id": group_id,
                      "event_type": event_type, "event_time": event.get("event_time"),
                      "event_source": event.get("event_source"),
                      "observed_outcome": event.get("observed_outcome")})
    edges = []
    for edge in raw_edges:
        source = edge["source_id"]
        target = edge["target_id"]
        if source in categories:
            source = f"cat:{source}"
        if target in categories:
            target = f"cat:{target}"
        edges.append({"source": source, "target": target, "relation": edge["relation"]})
    ids = {node["id"] for node in nodes}
    if any(edge["source"] not in ids or edge["target"] not in ids for edge in edges):
        raise ValueError("Current snapshot contains unresolved graph edges")
    return {"nodes": nodes, "edges": edges, "scene_count": 1, "scene_list": [group_id]}


def research_views(snapshot: dict) -> str:
    """Show the complete schema separately from the small set of recorded E4 events."""
    event_defs = snapshot["schema"]["event_definitions"]
    counts = Counter(event["event_type"] for event in snapshot["events"])
    categories = snapshot["categories"]
    case = snapshot["ui_case"]
    plan_actions = event_defs["PlanningEvent"]["attribute_enums"]["planned_action"]
    human_actions = event_defs["HumanReviewEvent"]["attribute_enums"]["review_action"]
    evolution_actions = event_defs["KnowledgeEvolutionEvent"]["attribute_enums"]["evolution_action"]
    plan_explain = {
        "robot_grasp": "目标通过类别、策略、深度、遮挡和尝试次数门控后，规划唯一一个抓取动作。",
        "request_human_review": "当前目标需要人工判断时，暂停自动执行并提交复核。",
        "rescan": "场景缺失或已过期时重新采集，使用新 Scene 继续决策。",
        "no_action": "没有满足全部执行条件的目标时，不下发机器人命令。",
    }
    human_explain = {
        "confirm_existing": "确认已有类别并建立 CONFIRMED_AS 关系",
        "mark_unknown": "标为 unknown 并禁止机器人直接处理",
        "approve_robot": "只批准动作权限，不改变类别",
        "forbid_robot": "禁止机器人动作，不改变类别",
        "discard_detection": "移出当前规划候选，保留误检审计记录",
    }
    plan_cards = "".join(
        f'<article class="rv-card"><code>{escape(name)}</code><h4>{escape({"robot_grasp":"机器人抓取","request_human_review":"请求人工复核","rescan":"重新观测","no_action":"不执行动作"}[name])}</h4>'
        f'<p>{escape(plan_explain[name])}</p><span class="rv-state schema">规划动作定义</span></article>'
        for name in plan_actions
    )
    human_chips = "".join(f'<span class="rv-chip" title="{escape(human_explain[name])}">{escape(name)} · {escape(human_explain[name])}</span>' for name in human_actions)
    evolution_chips = "".join(f'<span class="rv-chip">{escape(name)}</span>' for name in evolution_actions)
    category_rows = "".join(
        f'<tr><td><strong>{escape(name)}</strong></td><td>{escape(category["risk_level"])}</td><td>{escape(category["fragility"])}</td>'
        f'<td>{escape(category["graspability_prior"])}</td><td>{escape(category["default_handling_policy"])}</td></tr>'
        for name, category in categories.items()
    )
    event_cards = "".join(
        f'<details class="rv-event"><summary><strong>{escape(name)}</strong>'
        f'<span class="rv-state {"actual" if counts[name] else "schema"}">{"本例已记录" if counts[name] else "仅接口定义"}</span>'
        f'<span class="rv-count">本例 {counts[name]} 条</span></summary>'
        f'<p>{escape(definition["trigger"])}</p>'
        f'<div class="rv-grid two"><div><span class="control-caption">前置条件</span><ul>{"".join(f"<li>{escape(x)}</li>" for x in definition["preconditions"])}</ul></div>'
        f'<div><span class="control-caption">图谱更新</span><ul>{"".join(f"<li>{escape(x)}</li>" for x in definition["effects"])}</ul></div></div>'
        f'<p><strong>关系：</strong>{escape("；".join(definition["relations"]))}</p></details>'
        for name, definition in event_defs.items()
    )
    measured_conf = next(iter(snapshot["instances"].values()))["yolo_confidence"]
    actual_text = (f'YOLO 置信度 {measured_conf:.3f}，按高置信路径直接接受；'
                   '本例没有 VLMReviewEvent、PlanningEvent 或 ExecutionEvent。'
                   '人工拿走一个已对应目标后，SceneTransitionEvent 记录 removed。')
    return f'''<nav id="view-tabs" aria-label="知识图谱工作台视图">
  <button type="button" data-view="graph" class="active">三层图谱</button>
  <button type="button" data-view="action">动作与反馈</button>
  <button type="button" data-view="category">类别知识</button>
  <button type="button" data-view="events">事件目录</button>
</nav>
<main id="research-view" aria-live="polite">
  <div class="rv-wrap" data-panel="action">
    <header class="rv-header"><div><div class="rv-kicker">DECISION → ACTION → FEEDBACK</div><h2>动作与反馈：从候选目标到场景更新</h2>
      <p>“动作”是图谱事件层记录的状态迁移与多智能体决策路径，不是第四个持久化图谱层。以下把系统允许的动作、执行门槛和当前 E4 实证分开显示。</p></div>
      <span class="rv-badge">4 种规划动作 · 5 种人工决定 · 3 种反馈结果</span></header>
    <div class="rv-note"><strong>当前已验证：</strong>{escape(actual_text)} 本例仅 RGB，未进行真机抓取，不能用 completed 代表机器人抓取成功。</div>
    <section class="rv-section"><h3>系统完整处理路径</h3><div class="rv-flow">
      <div class="rv-stage"><b>① 感知</b><span>YOLO 候选与掩膜；必要时选择性 VLM 确认。</span></div><span class="rv-arrow">→</span>
      <div class="rv-stage"><b>② 知识状态</b><span>类别先验、实例状态、风险和处理策略。</span></div><span class="rv-arrow">→</span>
      <div class="rv-stage"><b>③ 单步规划</b><span>硬约束筛选；每次只选择一个动作。</span></div><span class="rv-arrow">→</span>
      <div class="rv-stage"><b>④ 执行门控</b><span>人工权限、深度和运动规划通过后才允许真机尝试。</span></div><span class="rv-arrow">→</span>
      <div class="rv-stage"><b>⑤ 重新观测</b><span>新 Scene 与前一 Scene 建立转移关系。</span></div><span class="rv-arrow">→</span>
      <div class="rv-stage"><b>⑥ 结果回写</b><span>removed / still_present / uncertain，事件追加留痕。</span></div>
    </div></section>
    <section class="rv-section"><h3>PlanningEvent 可选择的全部动作</h3><p class="rv-subtle">四种结果互斥，系统每轮只输出其中一种；以下是接口能力，当前 E4 案例没有产生 PlanningEvent。</p><div class="rv-grid">{plan_cards}</div></section>
    <div class="rv-grid two"><section class="rv-section"><h3>人工复核可执行的 5 种决定</h3><p class="rv-subtle">HumanReviewEvent 会留下决定和理由；类别确认与机器人操作权限是两件事。</p><div class="rv-chip-list">{human_chips}</div></section>
      <section class="rv-section"><h3>未知样本知识演化的 5 种动作</h3><p class="rv-subtle">只有 promote_new_category 经人工、样本、训练和独立验证门控后才能新增长期类别；本例未发生。</p><div class="rv-chip-list">{evolution_chips}</div></section></div>
    <section class="rv-section"><h3>执行与动作后判定</h3><div class="rv-grid three">
      <article class="rv-card"><h4>执行尝试</h4><p>机器人动作须有唯一 action_id，且 physical_attempt_started=true 才写 ExecutionEvent 并增加 attempt_count。MoveIt 规划失败不算物理尝试。</p><span class="rv-state schema">接口已定义 · 本例未发生</span></article>
      <article class="rv-card"><h4>控制器返回</h4><p>success / failure 只说明控制器结果。即使 success，目标仍保持 processing，必须等待新图像确认是否移除。</p><span class="rv-state schema">接口已定义 · 本例未发生</span></article>
      <article class="rv-card"><h4>视觉反馈</h4><p>removed → completed；机器人动作后 still_present → failed；uncertain → 保持 processing 并复核。人工移除不增加抓取次数。</p><span class="rv-state actual">本例记录 manual_removal → removed</span></article>
    </div></section>
    <section class="rv-section"><h3>本例前后图像证据</h3><p class="rv-subtle">场景 {escape(case["case_id"])}；仅一个人工对应目标，不代表全场景身份跟踪。</p>
      <div class="rv-photos"><figure class="rv-photo"><img src="kg_e4_before.jpg" alt="E4 人工移除前场景"><figcaption>动作前 Scene · 目标仍在画面中</figcaption></figure>
      <figure class="rv-photo"><img src="kg_e4_after.jpg" alt="E4 人工移除后场景"><figcaption>动作后 Scene · 人工移除后记录变化</figcaption></figure></div>
    </section>
  </div>
  <div class="rv-wrap" data-panel="category" hidden>
    <header class="rv-header"><div><div class="rv-kicker">LONG-TERM KNOWLEDGE</div><h2>10 类长期知识</h2>
      <p>这里展示长期类别种子的风险、易碎性、抓取先验与默认处理策略。它们为后续动作资格判断提供知识，不把规划期的动态优先级固化为类别属性。</p></div><span class="rv-badge">10 个 WasteCategory · unknown 为短期状态</span></header>
    <div class="rv-note">mineral_aggregate 合并历史 concrete 与 brick。表中抓取先验是人工定义的长期种子，不等于真实抓取成功率。旧视觉属性原型不参与当前 Top-1 VLM 确认路径。</div>
    <section class="rv-section rv-table-wrap"><table class="rv-table"><thead><tr><th>视觉类别</th><th>风险</th><th>易碎性</th><th>抓取先验</th><th>默认处理策略</th></tr></thead><tbody>{category_rows}</tbody></table></section>
  </div>
  <div class="rv-wrap" data-panel="events" hidden>
    <header class="rv-header"><div><div class="rv-kicker">EVENT-SOURCED KNOWLEDGE</div><h2>八类事件目录与实际记录</h2>
      <p>事件目录是系统支持的类型定义；只有流程真正发生，才写入事件实例。展开每类可检查触发条件、关系与状态变化。</p></div><span class="rv-badge">8 类定义 · 本例 {len(snapshot['events'])} 条实际事件</span></header>
    <div class="rv-note">本例只有 DetectionEvent 与 SceneTransitionEvent。没有因展示需要而补造 VLM、深度、规划、机器人执行或知识演化事件。</div>
    <div class="rv-grid two" style="margin-top:16px">{event_cards}</div>
  </div>
</main>'''


def build(source: str, snapshot: dict) -> str:
    if "KG ATLAS · 建筑废弃物知识图谱" in source:
        raise ValueError("Source is already polished; use the archived original")
    source = replace_once(source, "</style>", STYLE + RESEARCH_STYLE + "\n</style>")
    source = replace_once(source, '<div id="title">建筑垃圾动态知识图谱 - 3D分层时序可视化</div>',
        '<div id="title">KG ATLAS · 建筑废弃物知识图谱<small>三层语义结构 / 动态场景 / 事件溯源</small></div>\n'
        '<div id="archive-badge">当前 E4 目标投影 · 10 类</div>')
    source = replace_once(source, OLD_PANEL, NEW_PANEL)
    source = replace_once(source, '<div id="tooltip"></div>',
        '<aside id="inspector" aria-live="polite"><h3>节点详情</h3><div class="empty">点击图中的节点，查看属性和关联关系。</div></aside>\n'
        '<div id="bottom-help">左键旋转 · 右键平移 · 滚轮缩放 · Shift+拖动节点<br><span id="data-note">实测 E4 目标投影；仅 RGB，未验证机械臂执行。</span></div>\n'
        '<div id="tooltip"></div>\n' + research_views(snapshot))
    match = re.search(r"const GRAPH_DATA = (\{.*?\});\s*(?=/\* ===================== 颜色方案)", source, re.DOTALL)
    if not match:
        raise ValueError("Embedded historical GRAPH_DATA not found")
    historical = json.loads(match.group(1))
    current = current_graph(snapshot)
    datasets_js = ("const HISTORICAL_GRAPH_DATA = " + json.dumps(historical, ensure_ascii=False, separators=(",", ":")) + ";\n"
                   "const CURRENT_GRAPH_DATA = " + json.dumps(current, ensure_ascii=False, separators=(",", ":")) + ";\n"
                   "const datasetMode = new URLSearchParams(location.search).get('dataset') === 'historical' ? 'historical' : 'current';\n"
                   "const GRAPH_DATA = datasetMode === 'historical' ? HISTORICAL_GRAPH_DATA : CURRENT_GRAPH_DATA;\n\n")
    source = source[:match.start()] + datasets_js + source[match.end():]
    source = replace_once(source, "const X_OFFSET = -700; // 居中时间轴", "const X_OFFSET = -700; // 居中时间轴\nlet activeSceneId = sceneList[0] || null;")
    source = replace_once(source, "let dragging = false, dragBtn = -1, lastX = 0, lastY = 0;",
        "let dragging = false, dragBtn = -1, lastX = 0, lastY = 0;\nlet nodeDrag = null;")
    source = replace_once(source, "dom.addEventListener('mousedown', (e) => { dragging = true; dragBtn = e.button; lastX = e.clientX; lastY = e.clientY; });",
        "dom.addEventListener('mousedown', (e) => {\n  if (e.button === 0 && e.shiftKey) {\n    const ndc = new THREE.Vector2(e.clientX / window.innerWidth * 2 - 1, -(e.clientY / window.innerHeight * 2 - 1));\n    const ray = new THREE.Raycaster();\n    ray.setFromCamera(ndc, camera);\n    const hit = ray.intersectObjects(nodeMeshes, false).find(h => h.object.userData.node?._visible);\n    if (hit) { nodeDrag = hit.object.userData.node; dom.style.cursor = 'grabbing'; e.preventDefault(); return; }\n  }\n  dragging = true; dragBtn = e.button; lastX = e.clientX; lastY = e.clientY;\n});")
    source = replace_once(source, "window.addEventListener('mouseup', () => { dragging = false; dragBtn = -1; });",
        "window.addEventListener('mouseup', () => { dragging = false; dragBtn = -1; nodeDrag = null; dom.style.cursor = ''; });")
    source = replace_once(source, "if (!dragging) return;\n  const dx", "if (nodeDrag) {\n    const ndc = new THREE.Vector2(e.clientX / window.innerWidth * 2 - 1, -(e.clientY / window.innerHeight * 2 - 1));\n    const ray = new THREE.Raycaster();\n    ray.setFromCamera(ndc, camera);\n    const point = new THREE.Vector3();\n    if (ray.ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 1, 0), -nodeDrag._pos.y), point)) {\n      nodeDrag._pos.x = point.x; nodeDrag._pos.z = point.z;\n      nodeDrag._mesh.position.copy(nodeDrag._pos);\n      if (nodeDrag._label) nodeDrag._label.position.set(point.x, point.y + nodeRadius(nodeDrag) + 3, point.z);\n      rebuildEdges();\n      if (selectedNode === nodeDrag) selectNode(nodeDrag);\n    }\n    return;\n  }\n  if (!dragging) return;\n  const dx")
    source = replace_once(source, "c._pos = new THREE.Vector3(40 * Math.cos(ang), 0, 40 * Math.sin(ang));",
        "c._pos = new THREE.Vector3(sceneBaseX(activeSceneId) - 84 + 34 * Math.cos(ang), 0, 34 * Math.sin(ang));")
    source = replace_once(source, "const mat = new THREE.MeshPhongMaterial({", "const mat = new THREE.MeshPhongMaterial({")
    source = replace_once(source, "const sp = makeTextSprite(n.label, n.type === 'category' ? '#bcd6ff' : '#ffffff', n.type === 'category' ? 1 : 0.8);",
        "const sceneNumber = (sceneIdx[n.scene_id] ?? 0) + 1;\n    const shortLabel = n.type === 'scene' ? `${n.frame === 'before' ? '动作前' : '动作后'} · ${String(sceneNumber).padStart(2, '0')}` : n.label;\n    const sp = makeTextSprite(shortLabel, n.type === 'category' ? '#cfe7ff' : '#ffffff', n.type === 'category' ? 1 : 0.9);")
    source = replace_once(source, "sp.scale.set(22 * scale, 5.5 * scale, 1);", "sp.scale.set(28 * scale, 7 * scale, 1);")
    source = replace_once(source, "if (e.revealStep > currentReveal) return false;",
        "if (e.revealStep > currentReveal) return false;\n  if (activeSceneId && ((nodeMap[e.source]?.scene_id && nodeMap[e.source].scene_id !== activeSceneId) || (nodeMap[e.target]?.scene_id && nodeMap[e.target].scene_id !== activeSceneId))) return false;")
    source = replace_once(source, "n._visible = (n.revealStep <= step) && layerVisible[n.layer];",
        "n._visible = (n.revealStep <= step) && layerVisible[n.layer] && (!activeSceneId || n.type === 'category' || n.scene_id === activeSceneId);")
    source = replace_once(source, "n._visible = (n.revealStep <= currentReveal) && layerVisible[n.layer];",
        "n._visible = (n.revealStep <= currentReveal) && layerVisible[n.layer] && (!activeSceneId || n.type === 'category' || n.scene_id === activeSceneId);")
    source = replace_once(source, "if (!n) return;\n  selectedNode = n;",
        "if (!n) { updateInspector(null); return; }\n  selectedNode = n;\n  updateInspector(n);")
    source = replace_once(source, "selectedNode = null;\n  highlightEdgeMesh.visible = false;",
        "selectedNode = null;\n  highlightEdgeMesh.visible = false;\n  updateInspector(null);")
    source = replace_once(source, "const statsDiv = document.getElementById('stats');", "const statsDiv = document.getElementById('stats');\nconst timeline = document.getElementById('timeline');\nconst inspector = document.getElementById('inspector');")
    source = replace_once(source, "sceneSel.appendChild(opt);\n});", "sceneSel.appendChild(opt);\n});\nsceneSel.value = '0';")
    source = replace_once(source, "if (isNaN(i)) return;\n  ctrl.desiredTarget.set(sceneMidX(sceneList[i]), 60, 0);\n  ctrl.desiredRadius = 380;",
        "if (isNaN(i)) return;\n  activeSceneId = i < 0 ? null : sceneList[i];\n  positionCategories();\n  clearHighlight();\n  applyReveal(currentReveal);\n  ctrl.desiredTarget.set(activeSceneId ? sceneMidX(activeSceneId) - 25 : 0, 58, 0);\n  ctrl.desiredRadius = activeSceneId ? 240 : 1000;\n  updateStats();")
    source = replace_once(source, "s += `<b>已揭示:</b> ${currentReveal}/${MAX_STEP}`;",
        "s += `<b>当前视图:</b> ${activeSceneId ? '场景 ' + String(sceneIdx[activeSceneId] + 1).padStart(2, '0') : '全部场景'}<br>`;\n  s += `<b>时间进度:</b> ${currentReveal}/${MAX_STEP}`;")
    source = replace_once(source, "currentReveal = step;\n  nodes.forEach", "currentReveal = step;\n  const slider = document.getElementById('timeline');\n  if (slider) slider.value = String(step);\n  nodes.forEach")
    source = replace_once(source, "playTimer.textContent = '▶ 播放时间轴动画';", "playBtn.textContent = '▶ 播放';")
    source = replace_once(source, "applyReveal(0);\n  let step = 0;", "const firstStep = activeSceneId ? sceneIdx[activeSceneId] * 3 : 0;\n  const endStep = activeSceneId ? firstStep + 3 : MAX_STEP;\n  applyReveal(firstStep);\n  let step = firstStep;")
    source = replace_once(source, "if (step > MAX_STEP) { pausePlay(); applyReveal(MAX_STEP); return; }", "if (step > endStep) { pausePlay(); applyReveal(endStep); updateStats(); return; }")
    source = replace_once(source, "ctrl.desiredTarget.set(sceneMidX(sceneList[si]), 60, 0);\n    ctrl.desiredRadius = 420;",
        "if (!activeSceneId) { ctrl.desiredTarget.set(sceneMidX(sceneList[si]), 60, 0); ctrl.desiredRadius = 420; }\n    updateStats();")
    source = replace_once(source, "applyReveal(step);\n    const si", "applyReveal(step);\n    const si")
    source = replace_once(source, "/* ===================== 动画循环 ===================== */", r'''/* ===================== 独立图谱工作台增强 ===================== */
function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
function updateInspector(n) {
  const el = document.getElementById('inspector');
  if (!el) return;
  if (!n) { el.innerHTML = '<h3>节点详情</h3><div class="empty">点击图中的节点，查看属性和关联关系。</div>'; return; }
  const props = Object.entries(n).filter(([key, value]) => !key.startsWith('_') && !['x','y','z','revealStep'].includes(key) && ['string','number','boolean'].includes(typeof value));
  const links = edges.filter(e => e.source === n.id || e.target === n.id).slice(0, 12);
  el.innerHTML = `<h3>节点详情</h3><div class="node-title">${esc(n.label)}</div><span class="node-kind">${esc(n.type)} · ${esc(n.layer)}</span><dl>`
    + props.map(([key, value]) => `<div><dt>${esc(key)}</dt><dd>${esc(value)}</dd></div>`).join('')
    + `</dl><span class="control-caption">直接关系 · ${adjacency[n.id]?.edges.length || 0}</span><ul class="relation-list">`
    + links.map(e => `<li><strong>${esc(e.relation)}</strong> → ${esc(e.source === n.id ? e.target : e.source)}</li>`).join('')
    + `</ul>${links.length === 12 ? '<p class="hint">仅显示前 12 条关联</p>' : ''}`;
}
function positionCategories() {
  const center = activeSceneId ? sceneBaseX(activeSceneId) - 84 : 0;
  cats.forEach((c, i) => {
    const angle = 2 * Math.PI * i / Math.max(cats.length, 1);
    c._pos.set(center + 34 * Math.cos(angle), 0, 34 * Math.sin(angle));
    c._mesh.position.copy(c._pos);
    if (c._label) c._label.position.set(c._pos.x, c._pos.y + nodeRadius(c) + 3, c._pos.z);
  });
  rebuildEdges();
}
document.getElementById('dataset-sel').value = datasetMode;
document.getElementById('dataset-sel').addEventListener('change', event => {
  const next = event.currentTarget.value;
  const url = new URL(location.href);
  url.searchParams.set('dataset', next);
  location.href = url.href;
});
document.getElementById('archive-badge').textContent = datasetMode === 'historical' ? '历史 E4 演示 · 旧 11 类体系' : '当前 E4 目标投影 · 10 类';
document.getElementById('data-note').textContent = datasetMode === 'historical'
  ? '旧实验输出，仅供回溯；类别与复核语义不代表当前主线。'
  : '实测 E4 目标投影；仅 RGB，未验证机械臂执行。';
function selectResearchView(view) {
  const contentMode = view !== 'graph';
  document.body.classList.toggle('content-mode', contentMode);
  document.querySelectorAll('#view-tabs button').forEach(button => {
    const active = button.dataset.view === view;
    button.classList.toggle('active', active);
    button.setAttribute('aria-pressed', String(active));
  });
  document.querySelectorAll('#research-view [data-panel]').forEach(panel => {
    panel.hidden = panel.dataset.panel !== view;
  });
  document.getElementById('archive-badge').textContent = contentMode
    ? '当前知识定义 · E4 实测边界'
    : (datasetMode === 'historical' ? '历史 E4 演示 · 旧 11 类体系' : '当前 E4 目标投影 · 10 类');
}
document.querySelectorAll('#view-tabs button').forEach(button => button.addEventListener('click', () => selectResearchView(button.dataset.view)));
document.addEventListener('keydown', event => { if (event.key === 'Escape') selectResearchView('graph'); });
document.querySelector('#scene-sel option[value="-1"]').textContent = `全部 ${sceneList.length} 组场景`;
document.querySelector('#timeline-label span:last-child').textContent = `${sceneList.length} 组场景 · 动作前 → 事件 → 动作后`;
timeline.max = String(MAX_STEP);
timeline.value = String(currentReveal);
timeline.addEventListener('input', () => { if (isPlaying) pausePlay(); applyReveal(Number(timeline.value)); updateStats(); });
document.getElementById('node-search').addEventListener('keydown', event => {
  if (event.key !== 'Enter') return;
  const q = event.currentTarget.value.trim().toLowerCase();
  if (!q) return;
  const match = nodes.find(n => n.id.toLowerCase().includes(q) || n.label.toLowerCase().includes(q));
  if (!match) { inspector.innerHTML = '<h3>节点详情</h3><div class="empty">未找到匹配节点。</div>'; return; }
  if (match.scene_id && activeSceneId !== match.scene_id) {
    activeSceneId = match.scene_id;
    sceneSel.value = String(sceneIdx[activeSceneId]);
    positionCategories();
    applyReveal(MAX_STEP);
  }
  selectNode(match);
  ctrl.desiredTarget.copy(match._pos);
  ctrl.desiredRadius = 175;
  updateStats();
});
document.getElementById('reset-btn').addEventListener('click', () => {
  clearHighlight();
  ctrl.desiredTarget.set(activeSceneId ? sceneMidX(activeSceneId) - 25 : 0, 58, 0);
  ctrl.desiredRadius = activeSceneId ? 240 : 1000;
  ctrl.theta = Math.PI / 2;
  ctrl.phi = 1.15;
});
ctrl.target.set(sceneMidX(activeSceneId) - 25, 58, 0);
ctrl.desiredTarget.copy(ctrl.target);
ctrl.radius = ctrl.desiredRadius = 240;
positionCategories();

/* ===================== 动画循环 ===================== */''')
    return source


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--current-snapshot", type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    snapshot = json.loads(args.current_snapshot.read_text(encoding="utf-8"))
    args.output.write_text(build(args.source.read_text(encoding="utf-8"), snapshot), encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
