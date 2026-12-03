"""Prepare missing full-label 10-class B; training is explicitly user-launched.

Stages: prepare (no torch/GPU), train, evaluate (public+lab test and report).
No historical checkpoints, datasets, or results are overwritten.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES

A = ROOT / 'outputs/yolo_runs/waste10_full_public/yolo11n_seg_A_full_seed0/weights/best.pt'
A_SHA = '7e11b2e44182f5e68a10c39bd86ded4383d9b84a0385217cdc709037c68ca3cc'
LAB = ROOT / 'datasets/waste10_lab_mineral_20260921_v1/data.yaml'
PUBLIC = ROOT / 'datasets/waste10_public_full_seqsplit_20260922_v1/data.yaml'
RUN = ROOT / 'outputs/yolo_runs/waste10_full_lab/model_b_full_mineral10_seed0'
OUT = ROOT / 'artifacts/waste10_full_B_supplement_20261013'
PROTOCOL = ROOT / 'paper_experiments/protocols/waste10_full_B_supplement_20261013.json'
REPORT = ROOT / 'paper_experiments/docs/waste10_full_B_cross_domain_results_20261013_zh.md'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def dataset_inventory(path):
    config = yaml.safe_load(path.read_text(encoding='utf-8'))
    names = config['names']
    names = [names[i] for i in range(len(names))] if isinstance(names, dict) else names
    if names != list(KNOWN_VISUAL_CLASSES):
        raise ValueError(f'Class order mismatch: {path}')
    base = Path(config.get('path', path.parent))
    if not base.is_absolute():
        base = (path.parent / base).resolve()
    result = {'yaml_sha256': sha(path), 'names': names, 'splits': {}}
    hashes = {}
    for split in ('train', 'val', 'test'):
        images_dir = base / config[split]
        images = sorted(p for p in images_dir.iterdir() if p.suffix.lower() in {'.jpg', '.jpeg', '.png', '.bmp', '.webp'})
        if not images:
            raise ValueError(f'Empty split: {images_dir}')
        digest = hashlib.sha256()
        raw_instances = 0
        hashes[split] = set()
        for image in images:
            relative = image.relative_to(base)
            label = base / 'labels' / split / image.with_suffix('.txt').name
            if not label.is_file():
                raise FileNotFoundError(label)
            image_hash = sha(image)
            hashes[split].add(image_hash)
            digest.update(f'{relative.as_posix()}|{image_hash}|{sha(label)}\n'.encode())
            for line in label.read_text(encoding='utf-8-sig').splitlines():
                if not line.strip():
                    continue
                values = line.split()
                class_id = int(values[0])
                if not 0 <= class_id < len(names) or len(values) < 7 or (len(values)-1) % 2:
                    raise ValueError(f'Invalid segmentation label: {label}')
                if not all(0 <= float(value) <= 1 for value in values[1:]):
                    raise ValueError(f'Invalid normalized coordinates: {label}')
                raw_instances += 1
        result['splits'][split] = dict(images=len(images), raw_label_rows=raw_instances,
                                       image_label_fingerprint=digest.hexdigest())
    for left, right in (('train', 'val'), ('train', 'test'), ('val', 'test')):
        if hashes[left] & hashes[right]:
            raise ValueError(f'Exact image leakage {left}/{right}: {path}')
    return result, hashes


def prepare():
    if sha(A) != A_SHA:
        raise ValueError('Current full-label A initialization hash mismatch')
    lab, lab_hashes = dataset_inventory(LAB)
    public, public_hashes = dataset_inventory(PUBLIC)
    if [lab['splits'][s]['images'] for s in ('train', 'val', 'test')] != [167, 36, 36]:
        raise ValueError('Unexpected lab split sizes')
    if public['splits']['test']['images'] != 838:
        raise ValueError('Unexpected public test size')
    if lab_hashes['train'] & (public_hashes['val'] | public_hashes['test']):
        raise ValueError('Lab train overlaps public evaluation images')
    protocol = dict(status='prepared; B not trained or evaluated by prepare',
                    initial_weights=str(A), initial_weights_sha256=A_SHA,
                    lab=lab, public=public, run=str(RUN),
                    training=dict(epochs=60, patience=60, imgsz=640, batch=4, workers=2,
                                  optimizer='AdamW', lr0=0.0001, lrf=0.1, seed=0,
                                  close_mosaic=10, save_period=5),
                    selection='training best.pt from lab val; neither test selects checkpoint',
                    evaluation='official segmentation validator, no size/border or additional mask-NMS filter',
                    budget_note='Same epochs and hyperparameters as C; fewer training entries and optimizer steps. Not an equal-compute replay ablation.')
    encoded = json.dumps(protocol, ensure_ascii=False, indent=2)
    PROTOCOL.parent.mkdir(parents=True, exist_ok=True)
    if PROTOCOL.exists() and PROTOCOL.read_text(encoding='utf-8') != encoded:
        raise ValueError('Prepared protocol changed; use a new experiment version')
    PROTOCOL.write_text(encoded, encoding='utf-8')
    print(json.dumps(protocol, ensure_ascii=False, indent=2), flush=True)
    return protocol


def run_script(script, arguments):
    subprocess.run([sys.executable, '-X', 'utf8', '-u', str(ROOT / script), *arguments],
                   cwd=ROOT, check=True)


def train(protocol):
    if RUN.exists():
        raise FileExistsError(f'Refusing overwrite or automatic renaming: {RUN}')
    import torch
    if not torch.cuda.is_available():
        raise RuntimeError('CUDA unavailable')
    free, total = torch.cuda.mem_get_info(0)
    print(f'GPU {torch.cuda.get_device_name(0)}; free {free/2**30:.2f} / total {total/2**30:.2f} GiB', flush=True)
    if free < 4 * 2**30:
        raise RuntimeError('Less than 4 GiB free VRAM; close GPU applications before training')
    args = ['--data', str(LAB), '--model', str(A), '--device', '0',
            '--project', str(RUN.parent), '--name', RUN.name]
    for key, value in protocol['training'].items():
        args += ['--' + key.replace('_', '-'), str(value)]
    run_script('scripts/yolo/train_yolo_seg.py', args)


def evaluate():
    weights = RUN / 'weights/best.pt'
    if not weights.is_file():
        raise FileNotFoundError(f'Full-label 10-class B has not been trained: {weights}')
    for domain, dataset in (('public', PUBLIC), ('lab', LAB)):
        target = OUT / f'{domain}_test'
        if target.exists():
            raise FileExistsError(f'Refusing overwrite of evaluation: {target}')
    from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
    prepare_ultralytics_runtime(ROOT)
    from ultralytics import YOLO
    model = YOLO(str(weights))
    if [model.names[i] for i in range(len(model.names))] != list(KNOWN_VISUAL_CLASSES):
        raise ValueError('B checkpoint class head mismatch')
    del model
    for domain, dataset in (('public', PUBLIC), ('lab', LAB)):
        run_script('scripts/yolo/evaluate_yolo_seg.py', ['--data', str(dataset), '--weights', str(weights),
                   '--out', str(OUT / f'{domain}_test'), '--split', 'test', '--imgsz', '640',
                   '--batch', '4', '--device', '0', '--workers', '2'])
    rows = []
    sources = [('A', 'public', 'waste10_full_A_seed0_test_20260923'),
               ('A', 'lab', 'waste10_full_A_seed0_lab_zeroshot_test_20260923'),
               ('B', 'public', 'waste10_full_B_supplement_20261013/public_test'),
               ('B', 'lab', 'waste10_full_B_supplement_20261013/lab_test'),
               ('C', 'public', 'waste10_full_C_final_test_20260923/public_test'),
               ('C', 'lab', 'waste10_full_C_final_test_20260923/lab_test')]
    for name, domain, folder in sources:
        metrics = load(ROOT / 'artifacts' / folder / 'overall_metrics.json')
        expected_yaml = sha(PUBLIC if domain == 'public' else LAB)
        if metrics['metadata']['data_yaml_sha256'] != expected_yaml:
            raise ValueError('Historical evaluation dataset YAML hash changed')
        if metrics['class_names'] != list(KNOWN_VISUAL_CLASSES):
            raise ValueError('Historical evaluation class order mismatch')
        rows.append(dict(model=name, domain=domain, metrics=metrics))
    (OUT / 'abc_comparison.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')
    lines = ['# 完整10类A/B/C跨域对照：补充模型B', '',
             'B仅使用实验室训练数据，从完整10类A初始化；以实验室val选定best.pt。公开test与实验室test只作固定权重评价。', '',
             '| 模型 | 测试域 | 图像数 | Mask P/% | Mask R/% | Mask mAP50/% | Mask mAP50–95/% |',
             '|---|---|---:|---:|---:|---:|---:|']
    for row in rows:
        metric = row['metrics']['overall']['mask']
        values = [100*metric[k] for k in ('precision', 'recall', 'map50', 'map50_95')]
        lines.append(f"| {row['model']} | {row['domain']} | {row['metrics']['image_count']} | " + ' | '.join(f'{v:.3f}' for v in values) + ' |')
    lookup = {(r['model'], r['domain']): r['metrics']['overall']['mask']['map50_95'] for r in rows}
    lines += ['', f"B相对A：公开域 {(lookup['B','public']-lookup['A','public'])*100:+.3f} 个百分点；实验室域 {(lookup['B','lab']-lookup['A','lab'])*100:+.3f} 个百分点。",
              f"C相对B：公开域 {(lookup['C','public']-lookup['B','public'])*100:+.3f} 个百分点；实验室域 {(lookup['C','lab']-lookup['B','lab'])*100:+.3f} 个百分点。", '',
              'B/C具有相同微调轮数与主要超参数，但训练条目数与优化步数不同。这是域适配策略比较，不是严格等计算量的单因素回放消融。实验室test无石膏板，mAP只平均有GT的9类；公开test平均10类。', '',
              f'B权重SHA-256：`{sha(weights)}`。', '',
              '逐类P/R/AP、混淆矩阵与预测示例见本补实验artifact内两域的标准评价产物。速度为batch=4评价分摊耗时，不是VLM或机器人闭环耗时。']
    REPORT.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(f'Results written: {REPORT}', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage', choices=['prepare', 'train', 'evaluate'], default='prepare')
    args = parser.parse_args()
    protocol = prepare()
    if args.stage == 'train':
        train(protocol)
    elif args.stage == 'evaluate':
        evaluate()
