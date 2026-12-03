"""Build comparison tables from completed frozen evaluations."""
import json
from pathlib import Path
import numpy as np
from evaluate_background_localization import matching

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'artifacts/uncertainty_ablation_evaluation_20260904'


def main():
    selection = json.loads((OUT/'selection.json').read_text())
    scores = json.loads((OUT/'progress.json').read_text())
    assert len(scores) == 6
    loc = {v:json.loads((OUT/f'{v}_localization/results.json').read_text()) for v in ['control','evidence']}
    assert [(r['file'],r['image_sha256'],r['label_sha256']) for r in loc['control']['records']] == [(r['file'],r['image_sha256'],r['label_sha256']) for r in loc['evidence']['records']]
    lines = ['# YOLO 分类分支证据门控：首轮同预算消融结果', '',
        '结论：结构确实参与训练，但本轮仅见小幅且不一致的变化。换背景 mask mAP50–95 增加约 0.45 个百分点，公开增加约 0.11 个百分点，原实验室下降约 0.24 个百分点；固定阈值的几何覆盖未提高。尚不能将该版本认定为明显优于原版，也没有解决换背景材料分类困难。', '',
        '本报告比较原版同预算继续训练（control）与分类分支证据门控（evidence），不涉及 VLM。仅 seed=0 单次试验，不进行统计显著性主张。', '',
        '## 训练与权重选择', '',
        '两组从同一冻结混合微调模型 C 出发，各训练 30 轮。初始化和数据 YAML 哈希一致，训练入口记录的配置除运行名称外一致；640、batch=4、AdamW、lr0=0.0001、关闭提前停止。相同随机种子不意味着不同结构的计算过程完全相同。两组分别使用训练验证选择的 best.pt，测试前已经冻结并写入 selection.json，没有根据 test 选择 best/last。', '',
        '|组别|轮数|CSV 训练时长（秒）|最高验证 mask mAP50–95|对应轮次|', '|---|---:|---:|---:|---:|']
    for v in ['control','evidence']:
        s = selection[v]
        lines.append(f"|{v}|{s['epochs']}|{s['csv_training_seconds']:.2f}|{s['peak_val_mask_map5095']:.2%}|{s['peak_val_mask_epoch']}|")
    increase = selection['evidence']['csv_training_seconds']/selection['control']['csv_training_seconds']-1
    lines += ['', f'训练记录时长增加约 {increase:.2%}，该数值包含本轮运行条件影响，不是推理速度增幅。', '',
        '确认 evidence checkpoint 的 head 为 EvidenceSegment；三个残差幅度 tanh(a)：`'+str(selection['evidence']['gate'])+'`。参数已经改变，但幅度小本身不能证明模块不起作用，补充分支特征幅度也会影响实际贡献。', '',
        '## 同一测试集合上的标准指标', '',
        '各指标采用同一 Ultralytics 版本、640、batch=4、GPU 0。公开 test 831 张、实验室 test 36 张、换背景诊断 19 张。以下差值为 evidence−control 的百分点。换背景图已参与方法设计，是开发诊断集。', '',
        '|集合|原版 box mAP50–95|改进版 box mAP50–95|原版 mask mAP50–95|改进版 mask mAP50–95|mask 差值（百分点）|',
        '|---|---:|---:|---:|---:|---:|']
    for domain in ['public','lab','background']:
        a,b = scores[f'control_{domain}'], scores[f'evidence_{domain}']
        lines.append(f"|{domain}|{a['box']['map50_95']:.2%}|{b['box']['map50_95']:.2%}|{a['mask']['map50_95']:.2%}|{b['mask']['map50_95']:.2%}|{100*(b['mask']['map50_95']-a['mask']['map50_95']):+.3f}|")
    lines += ['', '## 换背景：固定阈值错误分解', '',
        '152 个真值。IoU≥0.50、最大基数一对一匹配、忽略类别；配对正确/错误是在几何配对固定后判断材料类别，另列要求同类重新匹配的计数，避免混用。未匹配候选不全部等于纯背景误检。', '',
        '|阈值|组别|候选|框匹配|框召回|配对类别正确|配对类别错误|框漏匹配真值|框未匹配候选|同类最大匹配|掩膜召回|掩膜未匹配候选|',
        '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for t in [.25,.1,.05]:
        for v in ['control','evidence']:
            a = next(x for x in loc[v]['totals'] if (x['confidence'],x['kind'],x['iou'])==(t,'box',.5))
            b = next(x for x in loc[v]['totals'] if (x['confidence'],x['kind'],x['iou'])==(t,'mask',.5))
            correct = a['correct_class_in_localization_matching']
            lines.append(f"|{t}|{v}|{a['candidates']}|{a['localized']}|{a['recall']:.2%}|{correct}|{a['localized']-correct}|{152-a['localized']}|{a['unmatched_candidates']}|{a['class_aware_matches']}|{b['recall']:.2%}|{b['unmatched_candidates']}|")
    lines += ['', '## 同候选上限的覆盖率', '',
        '每张图按置信度降序保留最多 K 个候选，比较 IoU≥0.50 的类别无关召回。候选池固定为此前 conf≥0.05、类别感知 NMS IoU=0.7 的结果，不能推断池外候选的覆盖能力。K 是相同上限，实际候选总数可能不同，故一并报告。全部四个上限都报告，不据此挑选最优部署参数。', '',
        '|每图上限|组别|实际总候选|框召回|掩膜召回|', '|---|---|---:|---:|---:|']
    budget = []
    for k in [5,10,15,20]:
        for v in ['control','evidence']:
            count, boxes, masks = 0,0,0
            for r in loc[v]['records']:
                ids = np.argsort(-np.array(r['confidence']), kind='stable')[:k]
                count += len(ids)
                boxes += len(matching(np.array(r['box_iou'])[:,ids],.5))
                masks += len(matching(np.array(r['mask_iou'])[:,ids],.5))
            budget.append(dict(per_image_cap=k,variant=v,candidates=count,box_matches=boxes,mask_matches=masks,gt=152))
            lines.append(f'|{k}|{v}|{count}|{boxes/152:.2%}|{masks/152:.2%}|')
    (OUT/'candidate_budget.json').write_text(json.dumps(budget,indent=2),encoding='utf-8')
    lines += ['', '## 解读边界与后续', '',
        '应以这里的 control 与 evidence 比较结构收益，不与少训练 30 轮的旧 C 直接相减并归因于结构。若测试变化很小或不同域一升一降，结论应是本轮未见一致收益；不能为了得到正结果只报告上升项。', '',
        '若需要进一步改动，应先检查校准分支的实际残差/原特征比例、证据分布、分类梯度与各类别错误，再决定是否调整学习率或门控位置。不能只因 tanh(a) 较小就直接放大门控、延长训练，或将本轮失败归咎于训练不够。', '',
        '本次验证的是基于混合模型的局部结构消融，未执行从通用预训练权重开始的完整训练流程消融。未开展多种子实验或正式推理计时；val 输出中的批次分摊耗时不能当作单张端到端延迟。', '',
        '## 原始证据', '',
        '- [权重选择、结构与训练摘要](../../artifacts/uncertainty_ablation_evaluation_20260904/selection.json)',
        '- [六组标准评价汇总](../../artifacts/uncertainty_ablation_evaluation_20260904/progress.json)',
        '- [原版逐图错误与 IoU](../../artifacts/uncertainty_ablation_evaluation_20260904/control_localization/results.json)',
        '- [改进版逐图错误与 IoU](../../artifacts/uncertainty_ablation_evaluation_20260904/evidence_localization/results.json)',
        '- [候选预算记录](../../artifacts/uncertainty_ablation_evaluation_20260904/candidate_budget.json)', '',
        '每个标准评价子目录包含总体与逐类指标、曲线、混淆矩阵及示例图；frozen 保存权重、训练参数、结果 CSV 和实验清单。', '']
    path = ROOT/'paper_experiments/docs/yolo_uncertainty_ablation_results_20260904_zh.md'
    path.write_text('\n'.join(lines),encoding='utf-8')
    print(path)
    print(json.dumps(scores,indent=2))


if __name__ == '__main__':
    main()
