"""User-launched, equal-budget B/C/C-KD training. --prepare-only never trains."""
from pathlib import Path
from functools import partial
import argparse
import hashlib
import json
import sys
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime

A = ROOT / 'artifacts/training_records/completed_baseline_20260904/weights/best.pt'
A_SHA = '5595b834388fa05ff2cf9a15f5913d043f1ad97db64af2a760b1647922f9a5bb'
DATA = ROOT / 'datasets/waste11_replay_kd_20260908_v1'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def store_once(path, text):
    if path.exists():
        if path.read_text(encoding='utf-8') != text:
            raise ValueError(f'Frozen protocol differs: {path}. Use a new experiment version.')
    else:
        path.write_text(text, encoding='utf-8')


def prepare():
    if sha(A) != A_SHA:
        raise ValueError('Frozen A hash mismatch')
    original = ROOT / 'datasets/waste11_mixed_ft_20260904_v1'
    c_paths = [Path(p) for p in (original / 'train.txt').read_text(encoding='utf-8-sig').splitlines() if p.strip()]
    public_dir = ROOT / 'datasets/waste11_public_nocdw_20260904_v1/images/train'
    lab_dir = ROOT / 'datasets/waste11_lab_20260904/images/train'
    public = sorted(set(p for p in c_paths if p.parent.resolve() == public_dir.resolve()))
    lab = sorted(set(p for p in c_paths if p.parent.resolve() == lab_dir.resolve()))
    if len(c_paths) != 1002 or len(public) != 501 or len(lab) != 167 or set(c_paths) != set(public + lab):
        raise ValueError('Unexpected mixed dataset membership')
    if any(c_paths.count(p) != 3 for p in lab) or any(c_paths.count(p) != 1 for p in public):
        raise ValueError('Unexpected replay multiplicities')
    val_paths = [Path(p) for p in (original / 'val.txt').read_text(encoding='utf-8-sig').splitlines() if p.strip()]
    if len(val_paths) != 72 or set(val_paths) & set(c_paths):
        raise ValueError('Invalid validation membership or path overlap')
    for p in public + lab + val_paths:
        label = Path(str(p).replace('\\images\\', '\\labels\\').replace('/images/', '/labels/')).with_suffix('.txt')
        if not p.is_file() or not label.is_file():
            raise FileNotFoundError(f'Missing image/label: {p}')
    DATA.mkdir(exist_ok=True)
    for name, paths in [('b_train', lab * 6), ('c_train', c_paths), ('val', val_paths)]:
        store_once(DATA / f'{name}.txt', ''.join(p.as_posix() + '\n' for p in paths))
    for name in ('b', 'c'):
        config = dict(path=DATA.as_posix(), train=(DATA / f'{name}_train.txt').as_posix(),
                      val=(DATA / 'val.txt').as_posix(), names=dict(enumerate(KNOWN_VISUAL_CLASSES)))
        store_once(DATA / f'{name}.yaml', yaml.safe_dump(config, sort_keys=False, allow_unicode=True))
    store_once(DATA / 'membership.json', json.dumps(dict(public=[p.as_posix() for p in public], lab=[p.as_posix() for p in lab]), indent=2))
    return public, lab


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--group', choices=['B', 'C', 'C-KD'], required=True)
    parser.add_argument('--lambda-kd', type=float, default=.25, help='Only used by C-KD; C/B always use zero')
    parser.add_argument('--seed', type=int, default=0)
    parser.add_argument('--prepare-only', action='store_true')
    args = parser.parse_args()
    if args.group == 'C-KD' and args.lambda_kd not in (.1, .25, .5, 1.):
        parser.error('This protocol allows lambda 0.1, 0.25, 0.5 or 1; use group C for lambda=0')
    public, lab = prepare()
    weight = args.lambda_kd if args.group == 'C-KD' else 0.
    run_name = f'{args.group.lower().replace("-", "_")}_e60_seed{args.seed}'
    if weight:
        run_name += f'_lambda{weight:g}'
    project = ROOT / 'outputs/yolo_runs/replay_kd_20260908_v1'
    options = dict(data=str(DATA / ('b.yaml' if args.group == 'B' else 'c.yaml')),
                   epochs=60, patience=0, imgsz=640, batch=4, nbs=64, device='0', workers=2,
                   optimizer='AdamW', lr0=.0001, lrf=.1, momentum=.937, weight_decay=.0005,
                   warmup_epochs=3., cos_lr=False, seed=args.seed, deterministic=True,
                   mosaic=0., mixup=0., copy_paste=0., cutmix=0., close_mosaic=0,
                   hsv_h=.015, hsv_s=.7, hsv_v=.4, translate=.1, scale=.5, fliplr=.5,
                   cache=False, amp=True, compile=False, rect=False, multi_scale=0.,
                   save=True, save_period=10, plots=True, val=True, resume=False,
                   project=str(project), name=run_name, exist_ok=False)
    protocol = dict(group=args.group, student_initialization=str(A), teacher=str(A), weights_sha256=A_SHA,
                    lambda_kd=weight, temperature=2., primary_checkpoint='last.pt after epoch 60',
                    entries_per_epoch=1002, batches_per_epoch=251,
                    note='B repeats 167 lab images 6 times; C/KD use identical 501 public + 167 lab x3',
                    train_options=options, data_sha256=sha(Path(options['data'])),
                    train_list_sha256=sha(DATA / ('b_train.txt' if args.group == 'B' else 'c_train.txt')),
                    val_list_sha256=sha(DATA / 'val.txt'),
                    kd_code_sha256=sha(ROOT / 'wastekg/yolo/replay_kd.py'))
    store_once(DATA / f'{run_name}_protocol.json', json.dumps(protocol, indent=2, ensure_ascii=False))
    if args.prepare_only:
        print(f'PREPARED ONLY: {DATA / (run_name + "_protocol.json")}\nNo training started.')
        return
    if (project / run_name).exists():
        raise FileExistsError('Run already exists; refusing silent overwrite/automatic renaming')
    prepare_ultralytics_runtime(ROOT)
    import torch
    from ultralytics import YOLO
    from wastekg.yolo.replay_kd import ReplayKDConfig, ReplayKDTrainer, canonical
    if not torch.cuda.is_available():
        raise RuntimeError('CUDA is unavailable; check the project virtual environment')
    free, total = torch.cuda.mem_get_info(0)
    print(f'GPU: {torch.cuda.get_device_name(0)}; free {free / 1024**3:.2f}/{total / 1024**3:.2f} GiB', flush=True)
    if free < 4 * 1024**3:
        raise RuntimeError('Less than 4 GiB free; close other GPU work before running one group at a time')
    config = ReplayKDConfig(str(A), frozenset(map(canonical, public)), frozenset(map(canonical, lab)), weight, 2.)
    trainer = partial(ReplayKDTrainer, kd_config=config)
    YOLO(str(A)).train(trainer=trainer, **options)


if __name__ == '__main__':
    main()
