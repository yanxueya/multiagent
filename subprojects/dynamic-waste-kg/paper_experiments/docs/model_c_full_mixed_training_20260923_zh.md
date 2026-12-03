# 完整标注 mineral10 模型C训练协议

> 状态更新（2026-09-23）：60轮训练已完成，跨域checkpoint扫描和独立test评价均已完成。最终C冻结为训练run中的`best.pt`；完整结果见[模型C训练与跨域测试结果](model_c_full_mixed_results_20260923_zh.md)。

## 冻结配置

模型C从新公开模型A的 `best.pt` 继续训练，不从COCO权重重新开始。结构、输入尺寸和基本增强保持不变，改变的变量只有训练域组成，因此它检验的是公开回放下的实验室域适配。

| 参数 | 数值 |
|---|---|
| 初始化 | 新A best.pt |
| train | 167张完整公开回放＋167张实验室train×3 |
| val during training | 36张实验室val |
| epochs | 60 |
| imgsz | 640 |
| batch | 4 |
| optimizer | AdamW |
| lr0 / lrf | 1e-4 / 0.1 |
| close_mosaic | 10 |
| checkpoint | 每5轮保存 |
| seed | 0 |

60轮是固定微调预算，不要求与A的100轮相同。A从通用预训练权重学习新的10类任务，C从已经收敛的A继续做域适配；两者训练起点和目标不同，强制轮数相同反而没有科学必要。每5轮保存权重，是为了训练后用两套独立val选择跨域折中点。

## VS Code训练命令

```powershell
cd C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg
.\.venv\Scripts\python.exe -u scripts\yolo\train_yolo_seg.py --data datasets\waste10_mixed_full_ft_20260923_v1\data_labval.yaml --model outputs\yolo_runs\waste10_full_public\yolo11n_seg_A_full_seed0\weights\best.pt --epochs 60 --imgsz 640 --batch 4 --device 0 --workers 2 --patience 60 --optimizer AdamW --lr0 0.0001 --lrf 0.1 --close-mosaic 10 --save-period 5 --seed 0 --project outputs\yolo_runs\waste10_full_mixed --name model_c_full_mineral10_seed0
```

不要添加 `--exist-ok`。输出目录已经检查为不存在；如果命令意外重复执行，应先确认已有run内容，而不是静默覆盖。

## 运行中检查

启动时应看到：

```text
nc=10
668 images/entries in train
36 images in val
CUDA:0 NVIDIA GeForce RTX 5060 Laptop GPU
```

8GB显存使用 `batch=4`。若首轮出现CUDA out of memory，先关闭占用GPU的软件，再把batch降为2；不要同时修改imgsz和其他超参数。训练进度会直接显示在VS Code终端。

训练结束后保留整个run，不要只复制 `best.pt`。本轮已统一评价各个5轮checkpoint并冻结最终C。下一步重新生成C候选缓存；当前A得到的0.03/0.25/0.90不能未经复算直接转给C。
