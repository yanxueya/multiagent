# 混合微调首轮操作

状态：用户已完成本轮训练，实际运行 20 轮。本文保留复现命令，不需要再次执行；最新评价见 [C 结果报告](model_c_mixed_results_20260904_zh.md)。代理未启动训练。

数据：[混合数据说明](../../datasets/docs/waste11_mixed_ft_20260904_v1_zh.md)。初始化为冻结模型 A，而非 B；输入 640，batch=4，workers=2，GPU 0，AdamW，lr0=0.0001，lrf=0.1，30 epoch，patience=10，seed=0，最后 10 轮关闭 Mosaic，每 5 epoch 保存 checkpoint。未增加新增强参数，沿用框架原设置。

这不是与 B 严格等训练预算的消融：每轮图片数和训练轮数不同。它是检验是否能改善两域折中的实用试验；若论文需要归因于混合策略，后续再匹配优化步数与验证选择规则。当前 50:50 是图像采样条目比例，不是最佳比例结论。

## 在 PowerShell 启动

确保提示符以 `PS` 开头，而不是 Python 的 `>>>`；若在 Python 中先执行 `exit()`。

```powershell
cd C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg
.\.venv\Scripts\python.exe -u scripts/yolo/train_yolo_seg.py --data datasets/waste11_mixed_ft_20260904_v1/data.yaml --model artifacts/training_records/completed_baseline_20260904/weights/best.pt --epochs 30 --imgsz 640 --batch 4 --device 0 --workers 2 --patience 10 --optimizer AdamW --lr0 0.0001 --lrf 0.1 --close-mosaic 10 --save-period 5 --seed 0 --project C:/Users/12279/Documents/multiagent/subprojects/dynamic-waste-kg/outputs/yolo_runs/mixed_adaptation --name model_c_mixed_v1_seed0
```

运行前显卡检查：RTX 5060 Laptop GPU 可用约 7799 MiB；16 GB RAM 下关闭 RAM cache，workers=2。训练中可看终端 epoch、loss、验证指标和 GPU memory；训练总时长以首轮实测为准。模型标签 C 仅表示此次试验版本，不代表性能优于 A/B。

输出在 `outputs/yolo_runs/mixed_adaptation/model_c_mixed_v1_seed0`（若同名已存在框架可能自动增加后缀，实际目录看终端 save_dir）。保留 args.yaml、results.csv、best.pt、last.pt 与每 5 轮权重。

## 完成后先验证，后测试

先对 best.pt 使用两个完整验证集，下面两条命令均只做评估：

```powershell
.\.venv\Scripts\python.exe -u scripts/yolo/evaluate_yolo_seg.py --data datasets/waste11_public_nocdw_20260904_v1/data.yaml --weights outputs/yolo_runs/mixed_adaptation/model_c_mixed_v1_seed0/weights/best.pt --split val --imgsz 640 --batch 4 --device 0 --workers 2 --out artifacts/model_c_mixed_v1_public_val
.\.venv\Scripts\python.exe -u scripts/yolo/evaluate_yolo_seg.py --data datasets/waste11_lab_20260904/data.yaml --weights outputs/yolo_runs/mixed_adaptation/model_c_mixed_v1_seed0/weights/best.pt --split val --imgsz 640 --batch 4 --device 0 --workers 2 --out artifacts/model_c_mixed_v1_lab_val
```

随后在两域验证表现基础上决定是否比较 last/中间权重。正式选择可预先采用两域 mask mAP50–95 等权平均，并同时报告单域分数；不把 72 张 pooled validation 的 best 自动视作最优折中。模型 A/B/C 的对照均需在同一验证/测试图像集合上进行。最终冻结权重后，再评价公开 831 张 test、实验室 36 张 test 与换背景诊断图。不得将这些测试图回流训练。
