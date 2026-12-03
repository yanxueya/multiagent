"""Write source-grounded A/B/C results after B training and both test evaluations."""
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'artifacts/waste10_full_B_supplement_20261013'
RUN = ROOT / 'outputs/yolo_runs/waste10_full_lab/model_b_full_mineral10_seed0'
REPORT = ROOT / 'paper_experiments/docs/waste10_full_B_cross_domain_results_20261013_zh.md'


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return [{k.strip(): v for k, v in row.items()} for row in csv.DictReader(stream)]


def percentage(value):
    return f'{100*float(value):.3f}' if value not in (None, '') else '—'


def main():
    rows = load(OUT / 'abc_comparison.json')
    lookup = {(r['model'], r['domain']): r['metrics'] for r in rows}
    training = read_csv(RUN / 'results.csv')
    if len(training) != 60 or int(training[-1]['epoch']) != 60:
        raise ValueError('Expected all 60 training epochs')
    best_row = max(training, key=lambda r: (float(r['metrics/mAP50-95(B)']) + float(r['metrics/mAP50-95(M)']), int(r['epoch'])))
    args = load(ROOT / 'paper_experiments/protocols/waste10_full_B_supplement_20261013.json')
    class_names = rows[0]['metrics']['class_names']
    classes = {}
    for name, domain in lookup:
        overall = lookup[name, domain]
        if overall['class_names'] != class_names or overall['metadata']['imgsz'] != 640 or overall['metadata']['batch'] != 4:
            raise ValueError('Comparison setting mismatch')
        for key in ('ultralytics_version', 'torch_version', 'data_yaml_sha256'):
            if overall['metadata'][key] != lookup['A', domain]['metadata'][key]:
                raise ValueError(f'Comparison metadata mismatch: {key}')
        source = Path(overall['metadata']['raw_ultralytics_output']).parents[1]
        entries = read_csv(source / 'per_class_metrics.csv')
        classes[name, domain] = {r['class_name']: r for r in entries}
        assert list(classes[name, domain]) == class_names
    counts = {}
    for domain in ('public', 'lab'):
        counts[domain] = sum(int(r['instances']) for r in classes['A', domain].values())
        for name in ('B', 'C'):
            if {k: v['instances'] for k, v in classes['A', domain].items()} != {k: v['instances'] for k, v in classes[name, domain].items()}:
                raise ValueError('Per-class GT counts differ')
    weights = RUN / 'weights/best.pt'
    weight_sha = hashlib.sha256(weights.read_bytes()).hexdigest()
    if weight_sha != lookup['B', 'public']['metadata']['weights_sha256'] or weight_sha != lookup['B', 'lab']['metadata']['weights_sha256']:
        raise ValueError('B test weights mismatch')
    lines = ['# 完整标注10类模型B训练与A/B/C跨域测试对照', '',
             '本补实验于2026-10-13执行。B从完整公开10类A初始化，仅使用实验室训练集微调。未调用VLM，不改变A/C、三阈值、类别映射或数据划分。下表均为正式实例分割评价器的test结果。', '',
             '## 1 训练及数据', '',
             f"实验室train/val/test为167/36/36张，原始实例为475/92/107。公开test为838张，评价器有效GT为{counts['public']}个。公开原始标签17689行经评价器原生重复清理后有效17684行；这与人为删除小物体不同。训练与测试保留小物体、边缘目标及细长目标。", '',
             'B采用YOLO11n-seg、640输入、batch=4、workers=2、AdamW、lr0=0.0001、lrf=0.1、seed=0、60轮；最后10轮关闭mosaic。权重由实验室val的训练fitness选定，test不参与权重选择。', '',
             f"实际完成{len(training)}轮，训练CSV累计时间{float(training[-1]['time']):.2f}秒。按CSV记录的Box与Mask mAP50–95之和，日志最大fitness位于第{best_row['epoch']}轮；该行实验室val Mask mAP50–95为{percentage(best_row['metrics/mAP50-95(M)'])}%。CSV数值经过舍入，日志峰值轮与文件内部最佳轮的精确关系应以训练保存记录为准。", '',
             f'最终B权重：`{weights}`；SHA-256：`{weight_sha}`。', '',
             '## 2 两域总体测试结果', '',
             '数值单位均为%；变化使用百分点。Mask指标评价类别与实例轮廓，Box指标单独列出，不能互相替代。']
    for domain, title in (('public', '公开test'), ('lab', '实验室test')):
        lines += ['', f'### {title}', '',
                  '| 模型 | 图像/GT | Box P | Box R | Box mAP50 | Box mAP50–95 | Mask P | Mask R | Mask mAP50 | Mask mAP50–95 |',
                  '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
        for name in ('A', 'B', 'C'):
            m = lookup[name, domain]
            values = [percentage(m['overall'][kind][metric]) for kind in ('box', 'mask') for metric in ('precision', 'recall', 'map50', 'map50_95')]
            lines.append(f"| {name} | {m['image_count']}/{counts[domain]} | " + ' | '.join(values) + ' |')
    lines += ['', '实验室test没有石膏板，AP平均覆盖9个有GT类别；公开test覆盖10类。实验室与公开域不是相同难度，也不能把两域mAP差当成单一环境因素的因果效应。', '',
              '## 3 逐类别掩膜结果', '']
    comparisons = []
    for domain, title in (('public', '公开test'), ('lab', '实验室test')):
        lines += [f'### {title}', '', '| 类别 | GT数 | A AP50–95/% | B AP50–95/% | C AP50–95/% | B−A/百分点 | C−B/百分点 |',
                  '|---|---:|---:|---:|---:|---:|---:|']
        for category in class_names:
            entries = [classes[name, domain][category] for name in ('A', 'B', 'C')]
            vals = [float(r['mask_map50_95']) if r['mask_map50_95'] else None for r in entries]
            evaluated = int(entries[0]['instances']) > 0
            ba = 100*(vals[1]-vals[0]) if evaluated else None
            cb = 100*(vals[2]-vals[1]) if evaluated else None
            lines.append(f"| {category} | {entries[0]['instances']} | " + ' | '.join(percentage(v) for v in vals) + f" | {ba:+.3f} | {cb:+.3f} |" if evaluated else f'| {category} | 0 | — | — | — | — | — |')
            comparisons.append(dict(domain=domain, category=category, gt=int(entries[0]['instances']), A=vals[0], B=vals[1], C=vals[2], B_minus_A_pp=ba, C_minus_B_pp=cb))
    maps = {(name, domain): lookup[name, domain]['overall']['mask']['map50_95'] for name, domain in lookup}
    lines += ['', '## 4 结果解释与论文可用段落', '',
              f"仅公开数据训练的A在公开test和实验室test上的Mask mAP50–95分别为{percentage(maps['A','public'])}%与{percentage(maps['A','lab'])}%。实验室单域微调B分别为{percentage(maps['B','public'])}%与{percentage(maps['B','lab'])}%；相对A，公开域变化{100*(maps['B','public']-maps['A','public']):+.3f}个百分点，实验室域变化{100*(maps['B','lab']-maps['A','lab']):+.3f}个百分点。混合适配C分别为{percentage(maps['C','public'])}%与{percentage(maps['C','lab'])}%；相对B，公开域变化{100*(maps['C','public']-maps['B','public']):+.3f}个百分点，实验室域变化{100*(maps['C','lab']-maps['B','lab']):+.3f}个百分点。", '',
              '以上差值直接描述固定划分、单次训练下的域适配结果。B/C微调轮数和主要超参数相同，但B每轮167条训练记录，C每轮668条；训练步数、实验室重复量和C权重选择过程并不完全相同。因此该表是实际适配策略比较，不是严格等计算量的单因素回放因果消融。', '',
              '本结果补齐了实验室单域适配的公开域表现。它用于说明后续稳定前端的选择，不用于证明VLM修复掩膜或提高模型结构能力；VLM只确认类别的实验仍需独立评价错误拦截、正确保留和接受精度。', '',
              '## 5 评价耗时', '', '| 测试域 | 模型 | 预处理/ms | 推理/ms | 后处理/ms | 三项合计/ms |', '|---|---|---:|---:|---:|---:|']
    for domain in ('public', 'lab'):
        for name in ('A', 'B', 'C'):
            speed = lookup[name, domain]['speed_ms']
            vals = [float(speed[k]) for k in ('preprocess', 'inference', 'postprocess')]
            lines.append(f'| {domain} | {name} | ' + ' | '.join(f'{v:.3f}' for v in vals + [sum(vals)]) + ' |')
    lines += ['', '速度是batch=4下评价器记录的每图分摊耗时，不包含完整磁盘读图、可视化、VLM网络请求或机械臂动作。不同日期的速度受系统负载影响，不把细小差异解释为网络加速收益。', '',
              '## 6 证据', '',
              '- 两域B总体与逐类指标：`artifacts/waste10_full_B_supplement_20261013/{public,lab}_test/`。',
              '- 总体比较：`artifacts/waste10_full_B_supplement_20261013/abc_comparison.json`。',
              '- 逐类比较：`artifacts/waste10_full_B_supplement_20261013/abc_per_class_comparison.json`。',
              '- 训练日志、曲线、best/last和定期权重：`outputs/yolo_runs/waste10_full_lab/model_b_full_mineral10_seed0/`。',
              '- 冻结初始权重、数据哈希与参数：`paper_experiments/protocols/waste10_full_B_supplement_20261013.json`。']
    REPORT.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    (OUT / 'abc_per_class_comparison.json').write_text(json.dumps(comparisons, ensure_ascii=False, indent=2), encoding='utf-8')
    (OUT / 'training_summary.json').write_text(json.dumps(dict(epochs=len(training), csv_time_s=float(training[-1]['time']), csv_best_fitness_row=best_row, weights_sha256=weight_sha), ensure_ascii=False, indent=2), encoding='utf-8')
    print(REPORT)


if __name__ == '__main__':
    main()
