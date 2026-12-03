"""Four controlled arms: baseline, shared fusion, background appearance, combined."""
import argparse
import hashlib
import json
import sys
from copy import deepcopy
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--variant',choices=['control','structure','background','combined'],default='structure')
    p.add_argument('--epochs',type=int,default=30)
    p.add_argument('--batch',type=int,default=4)
    p.add_argument('--workers',type=int,default=2)
    p.add_argument('--seed',type=int,default=0)
    p.add_argument('--name')
    args=p.parse_args();prepare_ultralytics_runtime(ROOT)
    import torch,ultralytics
    from ultralytics import YOLO
    from ultralytics.utils.torch_utils import init_seeds
    from wastekg.yolo.multiscale_seg import SharedFusionModel,SharedFusionTrainer
    from wastekg.yolo.background_appearance import BackgroundOnlyTrainer,FusionBackgroundTrainer,RECIPE
    from wastekg.yolo.uncertainty_seg import check_runtime
    check_runtime()
    if not torch.cuda.is_available():raise SystemExit('CUDA unavailable.')
    free,total=torch.cuda.mem_get_info(0)
    print(f'GPU {torch.cuda.get_device_name(0)}, free {free/2**30:.2f}/{total/2**30:.2f} GiB')
    if free<3*2**30:raise SystemExit('Close GPU applications: less than 3 GiB free.')
    weights=ROOT/'artifacts/model_c_mixed_evaluation_20260904/frozen/last.pt'
    data=ROOT/'datasets/waste11_mixed_ft_20260904_v1/data.yaml'
    initial_hash=hashlib.sha256(weights.read_bytes()).hexdigest()
    if initial_hash!='3fc8baa299d295735b3e8ea2b2d124523ca8dcd86ef272570ca2a8b2a8f058a9':
        raise SystemExit('Frozen mixed-model hash changed; audit initialization first.')
    project=ROOT/'outputs/yolo_runs/multiscale_background'
    name=args.name or f'{args.variant}_from_mixed_seed{args.seed}'
    if (project/name).exists():raise SystemExit('Output exists; use a new --name.')
    init_seeds(args.seed,deterministic=True)
    yolo=YOLO(str(weights));baseline=sum(p.numel() for p in yolo.model.parameters())
    if args.variant in ['structure','combined']:
        new=SharedFusionModel(yolo.model.yaml,nc=11);new.load(yolo.model)
        new.names=deepcopy(yolo.model.names);new.args=deepcopy(yolo.model.args);yolo.model=new
    config=dict(data=str(data),epochs=args.epochs,imgsz=640,batch=args.batch,device=0,workers=args.workers,
        seed=args.seed,optimizer='AdamW',lr0=.0001,lrf=.01,warmup_bias_lr=0.,patience=0,close_mosaic=10,
        cache=False,amp=True,deterministic=True,project=str(project),name=name,exist_ok=False,resume=False,
        save_period=5,copy_paste=0.,mixup=0.,cutmix=0.)
    manifest=dict(variant=args.variant,initialization=str(weights),initialization_sha256=initial_hash,
        data_yaml_sha256=hashlib.sha256(data.read_bytes()).hexdigest(),config=config,
        background_recipe=RECIPE if args.variant in ['background','combined'] else None,
        baseline_parameters=baseline,parameters=sum(p.numel() for p in yolo.model.parameters()),
        ultralytics=ultralytics.__version__,torch=torch.__version__,scope='YOLO only; original-background appearance variation; no copy-paste')
    def save_manifest(trainer):
        (trainer.save_dir/'experiment_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    yolo.add_callback('on_pretrain_routine_end',save_manifest)
    trainer={'structure':SharedFusionTrainer,'background':BackgroundOnlyTrainer,'combined':FusionBackgroundTrainer}.get(args.variant)
    yolo.train(trainer=trainer,**config)


if __name__=='__main__':main()
