"""User-launched fresh adaptation runs from the frozen mixed-data model."""
import argparse
import hashlib
import json
import sys
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--variant', choices=['evidence', 'control'], default='evidence')
    p.add_argument('--weights', type=Path, default=ROOT/'artifacts/model_c_mixed_evaluation_20260904/frozen/last.pt')
    p.add_argument('--data', type=Path, default=ROOT/'datasets/waste11_mixed_ft_20260904_v1/data.yaml')
    p.add_argument('--epochs', type=int, default=30)
    p.add_argument('--batch', type=int, default=4)
    p.add_argument('--workers', type=int, default=2)
    p.add_argument('--seed', type=int, default=0)
    p.add_argument('--name', default=None)
    args = p.parse_args()
    prepare_ultralytics_runtime(ROOT)
    import torch
    import ultralytics
    from ultralytics import YOLO
    from ultralytics.utils.torch_utils import init_seeds
    from wastekg.yolo.uncertainty_seg import EvidenceSegmentationModel, EvidenceSegmentationTrainer, check_runtime
    check_runtime()
    if not torch.cuda.is_available():
        raise SystemExit('CUDA unavailable. Use the project CUDA environment.')
    free, total = torch.cuda.mem_get_info(0)
    print(f'GPU: {torch.cuda.get_device_name(0)}; free {free/2**30:.2f}/{total/2**30:.2f} GiB')
    if free < 3*2**30:
        raise SystemExit('Less than 3 GiB free. Close GPU applications before training.')
    weights, data = args.weights.resolve(), args.data.resolve()
    if not weights.is_file() or not data.is_file():
        raise SystemExit('Missing checkpoint or dataset YAML.')
    name = args.name or f'{args.variant}_from_mixed_seed{args.seed}'
    project = ROOT/'outputs/yolo_runs/uncertainty_adaptation'
    run = project/name
    if run.exists():
        raise SystemExit('Output already exists; use a new --name. Never overwrite an earlier run.')
    init_seeds(args.seed, deterministic=True)
    model = YOLO(str(weights))
    if model.model.yaml.get('wastekg_ua'):
        raise SystemExit('Use the original frozen mixed model for both arms, not an adapted checkpoint.')
    baseline_parameters = sum(p.numel() for p in model.model.parameters())
    if args.variant == 'evidence':
        adapted = EvidenceSegmentationModel(deepcopy(model.model.yaml), nc=11, width=32)
        adapted.load(model.model)
        adapted.names = deepcopy(model.model.names)
        adapted.args = deepcopy(model.model.args)
        model.model = adapted
    config = dict(data=str(data), epochs=args.epochs, imgsz=640, batch=args.batch, device=0,
                  workers=args.workers, seed=args.seed, optimizer='AdamW', lr0=.0001, lrf=.01,
                  warmup_bias_lr=0.0,
                  patience=0, close_mosaic=10, cache=False, amp=True, deterministic=True,
                  project=str(project), name=name, exist_ok=False, resume=False, save_period=5)
    manifest = dict(variant=args.variant, initialization=str(weights),
        initialization_sha256=hashlib.sha256(weights.read_bytes()).hexdigest(),
        data_yaml_sha256=hashlib.sha256(data.read_bytes()).hexdigest(),
        baseline_parameters=baseline_parameters, parameters=sum(p.numel() for p in model.model.parameters()),
        ultralytics=ultralytics.__version__, torch=torch.__version__, config=config,
        scope='YOLO only; group evidence is not a calibrated classification probability')
    def save_manifest(trainer):
        (trainer.save_dir/'experiment_manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    model.add_callback('on_pretrain_routine_end', save_manifest)
    if args.variant == 'evidence':
        model.train(trainer=EvidenceSegmentationTrainer, **config)
    else:
        model.train(**config)


if __name__ == '__main__':
    main()
