"""Freeze source references/splits and build the evidence-backed AEI E0/E1 report."""
from pathlib import Path
import csv
import argparse
import hashlib
import json
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES
import yaml
import torch

OUT = ROOT / 'artifacts/aei_yolo_frontend_20260908'
METRICS = {
    'A': ['baseline_public_test_20260904', 'lab_labeled_before_20260904'],
    'B': ['aei_yolo_frontend_20260908/b_public_test', 'lab_model_b_test_20260904'],
    'C': ['model_c_mixed_evaluation_20260904/last_public_test', 'model_c_mixed_evaluation_20260904/last_lab_test'],
}
FROZEN = {'A': 'training_records/completed_baseline_20260904',
          'B': 'lab_model_b_test_20260904/frozen_model_b',
          'C': 'model_c_mixed_evaluation_20260904/frozen'}
DATASETS = {'public': 'waste11_public_nocdw_20260904_v1', 'lab': 'waste11_lab_20260904',
            'mixed': 'waste11_mixed_ft_20260904_v1', 'background_development': 'waste11_lab_background_test_20260904'}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def write_csv(path, rows):
    with path.open('w', newline='', encoding='utf-8-sig') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--resume-report', action='store_true', help='Reuse already completed E0 split snapshot after report-only failure')
    args_cli = parser.parse_args()
    e0 = OUT / 'e0_protocol'
    e0.mkdir(exist_ok=args_cli.resume_report)
    guide = Path('D:/浏览器下载内容/AEI_后续补充实验指南_Selective_YOLO_VLM_KG.md')
    if args_cli.resume_report:
        if sha(guide) != sha(e0 / 'source_guide.md'):
            raise ValueError('Source guide changed; do not overwrite the frozen E0 snapshot')
    else:
        shutil.copy2(guide, e0 / 'source_guide.md')
    environment = read(OUT / 'candidate_cache/protocol.json')
    environment['torch_cuda'] = torch.version.cuda
    dump(e0 / 'environment.json', environment)
    dump(e0 / 'class_mapping.json', dict(enumerate(KNOWN_VISUAL_CLASSES)))
    split_rows, dataset_summary = [], {}
    hash_cache = {}
    def cached_hash(path):
        if path not in hash_cache:
            hash_cache[path] = sha(path)
        return hash_cache[path]
    if args_cli.resume_report:
        dataset_summary = read(e0 / 'dataset_summary.json')
        if not (e0 / 'split_manifest.csv').is_file():
            raise FileNotFoundError('Completed E0 snapshot required for --resume-report')
    for domain, folder in ({} if args_cli.resume_report else DATASETS).items():
        directory = ROOT / 'datasets' / folder
        config = yaml.safe_load((directory / 'data.yaml').read_text(encoding='utf-8'))
        shutil.copy2(directory / 'data.yaml', e0 / f'{domain}_data.yaml')
        dataset_summary[domain] = {}
        for split in ('train', 'val', 'test'):
            if not config.get(split):
                continue
            source = Path(config[split])
            if not source.is_absolute():
                source = Path(config['path']) / source
            if source.suffix == '.txt':
                paths = [Path(s.strip()) for s in source.read_text(encoding='utf-8-sig').splitlines() if s.strip()]
            else:
                paths = sorted(p for p in source.iterdir() if p.suffix.lower() in ('.jpg', '.jpeg', '.png'))
            dataset_summary[domain][split] = dict(entries=len(paths), unique_paths=len(set(paths)))
            for index, image in enumerate(paths):
                label = Path(str(image).replace('\\images\\', '\\labels\\').replace('/images/', '/labels/')).with_suffix('.txt')
                if not label.is_file():
                    raise FileNotFoundError(label)
                split_rows.append(dict(dataset=domain, split=split, sampling_index=index,
                                       image=str(image.relative_to(ROOT)), label=str(label.relative_to(ROOT)),
                                       image_sha256=cached_hash(image), label_sha256=cached_hash(label)))
    if not args_cli.resume_report:
        write_csv(e0 / 'split_manifest.csv', split_rows)
        dump(e0 / 'dataset_summary.json', dataset_summary)
    training, metric_rows = {}, []
    for name, folder in FROZEN.items():
        directory = ROOT / 'artifacts' / folder
        args = yaml.safe_load((directory / 'args.yaml').read_text(encoding='utf-8'))
        history = list(csv.DictReader((directory / 'results.csv').open(encoding='utf-8-sig')))
        weights = directory / ('last.pt' if name == 'C' else 'weights/best.pt')
        training[name] = dict(weights=str(weights.relative_to(ROOT)), weights_sha256=sha(weights),
                              args_path=str((directory / 'args.yaml').relative_to(ROOT)), args_sha256=sha(directory / 'args.yaml'),
                              results_path=str((directory / 'results.csv').relative_to(ROOT)), results_sha256=sha(directory / 'results.csv'),
                              actual_epochs=len(history), arguments=args)
        for domain, relative in zip(('public', 'lab'), METRICS[name]):
            metric_path = ROOT / 'artifacts' / relative / 'overall_metrics.json'
            data = read(metric_path)
            if data['metadata']['weights_sha256'] != sha(weights):
                raise ValueError(f'Metrics/checkpoint mismatch: {metric_path}')
            per_class = list(csv.DictReader((metric_path.parent / 'per_class_metrics.csv').open(encoding='utf-8-sig')))
            present_classes = sum(int(row['instances']) > 0 for row in per_class)
            metric_rows.append(dict(model=name, domain=domain, images=data['image_count'],
                                   evaluated_classes=present_classes,
                                   box_recall=data['overall']['box']['recall'], mask_recall=data['overall']['mask']['recall'],
                                   mask_map50=data['overall']['mask']['map50'], mask_map50_95=data['overall']['mask']['map50_95'],
                                   source=str(metric_path.relative_to(ROOT)), source_sha256=sha(metric_path)))
    dump(e0 / 'training_protocols.json', training)
    write_csv(OUT / 'abc_metrics.csv', metric_rows)
    dump(OUT / 'frontend_selection.json', dict(selected_model='C', checkpoint=training['C'],
         state='E1 retained C; E2 physical RGB-D validation pending before final deployment freeze',
         kd='not run; optional per user guide; no claim that KD cannot improve',
         checkpoint_selection_source='artifacts/model_c_mixed_evaluation_20260904/selection.json',
         reason='Retain the guide-designated C; descriptive tests are not a new checkpoint selection search',
         guide_sha256=sha(guide), dataset_manifest_sha256=sha(e0 / 'split_manifest.csv'),
         routing_thresholds='unfitted; cache conf=0.05 is not Tp/Tr/Ta',
         predictor='wastekg.yolo.candidate_scores.CandidateScorePredictor',
         predictor_sha256=sha(ROOT / 'wastekg/yolo/candidate_scores.py')))
    timing = read(OUT / 'candidate_cache/timing_summary.json')
    table = '| 模型 | 公开框 R | 公开掩膜 R | 公开 mask mAP50–95 | 实验室框 R | 实验室掩膜 R | 实验室 mask mAP50–95 | 网络推理 ms/张 |\n|---|---:|---:|---:|---:|---:|---:|---:|\n'
    for name in METRICS:
        public, lab = [r for r in metric_rows if r['model'] == name]
        values = [public['box_recall'], public['mask_recall'], public['mask_map50_95'],
                  lab['box_recall'], lab['mask_recall'], lab['mask_map50_95']]
        table += '| ' + name + ' | ' + ' | '.join(f'{v*100:.2f}%' for v in values) + f' | {timing[name]["inference_ms"]:.2f} |\n'
    report = ROOT / 'paper_experiments/docs/aei_yolo_frontend_20260908_zh.md'
    text = report.read_text(encoding='utf-8')
    start, end = '<!-- ABC_TABLE -->', '<!-- /ABC_TABLE -->'
    text = text[:text.index(start)+len(start)] + '\n\n' + table + '\n' + text[text.index(end):]
    report.write_text(text, encoding='utf-8')
    print(table)
    print(json.dumps(dataset_summary, indent=2))


if __name__ == '__main__':
    main()
