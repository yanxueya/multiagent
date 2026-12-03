# 完整标注10类公开数据：只合并类别，不忽略小物体

## 1. 最终处理口径

2026-09-22用户确认：不再定义或过滤“边缘极小”实例。以已整理的完整11类公开数据为来源，保留其中每条原始实例标注，包括内部小目标、边缘小目标、截断目标和细长目标，仅将 `concrete` 与 `brick` 合并为 `mineral_aggregate`。其他类别依次调整ID，掩膜顶点数、坐标与行顺序不变。

这不是重新人工标注后的真值集。来源标注可能存在错类、漏标或掩膜不准，本轮既不推测修正，也不把此前候选级人工审核写入训练标签。规则是保留完整来源监督，而不是宣称所有原标注都正确。

原图中可见对象若仅删除标签，标准YOLO训练不会自动把它当作ignore区域。因此本版不再沿用此前删除64像素短边以下标注的做法。训练、验证、测试均不额外设置尺寸或边缘排除；VLM可辨认性与机械臂可抓取性也不作为本版标签删除依据。

## 2. 路径与划分

- 完整标注来源：`datasets/waste11_public_nocdw_20260904_v1`。
- 图片划分参考：`datasets/waste11_public_actionable_seqsplit_20260914_v1`。仅继承其图片归属，**不继承删减后的标签**。
- 新训练入口：`datasets/waste10_public_full_seqsplit_20260922_v1/data.yaml`。
- 构建脚本：`scripts/data/build_full_mineral10_dataset.py`。
- 可复查证据：新数据目录下的 `manifest.json` 与 `image_manifest.json`。

InstSeg沿用按完整拍摄序列划分的方案，避免回退到同序列跨训练、验证、测试的旧划分。其他来源保持原划分。因此，“只合并类别”指标签内容；图片归属采用已确定的序列隔离划分，而不是恢复最早版本的跨序列划分。

|划分|图片数|完整标注实例数|此前过滤版实例数|恢复实例数|
|---|---:|---:|---:|---:|
|训练|3,774|89,316|20,372|68,944|
|验证|797|20,615|4,459|16,156|
|测试|838|17,689|3,963|13,726|
|总计|5,409|127,620|28,794|98,826|

数字为标签文件的原始实例行数，不是独立实物数量；连续帧中同一实物可多次出现。Ultralytics可能在加载时自动处理重复标签，训练日志的有效实例数不一定与原始行数完全相同，本构建脚本没有自行去重。

InstSeg序列：训练为mix01、02、04、06、07、10、11、12、13、14、15；验证为mix05、08；测试为mix03、09。序列隔离不等于已证明不同序列间没有重复实物。

|公开来源|图片数|原始实例行数|
|---|---:|---:|
|CODD|2,660|15,203|
|InstSeg|2,501|110,530|
|GlassDebris|248|1,887|

来源组成没有变化。核对发现跨划分完全相同图片哈希数为0；这不能排除近重复帧或同一实物的不同视角。

## 3. 类别映射

|新ID|新类别|来源旧ID/类别|
|---:|---|---|
|0|mineral_aggregate|0 concrete + 1 brick；包含此前InstSeg aggregate的来源标注|
|1|tile|2 tile|
|2|wood|3 wood|
|3|gypsum_board|4 gypsum_board|
|4|foam|5 foam|
|5|metal|6 metal|
|6|soft_plastic|7 soft_plastic|
|7|hard_plastic|8 hard_plastic|
|8|paperboard|9 paperboard|
|9|glass|10 glass|

`unknown`不加入训练类别。新10类标签不可直接用于旧11类权重的类别评价。当前KG、纯Qwen提示词和模型接口均已切换为10类；旧11类权重、缓存和类别ID只用于历史实验复现，不能混入当前评价。

## 4. 完整性核对与存储

构建时逐张验证完整来源与划分参考的图片SHA-256一致，检查图片和标签一一对应、来源标签包含参考版保留的所有行、每个InstSeg序列只属于一个划分。输出标签逐行回读，核对类别映射与所有多边形坐标；原始标签哈希在处理前后核对。

所有标签写入独立新文件，旧数据和旧训练产物保留。图片通过NTFS硬链接复用原图以节省空间；不要原地编辑这些图片，若要修改像素应先复制为独立文件。

本版不根据训练或测试表现挑选保留哪些标注，不设置隐含尺寸阈值，不新增掩膜质量阈值。用于后续选择置信度阈值的数据是val，test在方法确定后用于最终评价。

## 5. 下一轮训练

先训练完整标注公开基线A，再考虑实验室/公开混合微调。不要从此前删减标注版A直接续训并称为相同起点对照。本轮使用与前轮相同的 `yolo11n-seg.pt` COCO预训练初始化、100轮、640输入、batch=4、seed=0；这是迁移训练，不是随机初始化从零训练。

代理不启动训练，由用户在VS Code的PowerShell终端执行：

```powershell
cd C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg
nvidia-smi
.\.venv\Scripts\python.exe -u scripts\yolo\train_yolo_seg.py --data datasets\waste10_public_full_seqsplit_20260922_v1\data.yaml --model yolo11n-seg.pt --epochs 100 --imgsz 640 --batch 4 --device 0 --workers 2 --patience 100 --close-mosaic 10 --seed 0 --project C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg\outputs\yolo_runs\waste10_full_public --name yolo11n_seg_A_full_seed0
```

当前显卡为8GB RTX 5060 Laptop，准备阶段检查显存占用为0MiB、可用约7810MiB。恢复完整实例后分割标签更密集，显存和单轮耗时可能增加；不启用内存缓存。若实际CUDA显存不足，将batch改为2并使用新run名称，同时记录训练配置变化；不能静默当作严格相同配置的消融。

训练后先查看val结果。比较前后训练的影响时，应将两套权重放到**相同的完整10类val标签**上重新评价；此前过滤版val的66.27%不能直接与完整GT下的新mAP当作同一口径涨跌。保留全部小目标也不保证数值变高，目的首先是恢复一致、完整的训练监督。

实验室10类数据 `datasets/waste10_lab_mineral_20260921_v1` 此前未做该尺寸删减，可保留。旧混合微调集引用过滤版公开数据，不能直接继续旧混合入口。后续已经完成模型A、混合微调模型C、验证集三阈值选择和独立公开test评价；本文只定义数据构建口径，训练结果见[模型A结果](../../paper_experiments/docs/waste10_full_A_training_and_transfer_20260923_zh.md)与[模型C结果](../../paper_experiments/docs/model_c_full_mixed_results_20260923_zh.md)。
