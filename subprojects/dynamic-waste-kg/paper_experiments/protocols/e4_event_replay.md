# E4 状态更新、事件追踪与严格图片序列补拍协议

> 2026-09-26审查修订：目标判定已改为直接最大IoU，修正结果为16/17（移除15/16、出现1/1）；12/14类别一致数仍为事后目检目标对应诊断，尚不是独立GT性能。跨帧完整场景身份维护及“目标保持存在”负例仍需验证。详见[科学性审查](../docs/research_paradigm_audit_20260926_zh.md)。

## 目的

E4 用于回答：当场景中的对象在前后两次观测中发生变化时，系统能否把视觉变化转化为短期记忆更新和可追溯事件。

当前 E4 分为两部分：

- 软件事件回放：验证状态版本、事件链和策略一致性；
- 图片序列再感知：已找到并运行17组专门采集的固定视角图像对，其中16组为单对象移除，1组为单对象出现对照。

## 当前边界

当前阶段不声明机械臂真实抓取成功，也不声明 ROS2 闭环已经完成。

此前从普通实验室数据筛出的候选存在视角、尺度或摆放变化，只能用于流程调试。2026-09-26重新审计`E:\博论相关\test_my\windows_e4_capture`后，确认17组专门采集的640×480 RGB图像对。SHA-256检查未发现这些图与当前train/val/test的字节级重复；首组C0仅在`predict_only`中有副本。类别真值仍有3个目标待最终确认。

更严谨的论文表述应为：

```text
The prototype validates image-based re-observation and event-level state updating under a controlled setting.
```

不建议写成：

```text
The robotic arm removed the object successfully.
```

## 已完成的软件事件回放

覆盖场景：

- normal_confirmation
- vlm_correction
- vlm_uncertain_fallback
- low_confidence_human_review
- sensitive_class_review
- object_removed
- object_reappeared
- api_schema_error_fallback

运行命令：

```powershell
.\.venv\Scripts\python.exe paper_experiments\scripts\run_e4_event_replay.py
```

输出目录：

```text
artifacts/paper/e4_event_replay
```

## 图片序列候选审查结论

已对现有数据进行候选筛选，包括：

- 整图相似度筛选；
- 同前缀相邻编号筛选；
- 标签数量减少筛选；
- 标注多边形位置匹配筛选。

审查输出：

```text
artifacts/paper/e4_image_sequence_candidates/label_subset_strict_candidates.jpg
artifacts/paper/e4_image_sequence_candidates/top_label_strict_candidates_large.jpg
artifacts/paper/e4_image_sequence_candidates/strict_removal_candidate_pairs_contact_sheet.jpg
```

结论：该结论只针对从普通数据集筛出的旧候选；这些图仍不能作为严格论文证据。新发现的`windows_e4_capture`是另一批专门采集的图像对，不应与旧候选混淆。

## 已完成的Windows E4目标级评价

冻结模型C在17组目标上的结果为：

- 已知目标方向事件16/17；
- 16个移除目标检出15/16；
- 1个出现对照检出1/1；
- 14个已确认类别目标中YOLO类别正确12个；
- 三阈值路由为低置信2个、Qwen复核4个、YOLO直接接受11个；
- 6个目标在`Tp=0.02`下存在重叠语义候选，3个在`Tr=0.40`以上仍有重叠候选。

该评价通过人工目检把动作目标与C0/C1中的模型候选对应，模拟未来动作规划器提供`target_instance_id`。因此16/17不是自动目标发现率。完整方法、公式、错误样本和论文边界见`../docs/e4_windows_model_c_target_transition_results_20260926_zh.md`。

## 如需扩大独立性，后续可补充的E4图片

当前E4已经从软件夹具升级到真实RGB前后图验证。若投稿前需要更强的统计独立性，可按以下规范跨天或更换背景补充图像，而不是重复当前同一采集会话：

1. 固定相机位置，光照尽量不变；
2. 场景中放 3 到 6 个建筑废弃物；
3. 拍摄 `before.jpg`；
4. 手动移除其中一个物体，不移动其他物体；
5. 拍摄 `after.jpg`；
6. 在 `README.md` 中记录：移除的物体类别、位置、拍摄时间；
7. 用当前冻结模型C和`evaluate_e4_target_transitions.py`运行；
8. 在动作规划日志中保存`target_instance_id`，避免事后人工寻找目标。

推荐目录结构：

```text
paper_experiments/e4_image_sequences/seq001/
  before.jpg
  after.jpg
  README.md
```

如果这组图片来自 RealSense，后续还可以补充深度图和相机位姿，从而进一步支持抓取规划。

补拍完成后的运行命令模板：

```powershell
.\.venv\Scripts\python.exe paper_experiments\scripts\run_e4_image_sequence.py `
  --before paper_experiments\e4_image_sequences\seq001\before.jpg `
  --after paper_experiments\e4_image_sequences\seq001\after.jpg `
  --weights <frozen-model-c-best.pt> `
  --out artifacts\paper\e4_image_sequence_seq001 `
  --conf 0.02 `
  --device 0 `
  --max-det 300 `
  --iou-threshold 0.30 `
  --note "Manually removed one object under fixed camera view."
```
