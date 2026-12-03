"""Lightweight shared fusion inspired by PANet/BiFPN; no uncertainty claim."""
from copy import deepcopy
import math
import torch
from torch import nn
from torch.nn import functional as F
from ultralytics.nn.modules.head import Segment
from ultralytics.nn.tasks import SegmentationModel
from ultralytics.models.yolo.segment.train import SegmentationTrainer
from wastekg.yolo.uncertainty_seg import check_runtime


class SharedFusion(nn.Module):
    def __init__(self, channels, width=32):
        super().__init__()
        if len(channels)!=3 or width%4:
            raise ValueError('Three scales and width divisible by four required.')
        self.project=nn.ModuleList(nn.Sequential(nn.Conv2d(c,width,1,bias=False),nn.GroupNorm(4,width),nn.SiLU()) for c in channels)
        self.refine=nn.ModuleList(nn.Sequential(nn.Conv2d(width,width,3,padding=1,groups=width,bias=False),
            nn.GroupNorm(4,width),nn.SiLU(),nn.Conv2d(width,c,1,bias=False)) for c in channels)
        self.logits=nn.Parameter(torch.zeros(3,3))
        self.amplitude=nn.Parameter(torch.full((3,),math.atanh(.05)))

    def forward(self, xs):
        zs=[p(x) for p,x in zip(self.project,xs)]
        weights=self.logits.float().softmax(dim=1)
        ys=[]
        for l,x in enumerate(xs):
            aligned=[]
            for z in zs:
                if z.shape[-2:]==x.shape[-2:]:a=z
                elif z.shape[-2]>=x.shape[-2] and z.shape[-1]>=x.shape[-1]:
                    a=F.adaptive_avg_pool2d(z,x.shape[-2:])
                else:a=F.interpolate(z,size=x.shape[-2:],mode='nearest')
                aligned.append(a)
            fused=sum(weights[l,k].to(x.dtype)*a for k,a in enumerate(aligned))
            ys.append(x+self.amplitude[l].tanh().to(x.dtype)*self.refine[l](fused))
        return ys


class SharedFusionSegment(Segment):
    def forward(self, x):
        # Apply once before Segment.forward: box, cls, mask coefficients AND proto.
        return super().forward(self.fusion(x))


class SharedFusionModel(SegmentationModel):
    def __init__(self,cfg,ch=3,nc=None,verbose=False):
        check_runtime()
        cfg=deepcopy(cfg)
        if not isinstance(cfg,dict) or cfg.get('wastekg_ua'):
            raise ValueError('Use the original mixed-model YAML, not the evidence model.')
        width=int(cfg.get('wastekg_multiscale',{}).get('width',32))
        super().__init__(cfg=cfg,ch=ch,nc=nc,verbose=False)
        old=self.model[-1]
        if type(old) is not Segment or old.end2end or old.nl!=3 or old.nc!=11:
            raise ValueError('Requires the pinned 11-class three-scale YOLO11 Segment.')
        channels=tuple(branch[0].conv.in_channels for branch in old.cv4)
        new=SharedFusionSegment(old.nc,old.nm,old.npr,old.reg_max,False,channels)
        new.load_state_dict(old.state_dict())
        originals=dict(old.named_modules())
        for name,module in new.named_modules():
            if isinstance(module,nn.BatchNorm2d):module.eps,module.momentum=originals[name].eps,originals[name].momentum
            if hasattr(module,'inplace'):module.inplace=originals[name].inplace
        new.fusion=SharedFusion(channels,width)
        new.stride=old.stride.clone();new.i,new.f=old.i,old.f
        new.type='wastekg.yolo.multiscale_seg.SharedFusionSegment'
        new.np=sum(p.numel() for p in new.parameters())
        self.model[-1]=new
        self.yaml['wastekg_multiscale']=dict(version=1,width=width,scope='box_cls_mask_proto',initial_amplitude=.05)
        if verbose:self.info()

    def load(self,weights,verbose=True):
        source=weights['model'] if isinstance(weights,dict) else weights
        state=source.float().state_dict();target=self.state_dict()
        bad=[k for k,v in target.items() if '.fusion.' not in k and (k not in state or state[k].shape!=v.shape)]
        unexpected=[k for k in state if k not in target]
        if bad or unexpected:raise ValueError(f'Incompatible transfer: {bad[:3]}, {unexpected[:3]}')
        result=self.load_state_dict(state,strict=False)
        assert all('.fusion.' in k for k in result.missing_keys)
        if verbose:print(f'Loaded {len(state)} original tensors; initialized {len(result.missing_keys)} fusion tensors.')


class SharedFusionTrainer(SegmentationTrainer):
    def get_model(self,cfg=None,weights=None,verbose=True):
        model=SharedFusionModel(cfg,ch=self.data['channels'],nc=self.data['nc'],verbose=verbose)
        if weights is not None:model.load(weights,verbose=verbose)
        return model
