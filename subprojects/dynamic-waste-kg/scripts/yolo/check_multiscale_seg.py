"""Synthetic backward and real loader checks; no optimizer or training loop."""
import json
import sys
import tempfile
import random
from pathlib import Path
from types import SimpleNamespace
import cv2
import numpy as np
import torch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
prepare_ultralytics_runtime(ROOT)
from ultralytics import YOLO
from ultralytics.cfg import DEFAULT_CFG_DICT
from ultralytics.data.utils import check_det_dataset
from ultralytics.data.build import build_dataloader
from wastekg.yolo.multiscale_seg import SharedFusionModel,SharedFusionTrainer
from wastekg.yolo.background_appearance import BackgroundOnlyTrainer,FusionBackgroundTrainer,perturb_background,BackgroundAppearanceDataset


def main():
    torch.manual_seed(0);torch.set_num_threads(4)
    out=ROOT/'artifacts/multiscale_background_check_20260904';out.mkdir(exist_ok=True)
    free,_=torch.cuda.mem_get_info(0)
    if free<3*2**30:raise RuntimeError('Insufficient free GPU memory.')
    base=YOLO(str(ROOT/'artifacts/model_c_mixed_evaluation_20260904/frozen/last.pt')).model.float().eval()
    model=SharedFusionModel(base.yaml,nc=11);model.load(base)
    model.names=base.names
    model.args=SimpleNamespace(**{**DEFAULT_CFG_DICT,**dict(base.args)})
    for k,v in base.state_dict().items():assert torch.equal(v,model.state_dict()[k]),k
    factory=object.__new__(SharedFusionTrainer);factory.data=dict(nc=11,channels=3)
    rebuilt=factory.get_model(cfg=model.yaml,weights=model,verbose=False)
    assert all(torch.equal(v,rebuilt.state_dict()[k]) for k,v in model.state_dict().items())
    del rebuilt
    base.cuda();model.cuda().eval()
    image=torch.rand(1,3,640,640,device='cuda')
    ratios=[]
    def hook(module,inputs,outputs):
        ratios.extend(float((y-x).norm()/x.norm()) for x,y in zip(inputs[0],outputs))
    handle=model.model[-1].fusion.register_forward_hook(hook)
    with torch.no_grad():
        _,a=base(image);_,b=model(image)
        assert all(not torch.equal(a[k],b[k]) for k in ['boxes','scores','mask_coefficient','proto'])
        handle.remove()
        gate=model.model[-1].fusion.amplitude.clone();model.model[-1].fusion.amplitude.zero_()
        _,zero=model(image)
        for k in ['boxes','scores','mask_coefficient','proto']:torch.testing.assert_close(a[k],zero[k],atol=0,rtol=0)
        model.model[-1].fusion.amplitude.copy_(gate)
    del a,b,zero,base
    model.train();torch.cuda.reset_peak_memory_stats()
    mask=torch.zeros(4,160,160,device='cuda');mask[:,48:112,48:112]=1
    batch=dict(img=image.repeat(4,1,1,1),batch_idx=torch.arange(4,device='cuda').float(),
        cls=torch.ones(4,1,device='cuda'),bboxes=torch.tensor([[.5,.5,.4,.4]],device='cuda').repeat(4,1),masks=mask)
    with torch.autocast('cuda'):
        loss,_=model(batch);loss=loss.sum()
    assert torch.isfinite(loss);loss.backward()
    fusion=model.model[-1].fusion
    assert all(p.grad is not None and torch.isfinite(p.grad).all() and p.grad.abs().sum()>0 for p in fusion.parameters())
    peak=torch.cuda.max_memory_allocated()/2**30
    model.zero_grad(set_to_none=True);model.eval().cpu();model.criterion=None
    with tempfile.TemporaryDirectory() as temp:
        ckpt=Path(temp)/'check.pt';torch.save(dict(model=model,train_args={'task':'segment'},epoch=-1),ckpt)
        loaded=YOLO(str(ckpt));assert isinstance(loaded.model,SharedFusionModel)
        assert len(loaded.predict(torch.zeros(1,3,640,640),device='cpu',verbose=False))==1
    data=check_det_dataset(str(ROOT/'datasets/waste11_mixed_ft_20260904_v1/data.yaml'))
    loader_report={}
    for cls in [BackgroundOnlyTrainer,FusionBackgroundTrainer]:
        trainer=object.__new__(cls);trainer.model=model;trainer.data=data
        trainer.args=SimpleNamespace(**{**DEFAULT_CFG_DICT,'task':'segment','imgsz':640,'cache':False,'workers':2,'copy_paste':0.,'mixup':0.,'cutmix':0.})
        train=trainer.build_dataset(data['train'],mode='train',batch=2)
        val=trainer.build_dataset(data['val'],mode='val',batch=2)
        assert isinstance(train,BackgroundAppearanceDataset) and not isinstance(val,BackgroundAppearanceDataset)
        assert train.augment and not val.augment
        loader=build_dataloader(train,batch=2,workers=2,shuffle=False)
        sample=next(iter(loader))
        assert sample['img'].shape==(2,3,640,640) and sample['masks'].shape[-2:]==(160,160)
        loader_report[cls.__name__]=dict(train_images=len(train),val_images=len(val),workers=2,batch_shape=list(sample['img'].shape))
        del loader
    # Preview real training image, not a test image, with no other augmentation.
    paths=Path(data['train']).read_text().splitlines()
    path=next(Path(p) for p in paths if 'lab_' in p and Path(p).is_file())
    label=Path(str(path).replace('/images/','/labels/').replace('\\images\\','\\labels\\')).with_suffix('.txt')
    image=cv2.imread(str(path));h,w=image.shape[:2]
    polys=[np.array(list(map(float,l.split()))[1:],np.float32).reshape(-1,2) for l in label.read_text().splitlines()]
    altered=perturb_background(image,polys,rng=random.Random(1))
    foreground=np.zeros((h,w),np.uint8)
    for poly in polys:cv2.fillPoly(foreground,[np.round(poly*[w,h]).astype(np.int32)],1)
    assert np.array_equal(image[foreground==1],altered[foreground==1])
    cv2.imwrite(str(out/'background_preview.jpg'),np.concatenate([image,altered],axis=1))
    report=dict(parameters=sum(p.numel() for p in model.parameters()),added_parameters=sum(p.numel() for p in fusion.parameters()),
        synthetic_initial_residual_ratios=ratios,peak_allocated_gib=peak,synthetic_loss=float(loss.detach().cpu()),
        checks=['full original tensor transfer','trainer rebuild','all four output paths change','zero amplitude recovers baseline',
                'batch4 AMP native segmentation backward, all fusion gradients nonzero','checkpoint reload/predict','real train loader workers2, val unaugmented',
                'real preview foreground pixels unchanged'],loader=loader_report,preview_source=str(path),training_started=False,optimizer_steps=0)
    (out/'verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2),flush=True)


if __name__=='__main__':main()
