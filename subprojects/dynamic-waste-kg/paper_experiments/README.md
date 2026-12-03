# 小论文补充实验目录

整图VLM基线已恢复至[20260929审查稿第2.3至2.6节](docs/YOLO_VLM实验逻辑审查与论文修订稿_20260929.md)：复用S01至S10响应，同图历史YOLO对照，公开失败分母、字段兼容和类别合并敏感性。此为历史开发诊断，不冒充当前V3或独立测试。

2026-09-29实验审计与论文撰写：[完整审查稿](docs/YOLO_VLM实验逻辑审查与论文修订稿_20260929.md)。保留原R1/R2结果，补齐同下限路由对照、去重前后GT配对敏感性，以及各指标分子分母。去重后共同池口径下R2为316/404、同输出量YOLO为313/404；仅是计分口径敏感性，不能视为新模型提升。历史C-KD初始化说明已按冻结协议更正。

2026-09-29 冻结 V3 validation 实测：[R1 全调用、R2 选择性确认及直接 VLM 的同候选比较](docs/frozen_v3_r1_r2_same_candidate_val_20260929_zh.md)。700 项等额分层样本已完成 V3 响应；在同一批 376 个定位有效且 VLM 输出已知类的候选上，YOLO 正确 333 项、直接 VLM 正确 306 项。R2 在完整运行时可见候选上的同输出量正确数仅比 YOLO 排序多 2 项，离线定位有效子集多 11 项。当前不据此宣布总体性能提升或最终阈值最优；V3 不再做无类别描述提示词消融。

2026-09-28最终实验口径：[YOLO VLM同候选复核实验方案与结果](docs/YOLO_VLM同候选复核实验方案与结果_20260928.md)。固定前端适用性E与离线GT定位L的职责边界，逐层复算validation的203项和test的237项，统一同候选四格表及同输出量YOLO对照。E v1已采用类别无关mask NMS 0.50冻结；700项V3 validation样本、双图输入及隔离的离线评价键已经生成。当前不修改Tr、Ta正式阈值。

2026-09-28口径澄清：[同候选语义复核与定位适用性边界](docs/同候选语义复核与定位适用性边界_20260928.md)。区分在线可得的输入适用性E与GT才能判定的定位标记L；补充同池四格表和同输出量YOLO对照。完整候选端到端诊断不能单独代替VLM语义复核评价；旧尺寸规则也不能保证定位正确。未改正式运行配置。

2026-09-27最新阈值复核：[三阈值重新确认与证据边界](docs/三阈值重新确认与证据边界_20260927.md)。只用validation重新计算两域候选预算和700项历史V1概率样本的完整区间；Tp=0.02可复现，Tr=0.40、Ta=0.80保留为比较工作点。V3概率样本尚缺600项，未证明最终区间最优。未改正式运行配置。

2026-09-27前端探索：[VLM复核前端定位与掩膜去重审计](docs/VLM复核前端定位与掩膜去重审计_20260927.md)。探索性类无关掩膜NMS 0.80下，公开test中置信VLM候选由4,108降至3,768，IoU50匹配减少16项；冻结Qwen样本的同输出量增量区间仍跨0。0.10个百分点召回约束为事后解释，非预先设定的选择依据，该NMS尚未并入正式运行。

2026-09-27阈值说明：[YOLO-VLM三阈值确定过程校核版](docs/YOLO_VLM三阈值确定过程校核版_20260927.md)。该文逐项给出`Tp=0.02, Tr=0.40, Ta=0.80`的来源、分子分母、V3提示词实测和结论边界。

2026-09-26方法审查：[视觉流水线与知识图谱科学研究范式审查](docs/research_paradigm_audit_20260926_zh.md)。E4目标判定已修正为直接最大IoU，结果为16/17（移除15/16、出现1/1）；12/14类别一致数仍按事后目检诊断理解，不作为独立性能。

