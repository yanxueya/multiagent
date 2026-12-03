# Windows E4 单对象变化图像审计

审计日期：2026-09-26

原始数据根目录：`E:\博论相关\test_my\windows_e4_capture`

**后续状态：**冻结模型C已在全部17组图像对上完成重跑，并形成目标级状态转移结果；详见`e4_windows_model_c_target_transition_results_20260926_zh.md`。本文件继续作为原始数据、方向和数据泄漏审计依据。

## 1. 审计结论

原始目录不是一组图，而是两类采集：

- `comparison_scene_*`：17个holdout图像对，共34张RGB图，分辨率640×480；
- `lab_train_mixed_*`：13个训练采集目录，共286张RGB图。

17个comparison图像对中，按文件保存顺序目检得到：

- 16组表现为单对象移除；
- 1组`comparison_scene_001_20260717_003324`表现为单对象加入；
- 所有图像均为RGB-only，没有保存对齐深度；
- 每组原始`ground_truth_template.csv`均为空，不能把下面的目检描述直接当作最终类别真值。

因此，这批数据可以作为当前“人工执行单对象变化—动作后重观测—知识状态更新”的真实图像输入。它不能证明机械臂抓取成功，也不能把17组当作17个相互独立的跨场景样本：它们来自同一短时采集会话，重复使用了背景和若干物体。

## 2. 图像对审计表

“暂定目标”仅用于定位待复核对象，不替代正式类别标注。正式实验应按当前10类体系重新确认目标类别，历史`brick`和`concrete`统一映射为`mineral_aggregate`。

|图像对|C0到C1的可见变化|暂定目标类别|当前用途|备注|
|---|---|---|---|---|
|`comparison_scene_001`|白色长条消失|待确认：`foam/gypsum_board/hard_plastic`之一|可用，需确认类别|单对象移除清楚|
|`..._003122`|木板消失|`wood`|可用|目标完整、背景稳定|
|`..._003218`|上方粗骨料碎块消失|`mineral_aggregate`|可用|目标完整|
|`..._003229`|白色圆管消失|`hard_plastic`|可用|目标完整|
|`..._003324`|粗骨料碎块出现|`mineral_aggregate`|作为“出现”对照|按保存顺序不是移除，不应倒置后冒充动作顺序|
|`..._003356`|木板上的灰色矿物碎块消失|`mineral_aggregate`|可用|移除后木板显露；适合测试遮挡解除|
|`..._003408`|短白色圆管消失|`hard_plastic`|可用|目标完整|
|`..._003508`|左下粗骨料碎块消失|`mineral_aggregate`|可用|目标完整|
|`..._003516`|右侧白色多孔长块消失|`foam`|可用|目标完整|
|`..._003549`|下方透明软塑料袋消失|`soft_plastic`|可用|目标面积较大|
|`..._003646`|左下灰色矿物碎块消失|`mineral_aggregate`|可用|目标完整|
|`..._003653`|右上木板消失|`wood`|可用|目标完整|
|`..._003705`|左侧弯折白色管/条消失|暂定`hard_plastic`|可用，需确认类别|单对象移除清楚|
|`..._003744`|左下方形板片消失|待确认：`paperboard/wood`之一|可用，需确认类别|单对象移除清楚|
|`..._003818`|右侧灰色矿物碎块消失|`mineral_aggregate`|可用|目标完整|
|`..._003845`|下方透明软塑料袋消失|`soft_plastic`|可用|目标面积较大|
|`..._003853`|下方红褐色块体消失|`mineral_aggregate`|可用|若原称brick，运行时映射为`mineral_aggregate`|

## 3. 与当前训练数据的关系

对34张comparison图像和当前项目`datasets`下41,111张图做SHA-256精确重复检查，只发现`comparison_scene_001/C0_fixed_scene.jpg`的两个副本，且都位于：

- `datasets/waste11_lab_20260904/images/predict_only/`
- `datasets/waste10_lab_mineral_20260921_v1/images/predict_only/`

`predict_only`不属于train/val/test。未发现这34张图与当前训练、验证或测试图的精确文件重复。该检查只能排除字节级重复，不能证明没有同一物体、同一背景或近重复视角；本批图仍应定位为受控实验室闭环验证，不应宣称跨场景泛化。

## 4. 其他已发现的前后图

当前C盘项目还保存了`paper_experiments/e4_image_sequences`中的5组早期人工移除图像对：`seq001`、`seq002_step1/2/3`和`seq003`。它们来自`image_1/2/3`序列，与Roboflow导出的若干图像属于相同源场景，不能与Roboflow副本重复计数。它们可以补充展示连续三步移除，但不应与本次17组比较对简单相加后当作独立样本量。

## 5. 正式实验建议

1. 将16组单对象移除对作为E4主输入，`003324`作为单对象出现的方向性对照。
2. 不把286张`lab_train`图加入E4评价；它们属于训练采集，并且没有动作前后标签。
3. 为每对补齐`target_instance_id`、当前10类`class_name`、C0存在和C1不存在真值；暂不要求给所有背景对象做完整polygon标注。
4. 已使用当前冻结模型C重新运行C0与C1，未复用旧项目中基于历史类别和旧权重生成的`e4_before_after`结果。
5. 动作成功的视觉判据只针对人工指定目标：C0中目标有有效实例，C1中无可匹配实例；其余对象用于检查相机稳定和错误消失，不把控制器成功等同于视觉移除。
6. 论文报告“16个受控单对象移除转换”，并按物理目标/连续会话做分组说明；不要将其解释为16个独立施工现场样本。

## 6. 可视化审计材料

三页前后对照总览已生成到：

```text
artifacts/e4_capture_audit/contact_sheets/e4_capture_contact_sheet_01.jpg
artifacts/e4_capture_audit/contact_sheets/e4_capture_contact_sheet_02.jpg
artifacts/e4_capture_audit/contact_sheets/e4_capture_contact_sheet_03.jpg
```

这些图只用于人工审计，不是模型预测结果。
