"""Summarize measured feature effects and class-level accuracy/recall changes."""
import csv
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'artifacts/uncertainty_feature_probe_20260904'
EVAL=ROOT/'artifacts/uncertainty_ablation_evaluation_20260904'


def main():
    summary=json.loads((OUT/'feature_summary.json').read_text())
    overall=json.loads((EVAL/'progress.json').read_text())
    off=json.loads((OUT/'branch_off_metrics/overall_metrics.json').read_text())['overall']
    classes=[]
    for domain in ['background','lab','public']:
        a=list(csv.DictReader((EVAL/f'control_{domain}/per_class_metrics.csv').open(encoding='utf-8-sig')))
        b=list(csv.DictReader((EVAL/f'evidence_{domain}/per_class_metrics.csv').open(encoding='utf-8-sig')))
        for x,y in zip(a,b):
            assert (x['class_id'],x['instances'])==(y['class_id'],y['instances'])
            if not int(x['instances']):continue
            row=dict(domain=domain,class_name=x['class_name'],instances=int(x['instances']))
            for metric in ['box_precision','box_recall','box_map50_95','mask_precision','mask_recall','mask_map50_95']:
                row[f'control_{metric}']=float(x[metric]);row[f'evidence_{metric}']=float(y[metric])
                row[f'delta_{metric}_pp']=100*(float(y[metric])-float(x[metric]))
            classes.append(row)
    with (OUT/'class_changes.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=list(classes[0]));w.writeheader();w.writerows(classes)
    lines=['# 证据校准分支诊断：实际特征作用、退化与类别变化','',
        '结论：当前新增分支在已训练 checkpoint 上的直接推理作用极弱，证据/层级权重接近常数；不能将小幅 mAP 变化归功于有效的不确定性建模。应调整当前实现的学习方式，再单独验证分支位置，不建议直接延长训练或扩大完整流程实验。','',
        '## 研究目标与范围','',
        '用户明确的两个目标：提高跨环境迁移能力；提高 YOLO 自身的精确率、召回率与 mask mAP50–95。当前仅研究 YOLO，不涉及 VLM。本报告未训练模型、未修改已训练权重或上线替换模型。','',
        '迁移目标在不同环境的相同集合上比较原版/改进版；各域类别和实例构成不同，不将不同集合的 mAP 直接相减当作纯背景迁移损失。19 张换背景图是开发诊断集。','',
        '## 1. 检查协议','',
        '使用冻结的改进版 best.pt。特征检查覆盖全部 19 张换背景图、全部 36 张原实验室测试图，以及按文件名 SHA256 排序固定选出的 36 张公开测试图。后者是探针子集，不能替代 831 张公开测试整体指标。清单及图像/标签哈希已保存。','',
        '固定 640×640 LetterBox，FP32、eval、未融合网络。用人工标注多边形并集区分前景与未标注背景，排除补边，再映射到各特征尺度。背景是相对于现有标注的背景；掩膜映射为近似栅格操作。指标先逐图计算再等权平均，不做对象级错误预测校准。','',
        '对进入分类头的特征，计算：','',
        r'\[R_l=\frac{\|\widetilde F_l-F_l\|_2}{\|F_l\|_2+\epsilon}.\]','',
        '这里分子是包括已学习 gamma 在内的实际特征改变量，不仅检查 gamma 参数本身。','',
        '## 2. 新增分支实际改变了多少','',
        '|数据|层级|前景相对改变量|背景相对改变量|', '|---|---|---:|---:|']
    for domain in ['background','lab','public']:
        for level in [3,4,5]:
            a=next(r for r in summary['aggregate'] if (r['domain'],r['level'],r['region'])==(domain,level,'foreground'))
            b=next(r for r in summary['aggregate'] if (r['domain'],r['level'],r['region'])==(domain,level,'background'))
            lines.append(f"|{domain}|P{level}|{100*a['residual_relative_l2']['mean']:.6f}%|{100*b['residual_relative_l2']['mean']:.6f}%|")
    lines+=['','这些比率很小，但单独用比率还不能认定性能影响，因此补做同模型关闭分支的干预。','',
        '## 3. 同一个已训练模型，临时关闭分支','',
        '只在内存中将三个 gamma 设为零，使用同一 19 张换背景图和同样的标准验证设置。没有重新训练，不重建其他层，不保存修改后的 checkpoint；输入权重 SHA256 在检查后保持不变。','',
        '|指标|分支开启|分支关闭|开启−关闭（百分点）|', '|---|---:|---:|---:|']
    on=overall['evidence_background']
    for kind in ['box','mask']:
        for metric in ['precision','recall','map50_95']:
            a,b=on[kind][metric],off[kind][metric]
            lines.append(f'|{kind} {metric}|{a:.8%}|{b:.8%}|{100*(a-b):+.8f}|')
    lines+=['','关闭后几乎不变，支持“新分支当前直接推理贡献极弱”。不能由此证明整个训练期间分支毫无作用：共享参数轨迹、样本分配以及数值变化仍可能影响最终参数。对照组与改进组之间的差异，也不能全部归为随机波动或全部归为模块。','',
        '## 4. 证据是否退化','',
        '|换背景层级|前景 mu 均值|前景空间标准差均值|背景 mu 均值|前景三个组平均权重|归一化权重熵|',
        '|---|---:|---:|---:|---|---:|']
    for level in [3,4,5]:
        a=next(r for r in summary['aggregate'] if (r['domain'],r['level'],r['region'])==('background',level,'foreground'))
        b=next(r for r in summary['aggregate'] if (r['domain'],r['level'],r['region'])==('background',level,'background'))
        weights=', '.join(f"{a[f'p{i}_mean']['mean']:.4f}" for i in [1,2,3])
        lines.append(f"|P{level}|{a['u_mean']['mean']:.6f}|{a['u_std']['mean']:.6f}|{b['u_mean']['mean']:.6f}|{weights}|{a['entropy_mean']['mean']:.6f}|")
    lines+=['','不是 mu 饱和到 0 或 1 的退化，而是接近固定门控、近均匀融合。不同域和前景/背景统计相似，未显示出强的内容自适应能力。均值相似不严格证明每个物体都不可区分，本次没有做对象级错误预测 AUROC。','',
        'softplus(0)≈0.693，若三个编码器输出都在零附近，mu≈1/(1+0.693)≈0.591；实测约 0.588–0.593，与这个近中性工作区相近。该推导解释数值形态，但本次未逐时刻追踪初始化到训练结束，不能直接声称权重完全没学。','',
        '可能的优化瓶颈：gamma 初始为零，新增分支参数第一步的梯度由 gamma 阻断；随后 gamma 很小，进一步缩小分支梯度。我们此前验证了梯度通路存在，但“梯度非零”不代表在与成熟主干相同的低学习率下能学到足够强的分支。该解释需新对照验证，不是已确定的唯一原因。','',
        '## 5. 类别改善与退化','',
        '以下 P/R 是 Ultralytics 标准评价工作点下的类别指标，两模型的选取工作点不必相同；不能当作固定 conf=0.10 的精确率/召回率。完整框与掩膜 P/R/AP 已保存为 class_changes.csv。低样本类别的波动应谨慎解释。','']
    for domain in ['background','lab','public']:
        lines += [f'### {domain}', '', '|类别|实例数|原版 mask AP50–95|改进版|AP 差（百分点）|mask P 差（百分点）|mask R 差（百分点）|', '|---|---:|---:|---:|---:|---:|---:|']
        for r in classes:
            if r['domain']!=domain:continue
            lines.append(f"|{r['class_name']}|{r['instances']}|{r['control_mask_map50_95']:.2%}|{r['evidence_mask_map50_95']:.2%}|{r['delta_mask_map50_95_pp']:+.3f}|{r['delta_mask_precision_pp']:+.3f}|{r['delta_mask_recall_pp']:+.3f}|")
        lines.append('')
    lines += ['换背景软塑料 AP 下降约 4.38 个百分点；混凝土、泡沫、木材、玻璃有提升。砖、瓷砖和纸板绝对表现仍低。原实验室玻璃下降约 1.60 个百分点且只有 5 个实例；公开域整体变化很小。没有出现主要类别召回与 mask AP 一致提高的结果。','',
        '## 6. 针对两个研究目标的调整决定','',
        '决定：不把当前版本当作已成功改进，不直接开始昂贵的从头全流程消融。当前实现有值得调整的具体依据：实际特征贡献极小，证据近常数，而且分类分支的位置并不直接改善掩膜表示。','',
        '建议分两步，避免同时更换多个模块后无法解释：','',
        '1. 先做学习能力修正的受控小实验：仍在分类路径，保持现有数据和预算，只改变残差幅度初始化（例如从 0 改为待验证的小非零值 0.05），原分支和新分支参数初始化规则记录清楚。先在验证集检查残差比、证据分布和指标，保留权重及性能回退机制。不把 0.05 说成理论最优，也不在测试权重上强行放大后当作训练结果。若采用分组学习率，应作为下一项单独对照，而非与幅度变化一起叠加。','',
        '2. 在确认分支能有效学习之后，再做位置消融：分类专用路径 vs 进入分类/回归/掩膜之前的共享特征路径。后者才有直接改变几何与掩膜表示的能力，但也可能伤害原有定位；仍保留残差，保持同样的模块容量和训练预算，分别验证，不直接认定共享路径必然更好。','',
        '证据权重近均匀可能也说明显式监督不足；若学习能力修正后仍近常数，应比较同容量普通多尺度融合，或放弃证据包装，不为了保留“不确定性”名称强行增加没有监督含义的损失。K=3 特征组不能直接使用 11 类 one-hot 分类监督。','',
        '迁移能力还依赖训练覆盖；结构修正不能凭空学到不存在的数据变化。若后续测试背景/光照增强，应与结构形成独立对照，先不混在当前门控修正中。使用已有训练图可以先做开发验证，不声称由此覆盖真实未见环境。','',
        '## 7. 后续验收指标','',
        '- 模型能力：同集合 mask mAP50–95、逐类 precision/recall、固定阈值及相同候选预算的类别无关框/掩膜召回、IoU≥0.75 掩膜覆盖、多余候选。',
        '- 跨环境：在公开、原实验室、换背景诊断上完整报告，同域不明显退化且跨环境收益可重复；最终迁移主张需要未用于设计的场景。',
        '- 模块有效性：残差有非微小实际贡献；证据随内容变化；分支关闭干预或等容量普通融合对照能显示增量价值。数值变化大本身不代表性能好。',
        '- 代价：新增参数、实测显存和 batch=1 推理时间，不能用训练时长替代推理速度。','',
        '## 产物','',
        '- [特征摘要与图像清单](../../artifacts/uncertainty_feature_probe_20260904/feature_summary.json)',
        '- [逐图逐层特征数据](../../artifacts/uncertainty_feature_probe_20260904/per_image_features.csv)',
        '- [全部类别 P/R/AP 对照](../../artifacts/uncertainty_feature_probe_20260904/class_changes.csv)',
        '- [临时关闭分支的指标](../../artifacts/uncertainty_feature_probe_20260904/branch_off_metrics/overall_metrics.json)','']
    dest=ROOT/'paper_experiments/docs/yolo_uncertainty_feature_diagnosis_20260904_zh.md'
    dest.write_text('\n'.join(lines),encoding='utf-8')
    print(dest)


if __name__=='__main__':main()