2026-09-26 E4真实图像结果：[模型C在17组单目标变化图像上的目标级状态更新](docs/e4_windows_model_c_target_transition_results_20260926_zh.md)。人工对应动作目标条件下，15/16个移除目标与1/1个出现对照产生预期方向的几何事件；14个暂定类别参考目标中12个类别一致。数据与泄漏检查见[Windows E4单对象变化图像审计](docs/e4_windows_capture_audit_20260926_zh.md)。

2026-09-25最新结果：[模型 C＋三阈值 Qwen 独立公开测试](docs/model_c_selective_qwen_independent_test_20260925_zh.md)。冻结`Tp=0.02, Tr=0.40, Ta=0.80`及Top-1同类确认规则后完成400项概率样本真实调用；条件语义确认得到支持，端到端相对同覆盖量纯YOLO的小幅正向点估计尚未统计确认。

优先阅读：[A/B/C 实验总览](docs/experiment_overview_20260904_zh.md) → [分类文档导航](docs/README.md) → [混合微调 C 最新结果](docs/model_c_mixed_results_20260904_zh.md)。

当前模型复测：[模型 B 在旧 VLM 图片上的表现](docs/current_yolo_on_historical_vlm_images_20260904_zh.md)。

<!-- vlm-consistency-20260904 -->
VLM 当前统一入口：[运行主线与实验基线](../docs/vlm_system_logic_zh.md)。在线属性假设检验与离线直接分类分开；未实现的实验方案不代表当前运行能力。


输入尺寸与代码检查：[640/960 对照及 VLM 链路审查（2026-09-04）](docs/lab_resolution_and_vlm_audit_20260904_zh.md)。

最新诊断：[换场景定位、分割与类别错误分离评估（2026-09-04）](docs/lab_background_localization_20260904_zh.md)。

本目录用于组织投稿前的补充实验，不替代 `wastekg/` 核心代码，也不移动已有训练数据、模型权重或知识图谱实现。

## 目录职责

- `protocols/`：每个实验阶段的目的、输入、输出、验收标准。
- `scripts/`：论文实验专用运行脚本，只调用 `wastekg/` 中的可复用能力。
- `results/`：面向论文写作的结果索引和结论摘要。
- `docs/`：小论文补充实验说明、论文草稿、实验指令和历史稿。
- `../artifacts/paper/`：脚本生成的 CSV、JSON、Markdown 结果文件。

实验室增量数据与 E4 holdout 的处理依据见：

- [`protocols/lab_domain_adaptation_and_e4_holdout.md`](protocols/lab_domain_adaptation_and_e4_holdout.md)

## 历史 E0–E4 状态记录

以下是旧实验编号与实现记录，不能代替上方 A/B/C 当前结果；模型服务是否可用需要另行核验。

| 阶段 | 内容 | 当前状态 |
|---|---|---|
| E0 | 数据集审计与冻结 | 已完成，结果见 `artifacts/e0_waste11_grouped_v1_r3` |
| E1 | YOLO11n-seg 独立 test 集评估 | 已完成，结果见 `artifacts/e1_test_evaluation_r2` |
| E2 | 受约束 VLM 图像复核 | 代码路径具备，模型选择阻塞 |
| E3 | 分层知识状态与保守路由 | 可由 `scripts/run_e3_policy_routing.py` 生成 |
| E4 | 受控事件回放与可追溯状态更新 | 可由 `scripts/run_e4_event_replay.py` 生成 |

## 推荐运行顺序

```powershell
cd C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg
.\.venv\Scripts\python.exe paper_experiments\scripts\run_e3_policy_routing.py
.\.venv\Scripts\python.exe paper_experiments\scripts\run_e4_event_replay.py
```

## E2 重要说明

E2 必须使用真正支持图像输入的视觉语言模型。文本模型即使很强，也不能看见 `crop.jpg` 和 `mask_overlay.jpg`，因此不能作为 VLM 复核实验结果。
