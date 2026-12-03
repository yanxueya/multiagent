"""Freeze validation-selected structure weights and evaluate; never train."""
import csv
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
prepare_ultralytics_runtime(ROOT)
import yaml
from ultralytics import YOLO
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES
from wastekg.yolo.evaluation import build_segmentation_evaluation_summary, write_evaluation_artifacts


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    out = ROOT/'artifacts/multiscale_structure_evaluation_20260904'
    old = ROOT/'artifacts/uncertainty_ablation_evaluation_20260904'
    run = ROOT/'outputs/yolo_runs/multiscale_background/structure_from_mixed_seed0'
    manifest = json.loads((run/'experiment_manifest.json').read_text())
    control = json.loads((old/'frozen/control/experiment_manifest.json').read_text())
    for key in ['initialization_sha256', 'data_yaml_sha256', 'ultralytics', 'torch']:
        assert manifest[key] == control[key], key
    assert digest(Path(manifest['config']['data'])) == manifest['data_yaml_sha256']
    a = yaml.safe_load((run/'args.yaml').read_text())
    b = yaml.safe_load((old/'frozen/control/args.yaml').read_text())
    differences = {k: [b.get(k), a.get(k)] for k in a.keys() | b.keys() if a.get(k) != b.get(k)}
    assert set(differences) <= {'model', 'project', 'name', 'save_dir'}, differences
    old_selection = json.loads((old/'selection.json').read_text())['control']
    assert digest(old/'frozen/control/best.pt') == old_selection['weights_sha256']
    out.mkdir(exist_ok=False)
    frozen = out/'frozen'
    frozen.mkdir()
    for name in ['args.yaml', 'results.csv', 'experiment_manifest.json']:
        shutil.copy2(run/name, frozen/name)
    shutil.copy2(run/'weights/best.pt', frozen/'best.pt')
    weights = frozen/'best.pt'
    model = YOLO(str(weights)).model
    head = model.model[-1]
    assert type(head).__name__ == 'SharedFusionSegment'
    rows = list(csv.DictReader((frozen/'results.csv').open()))
    assert len(rows) == 30 and int(rows[-1]['epoch']) == 30
    best = max(rows, key=lambda r: float(r['metrics/mAP50-95(M)']))
    fitness_best = max(rows, key=lambda r: float(r['metrics/mAP50-95(B)']) + float(r['metrics/mAP50-95(M)']))
    selection = dict(rule='Training validation-selected best.pt frozen before test; no test checkpoint selection.',
        weights_sha256=digest(weights), head_type=type(head).__name__, epochs=len(rows),
        csv_training_seconds=float(rows[-1]['time']), peak_val_mask_epoch=int(best['epoch']),
        peak_val_mask_map5095=float(best['metrics/mAP50-95(M)']),
        native_fitness_rule='box mAP50-95 + mask mAP50-95',
        csv_native_fitness_epoch=int(fitness_best['epoch']),
        amplitude=head.fusion.amplitude.detach().tanh().tolist(),
        scale_weights=head.fusion.logits.detach().softmax(1).tolist(),
        parameters=sum(p.numel() for p in model.parameters()),
        control_reused_from=str(old), control=old_selection, args_differences=differences)
    (out/'selection.json').write_text(json.dumps(selection, indent=2), encoding='utf-8')
    print(json.dumps(selection, indent=2), flush=True)
    domains = dict(background=('waste11_lab_background_test_20260904', 19),
                   lab=('waste11_lab_20260904', 36), public=('waste11_public_nocdw_20260904_v1', 831))
    progress = {}
    for domain, (dataset, count) in domains.items():
        data = ROOT/'datasets'/dataset/'data.yaml'
        dest = out/f'structure_{domain}'
        m = YOLO(str(weights)).val(data=str(data), split='test', imgsz=640, batch=4,
            device=0, workers=2, plots=True, project=str(dest), name='ultralytics', exist_ok=False)
        summary = build_segmentation_evaluation_summary(class_names=KNOWN_VISUAL_CLASSES,
            box_metric=m.box, mask_metric=m.seg, class_instance_counts=m.nt_per_class,
            speed_ms=m.speed, split='test', image_count=count)
        write_evaluation_artifacts(summary, dest, metadata=dict(weights_sha256=selection['weights_sha256'],
            data_yaml=str(data), imgsz=640, batch=4))
        previous = json.loads((old/f'control_{domain}/overall_metrics.json').read_text())
        assert previous['metadata']['weights_sha256'] == old_selection['weights_sha256']
        progress[domain] = dict(structure=summary['overall'], control=previous['overall'])
        (out/'progress.json').write_text(json.dumps(progress, indent=2), encoding='utf-8')
        print('DONE '+json.dumps({domain: progress[domain]}), flush=True)
    subprocess.run([sys.executable, str(ROOT/'paper_experiments/scripts/evaluate_background_localization.py'),
        '--weights', str(weights), '--out', str(out/'structure_localization'), '--imgsz', '640', '--min-conf', '.05'],
        cwd=ROOT, check=True)
    new = json.loads((out/'structure_localization/results.json').read_text())
    prior = json.loads((old/'control_localization/results.json').read_text())
    hashes = lambda obj: [(r['file'], r['image_sha256'], r['label_sha256']) for r in obj['records']]
    assert hashes(new) == hashes(prior)
    print('EVALUATION COMPLETE; background image/label hashes match control.', flush=True)


if __name__ == '__main__':
    main()
