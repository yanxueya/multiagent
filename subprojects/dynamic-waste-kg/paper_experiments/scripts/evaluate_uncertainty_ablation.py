"""Freeze both validation-selected best checkpoints, evaluate without training."""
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
from ultralytics import YOLO
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES
from wastekg.yolo.evaluation import build_segmentation_evaluation_summary, write_evaluation_artifacts


def main():
    out = ROOT/'artifacts/uncertainty_ablation_evaluation_20260904'
    out.mkdir(exist_ok=False)
    manifests, selection = {}, {}
    for variant in ['control', 'evidence']:
        run = ROOT/'outputs/yolo_runs/uncertainty_adaptation'/f'{variant}_from_mixed_seed0'
        dest = out/'frozen'/variant
        dest.mkdir(parents=True)
        for name in ['args.yaml', 'results.csv', 'experiment_manifest.json']:
            shutil.copy2(run/name, dest/name)
        shutil.copy2(run/'weights/best.pt', dest/'best.pt')
        manifests[variant] = json.loads((dest/'experiment_manifest.json').read_text())
        rows = list(csv.DictReader((dest/'results.csv').open()))
        assert len(rows) == 30
        model = YOLO(str(dest/'best.pt')).model
        head = model.model[-1]
        assert hasattr(head, 'ua') == (variant == 'evidence')
        best = max(rows, key=lambda x: float(x['metrics/mAP50-95(M)']))
        selection[variant] = dict(weights_sha256=hashlib.sha256((dest/'best.pt').read_bytes()).hexdigest(),
            checkpoint='best.pt', head_type=type(head).__name__, epochs=len(rows),
            csv_training_seconds=float(rows[-1]['time']), peak_val_mask_epoch=int(best['epoch']),
            peak_val_mask_map5095=float(best['metrics/mAP50-95(M)']),
            gate=head.ua.amplitude.detach().tanh().tolist() if hasattr(head, 'ua') else None)
    for key in ['initialization_sha256', 'data_yaml_sha256']:
        assert manifests['control'][key] == manifests['evidence'][key]
    assert {k:v for k,v in manifests['control']['config'].items() if k!='name'} == {k:v for k,v in manifests['evidence']['config'].items() if k!='name'}
    selection['rule'] = 'Use each training run validation-selected best.pt; fixed before test evaluation. No test-based best/last selection.'
    (out/'selection.json').write_text(json.dumps(selection, indent=2), encoding='utf-8')
    domains = dict(background=('datasets/waste11_lab_background_test_20260904/data.yaml',19),
                   lab=('datasets/waste11_lab_20260904/data.yaml',36),
                   public=('datasets/waste11_public_nocdw_20260904_v1/data.yaml',831))
    progress = {}
    for variant in ['control','evidence']:
        weights = out/'frozen'/variant/'best.pt'
        for domain, (data, count) in domains.items():
            dest = out/f'{variant}_{domain}'
            print(f'START {variant} {domain}', flush=True)
            m = YOLO(str(weights)).val(data=str(ROOT/data), split='test', imgsz=640, batch=4,
                 device=0, workers=2, plots=True, project=str(dest), name='ultralytics', exist_ok=False)
            assert int(m.seen) == count if hasattr(m, 'seen') else True
            summary = build_segmentation_evaluation_summary(class_names=KNOWN_VISUAL_CLASSES,
                 box_metric=m.box, mask_metric=m.seg, class_instance_counts=m.nt_per_class,
                 speed_ms=m.speed, split='test', image_count=count)
            write_evaluation_artifacts(summary, dest, metadata=dict(weights_sha256=selection[variant]['weights_sha256'],
                 data_yaml=str(ROOT/data), imgsz=640, batch=4))
            progress[f'{variant}_{domain}'] = summary['overall']
            (out/'progress.json').write_text(json.dumps(progress, indent=2), encoding='utf-8')
            print('DONE '+json.dumps({f'{variant}_{domain}':summary['overall']}), flush=True)
        subprocess.run([sys.executable, str(ROOT/'paper_experiments/scripts/evaluate_background_localization.py'),
             '--imgsz','640','--min-conf','.05','--weights',str(weights),
             '--out',str(out/f'{variant}_localization')], cwd=ROOT, check=True)
    print('EVALUATION COMPLETE', flush=True)


if __name__ == '__main__':
    main()
