"""Freeze and evaluate the predeclared epoch-60 B/C checkpoints. No training."""
from pathlib import Path
import csv
import hashlib
import json
import shutil
import sys
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
prepare_ultralytics_runtime(ROOT)
from ultralytics import YOLO
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES
from wastekg.yolo.evaluation import build_segmentation_evaluation_summary, write_evaluation_artifacts

OUT = ROOT / 'artifacts/replay_bc60_evaluation_20260908'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')


def main():
    OUT.mkdir(exist_ok=False)
    audit = {}
    for group in ('b', 'c'):
        run = ROOT / f'outputs/yolo_runs/replay_kd_20260908_v1/{group}_e60_seed0'
        rows = list(csv.DictReader((run / 'results.csv').open(encoding='utf-8-sig')))
        kd = list(csv.DictReader((run / 'kd_diagnostics.csv').open(encoding='utf-8-sig')))
        args = yaml.safe_load((run / 'args.yaml').read_text(encoding='utf-8'))
        assert len(rows) == 60 and int(rows[-1]['epoch']) == 60 and len(kd) == 60
        assert args['epochs'] == 60 and args['patience'] == 0 and args['batch'] == 4
        assert all(int(row['batches']) == 251 for row in kd)
        frozen = OUT / group / 'frozen'
        frozen.mkdir(parents=True)
        for name in ('results.csv', 'args.yaml', 'kd_diagnostics.csv'):
            shutil.copy2(run / name, frozen / name)
        shutil.copy2(run / 'weights/last.pt', frozen / 'last.pt')
        audit[group] = dict(source=str(run), weights_sha256=sha(frozen / 'last.pt'),
            epochs=len(rows), seconds=float(rows[-1]['time']), args=args,
            last_validation=rows[-1], validation_at_epochs={str(i): rows[i-1] for i in (1, 20, 40, 50, 60)},
            mask_ap_peak=max(rows, key=lambda r: float(r['metrics/mAP50-95(M)'])),
            optimizer=kd[-1], total_batches=sum(int(r['batches']) for r in kd))
    excluded = {'data', 'name', 'save_dir'}
    differences = {k: [audit['b']['args'].get(k), audit['c']['args'].get(k)]
                   for k in set(audit['b']['args']) | set(audit['c']['args'])
                   if k not in excluded and audit['b']['args'].get(k) != audit['c']['args'].get(k)}
    assert not differences, differences
    dump(OUT / 'training_audit.json', audit)
    datasets = {'public': ('waste11_public_nocdw_20260904_v1', 831), 'lab': ('waste11_lab_20260904', 36)}
    combined = []
    for group in ('b', 'c'):
        weights = OUT / group / 'frozen/last.pt'
        for domain, (folder, count) in datasets.items():
            dest = OUT / group / (domain + '_test')
            data = ROOT / 'datasets' / folder / 'data.yaml'
            print(f'START {group} {domain}', flush=True)
            metrics = YOLO(str(weights)).val(data=str(data), split='test', imgsz=640, batch=4,
                device=0, workers=2, plots=True, project=str(dest), name='ultralytics', exist_ok=False)
            summary = build_segmentation_evaluation_summary(class_names=KNOWN_VISUAL_CLASSES,
                box_metric=metrics.box, mask_metric=metrics.seg, class_instance_counts=metrics.nt_per_class,
                speed_ms=metrics.speed, split='test', image_count=count)
            write_evaluation_artifacts(summary, dest, metadata=dict(weights_sha256=sha(weights),
                weights=str(weights), data_yaml=str(data), imgsz=640, batch=4,
                checkpoint_rule='predeclared last.pt after epoch 60; no test-based selection'))
            combined.append(dict(model=group.upper()+'-60', domain=domain, **summary['overall']))
            dump(OUT / 'summary.json', combined)
            print('DONE '+json.dumps(combined[-1]), flush=True)
    report = ['# 固定预算 B-60 / C-60 训练完成与分域测试\n',
              '本轮使用预先指定的第60轮 last.pt；B、C各完成60轮，未发现C-KD训练目录。重复执行B触发目录保护，无需删除或重训。\n',
              '## 训练核查\n',
              '|模型|实际轮数|累计batch|训练CSV耗时|优化器调用|AMP跳步|推定实际更新|\n|---|---:|---:|---:|---:|---:|---:|']
    for group, a in audit.items():
        calls = int(a['optimizer']['cumulative_optimizer_calls']); skips = int(a['optimizer']['cumulative_amp_skips'])
        report.append(f'|{group.upper()}-60|60|{a["total_batches"]}|{a["seconds"]/60:.2f} min|{calls}|{skips}|{calls-skips}|')
    report += ['\n两组除数据路径和运行名称外的保存参数一致。总采样与计划预算相同，但AMP跳步导致实际更新不完全相等；不可称为每次参数更新都严格相同。B为167图×6，C为501公开图＋167实验室图×3，每轮1002条目。\n',
               '## 分域测试结果\n',
               '|模型|测试域|框Recall|掩膜Recall|mask mAP50|mask mAP50–95|\n|---|---|---:|---:|---:|---:|']
    for row in combined:
        vals = [row['box']['recall'], row['mask']['recall'], row['mask']['map50'], row['mask']['map50_95']]
        report.append('|'+row['model']+'|'+row['domain']+'|'+'|'.join(f'{v*100:.2f}%' for v in vals)+'|')
    report += ['\n公开测试831张、实验室测试36张。R为原生类相关宏平均召回，不是忽略类别的候选召回；公开有11类、实验室有10类（无石膏板）。混合验证集72张的总体指标不得冒充实验室指标。\n',
               '## 验证曲线摘要\n', '|模型|epoch20 mask AP|epoch40|epoch50|epoch60|最高mask AP对应epoch|\n|---|---:|---:|---:|---:|---:|']
    for group, a in audit.items():
        values = [float(a['validation_at_epochs'][str(i)]['metrics/mAP50-95(M)'])*100 for i in (20, 40, 50, 60)]
        report.append('|'+group.upper()+'-60|'+'|'.join(f'{v:.2f}%' for v in values)+'|'+a['mask_ap_peak']['epoch']+'|')
    report += ['\n最高掩膜AP轮数不一定等于原生综合fitness选择的best；这里只描述曲线，不改选测试权重。\n',
               '## 下一步\n',
               'B、C已完成，不再重复输入其训练命令。下一步由用户运行C-KD；本轮没有启动训练。\n',
               '```powershell\n.\\.venv\\Scripts\\python.exe -u scripts/yolo/train_replay_kd.py --group C-KD --lambda-kd 0.25\n```\n',
               '现阶段只有单种子结果，不能据此声称蒸馏有效。C-KD完成后按相同last/分域口径比较；旧C与本轮C之间还改变了增强及训练预算，不能仅归因于增加epoch。测试集已被反复查看，后续最终泛化声明仍需要独立验证。\n',
               '原始数据与逐类指标：`artifacts/replay_bc60_evaluation_20260908/`，含冻结权重、training_audit.json、summary.json、每组公开/实验室overall_metrics.json和per_class_metrics.csv。']
    (ROOT / 'paper_experiments/docs/replay_bc60_results_20260908_zh.md').write_text('\n'.join(report), encoding='utf-8')


if __name__ == '__main__':
    main()
