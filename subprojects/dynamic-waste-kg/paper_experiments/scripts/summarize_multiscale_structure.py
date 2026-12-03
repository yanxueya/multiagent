"""Summarize frozen structure evaluation and measure actual feature residuals."""
import csv
import json
import sys
from pathlib import Path
import numpy as np
import cv2
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
prepare_ultralytics_runtime(ROOT)
from ultralytics import YOLO
from ultralytics.data.augment import LetterBox


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def main():
    out = ROOT/'artifacts/multiscale_structure_evaluation_20260904'
    old = ROOT/'artifacts/uncertainty_ablation_evaluation_20260904'
    selection = read(out/'selection.json')
    rows = list(csv.DictReader((out/'frozen/results.csv').open()))
    best = max(rows, key=lambda r: float(r['metrics/mAP50-95(B)'])+float(r['metrics/mAP50-95(M)']))
    yolo = YOLO(str(out/'frozen/best.pt'))
    selection['native_fitness_rule'] = 'box mAP50-95 + mask mAP50-95'
    selection['csv_native_fitness_epoch'] = int(best['epoch'])
    selection['checkpoint_train_metrics'] = yolo.ckpt.get('train_metrics')
    (out/'selection.json').write_text(json.dumps(selection, indent=2), encoding='utf-8')
    model = yolo.model.float().cuda().eval()
    residuals = []
    def hook(module, inputs, outputs):
        residuals.append([float((y-x).norm()/x.norm().clamp_min(1e-12)) for x,y in zip(inputs[0],outputs)])
    handle = model.model[-1].fusion.register_forward_hook(hook)
    paths = sorted((ROOT/'datasets/waste11_lab_background_test_20260904/images/test').glob('*.jpg'))
    with torch.inference_mode():
        for path in paths:
            im = LetterBox(new_shape=(640,640), auto=False)(image=cv2.imread(str(path)))
            x = torch.from_numpy(np.ascontiguousarray(im[:,:,::-1].transpose(2,0,1))).cuda().float()[None]/255
            model(x)
    handle.remove()
    probe = dict(protocol='FP32 unfused, 19 background images, square letterbox640; whole feature tensor including padding; descriptive only, not branch-off causal test.',
        files=[p.name for p in paths], per_image_relative_l2=residuals,
        mean_relative_l2=np.mean(residuals,axis=0).tolist())
    (out/'feature_residual.json').write_text(json.dumps(probe, indent=2), encoding='utf-8')
    progress = read(out/'progress.json')
    lines = ['# 第二版轻量多尺度结构：训练与测试结果', '',
        '本轮仅加入共享多尺度融合结构，没有启用背景外观增强。结果不支持将其作为已验证的迁移能力改进：公开数据略有收益，但实验室和换背景数据的掩膜精度下降。保留原版同预算对照作为当前参照。', '',
        '## 1. 实验身份与公平性', '',
        '- 结构组：`structure_from_mixed_seed0`；原版组：`control_from_mixed_seed0`。两组都从同一冻结 C 权重开始，各训练 30 轮；不是结构组接着原版对照再多训练 30 轮。',
        '- 初始化与数据 YAML 的 SHA256、框架版本一致；完整 args.yaml 差异仅输出位置和实验名。数据为既定公开与实验室混合训练集，输入 640，batch 4，AdamW，学习率 0.0001，seed 0。',
        '- 原版已有公开 831 张、实验室 36 张、换背景 19 张测试结果，本报告复用这些冻结记录，结构组重新测试同一数据路径与参数。换背景图片及标签逐文件 SHA256 与旧诊断记录完全相同。',
        '- 两组均使用训练验证集原生选择的 best.pt，测试前冻结。该版本 Ultralytics 的分割 fitness 为框 mAP50–95 与掩膜 mAP50–95 之和，并非只看掩膜最大值。',
        f'- 结构组原生 fitness 对应 CSV 第 {best["epoch"]} 轮；该轮验证框/掩膜 mAP50–95 为 {float(best["metrics/mAP50-95(B)"])*100:.3f}% / {float(best["metrics/mAP50-95(M)"])*100:.3f}%。单独掩膜最高为第 23 轮 81.548%，不据此更换本次测试权重。',
        f'- 结构组训练 {selection["csv_training_seconds"]:.3f} 秒（16.43 分钟），原版 971.568 秒；参数 2,844,753 → 2,874,685，增加 29,932（1.05%）。训练时长只代表本机本轮记录。',
        f'- 冻结权重 SHA256：`{selection["weights_sha256"]}`。', '',
        '## 2. 三套数据整体结果', '',
        '以下数值以百分数表示，差值为百分点。P/R 为 Ultralytics 原生曲线汇总工作点的逐类宏平均，不能当成固定 conf=0.25 下的物体计数。', '',
        '|数据|指标|原版同预算|结构组|变化（百分点）|', '|---|---|---:|---:|---:|']
    names = {'public':'公开831张', 'lab':'实验室36张', 'background':'换背景19张'}
    for domain in ['public','lab','background']:
        for kind,label in [('box','框'),('mask','掩膜')]:
            for key,title in [('precision','Precision'),('recall','Recall'),('map50','mAP50'),('map50_95','mAP50–95')]:
                a=progress[domain]['control'][kind][key]*100
                b=progress[domain]['structure'][kind][key]*100
                lines.append(f'|{names[domain]}|{label} {title}|{a:.2f}|{b:.2f}|{b-a:+.2f}|')
    lines += ['', '公开集掩膜 mAP50–95 增加 0.48 个百分点，但召回没有同步改善；实验室下降 1.08 个百分点，换背景下降 1.78 个百分点。因此不能把公开集小幅收益解释为跨背景泛化提升。', '',
        '## 3. 换背景固定阈值错误分解', '',
        'GT 共 152 个实例。固定输入 640，NMS IoU=0.7，先以 conf=0.05 推理再过滤。IoU≥0.5 时进行忽略类别的一对一最大数量配对；错类为这些几何配对中的类别错误，多余候选为未配对预测，可能包含重复、低重叠和背景误检。掩膜召回按原图多边形栅格计算，不是原生 mAP。', '',
        '|阈值|模型|候选数|框定位召回|掩膜定位召回|框配对错类|框未配对候选|', '|---|---|---:|---:|---:|---:|---:|']
    for cutoff in [.25,.1,.05]:
        for title,base,sub in [('原版',old,'control_localization'),('结构',out,'structure_localization')]:
            totals=read(base/sub/'results.json')['totals']
            b=next(r for r in totals if (r['confidence'],r['kind'],r['iou'])==(cutoff,'box',.5))
            m=next(r for r in totals if (r['confidence'],r['kind'],r['iou'])==(cutoff,'mask',.5))
            lines.append(f'|{cutoff:.2f}|{title}|{b["candidates"]}|{b["localized"]}/152 ({b["recall"]*100:.2f}%)|{m["localized"]}/152 ({m["recall"]*100:.2f}%)|{b["localized"]-b["correct_class_in_localization_matching"]}|{b["unmatched_candidates"]}|')
    lines += ['', '## 4. 各类别变化', '', '表内为掩膜 mAP50–95 的结构组减原版，单位百分点；无该类 GT 的格子不计算。小样本类别波动不应写成稳定能力提升。', '',
        '|类别|公开|实验室|换背景|', '|---|---:|---:|---:|']
    tables={}
    for domain in names:
        tables[domain]=[list(csv.DictReader((base/f'{v}_{domain}/per_class_metrics.csv').open(encoding='utf-8-sig'))) for base,v in [(old,'control'),(out,'structure')]]
    for i in range(11):
        cells=[]
        for domain in ['public','lab','background']:
            a,b=tables[domain][0][i],tables[domain][1][i]
            cells.append(f'{100*(float(b["mask_map50_95"])-float(a["mask_map50_95"])):+.2f}' if a['mask_map50_95'] else '—')
        lines.append('|'+tables['public'][0][i]['class_name']+'|'+'|'.join(cells)+'|')
    lines += ['', '## 5. 新增分支是否实际参与', '',
        '- 检查点实际类型为 SharedFusionSegment，结构未在训练或保存时丢失。',
        '- 三层残差系数 tanh(amplitude)：'+', '.join(f'{x:.6f}' for x in selection['amplitude'])+'；初始化均为 0.05。',
        '- 三层融合权重仍接近各占 1/3，范围 '+f'{np.min(selection["scale_weights"]):.6f}–{np.max(selection["scale_weights"]):.6f}'+'。仅凭接近平均不能判定退化：投影和细化卷积也参与学习。',
        '- 对全部 19 张换背景图片进行 FP32 前向诊断，P3/P4/P5 的平均相对特征变化 ||输出−输入||₂/||输入||₂ 为：'+', '.join(f'{x*100:.3f}%' for x in probe['mean_relative_l2'])+'。包含补边区域，是描述性检查；没有把残差系数直接误当成特征改变量。',
        '- 分支改变特征不等于改善任务表现；本次未做关闭分支的因果干预，无法把性能下降单独归因于融合分支即时输出或主干适应过程。', '',
        '## 6. 耗时与研究结论', '',
        '|数据|结构组预处理 ms/张|推理 ms/张|后处理 ms/张|', '|---|---:|---:|---:|']
    for domain in ['public','lab','background']:
        speed=read(out/f'structure_{domain}/overall_metrics.json')['speed_ms']
        lines.append(f'|{names[domain]}|{speed["preprocess"]:.3f}|{speed["inference"]:.3f}|{speed["postprocess"]:.3f}|')
    lines += ['', '这些是原生验证器 batch=4 的每图均摊时间，包含特定批次、预热和后处理影响，不等于单张在线端到端延迟，也不能据此认定比原版更快或更慢。', '',
        '目前只有 seed=0，未做重复种子及显著性检验；换背景19张已多次参与诊断与方案选择，应视为开发诊断集，不能再宣称为完全未见的最终泛化测试。', '',
        '建议先保留本次结构为消融记录，暂不叠加更多模块或直接启用结构＋增强。下一步单独做“原版结构＋原背景外观增强”，从相同 C 开始、相同30轮训练预算，再判断减少背景依赖是否有效；不使用实例复制粘贴。只有增强组收益成立，再考虑组合。此结论不等于证明所有多尺度结构无效，也不意味着简单延长本轮训练就能解决问题。', '',
        '## 7. 复核入口', '',
        '- `artifacts/multiscale_structure_evaluation_20260904/selection.json`：选择规则、权重摘要、完整参数差异、检查点训练指标。',
        '- 同目录 `progress.json`、各域 `overall_metrics.json` / `per_class_metrics.csv`：原始结果。',
        '- `structure_localization/results.json`、`per_image.csv`：逐图片、逐阈值定位诊断。',
        '- `feature_residual.json`：真实图片分支残差。',
        '- 复现脚本 `paper_experiments/scripts/evaluate_multiscale_structure.py` 与 `summarize_multiscale_structure.py`；评价脚本拒绝覆盖已有目录。', '']
    path=ROOT/'paper_experiments/docs/multiscale_structure_results_20260904_zh.md'
    path.write_text('\n'.join(lines), encoding='utf-8')
    print(json.dumps(dict(selection=selection,probe=probe['mean_relative_l2']),indent=2),flush=True)
    print(path)


if __name__ == '__main__':
    main()
