"""Classification-only residual evidence calibration for the pinned YOLO11 runtime.

UA-FSCM-inspired adaptation, not an official UA-YOLO reproduction. Group evidence
controls feature fusion; it is not a calibrated material-error probability.
"""
from copy import deepcopy

import torch
from torch import nn
from torch.nn import functional as F
import ultralytics
from ultralytics.nn.modules.head import Segment
from ultralytics.nn.tasks import SegmentationModel
from ultralytics.models.yolo.segment.train import SegmentationTrainer


def check_runtime():
    if ultralytics.__version__ != '8.4.66':
        raise RuntimeError('This experimental head is verified with ultralytics 8.4.66 only.')


class EvidenceCalibration(nn.Module):
    """Three aligned context groups; zero-initialized residual amplitude."""
    def __init__(self, channels, width=32):
        super().__init__()
        if len(channels) != 3 or width < 1:
            raise ValueError('Expected P3/P4/P5 and a positive context width.')
        self.width = width
        self.project = nn.ModuleList(nn.Conv2d(c, width, 1, bias=False) for c in channels)
        self.context = nn.ModuleList(nn.Conv2d(3*width, 3*width, 1, bias=False) for _ in channels)
        self.evidence = nn.ModuleList(nn.Sequential(
            nn.Conv2d(3*width, 3*width, 3, padding=1, groups=3*width),
            nn.SiLU(), nn.Conv2d(3*width, 3, 1, groups=3)) for _ in channels)
        self.refine = nn.ModuleList(nn.Sequential(
            nn.Conv2d(width, width, 3, padding=1, groups=width, bias=False),
            nn.Conv2d(width, c, 1, bias=False)) for c in channels)
        self.amplitude = nn.Parameter(torch.zeros(3))

    def forward(self, features):
        projected = [p(x) for p, x in zip(self.project, features)]
        outputs = []
        for level, x in enumerate(features):
            aligned = [F.interpolate(z, size=x.shape[-2:], mode='nearest') for z in projected]
            context = self.context[level](torch.cat(aligned, 1))
            # FP32 evidence arithmetic avoids overflow in mixed-precision sums.
            alpha = F.softplus(self.evidence[level](context).float()) + 1.0
            strength = alpha.sum(1, keepdim=True)
            weights = alpha / strength
            uncertainty = 3.0 / strength
            groups = context.reshape(x.shape[0], 3, self.width, *x.shape[-2:])
            fused = (groups * weights.to(context.dtype).unsqueeze(2)).sum(1)
            correction = self.refine[level](fused * (1-uncertainty).to(context.dtype))
            outputs.append(x + self.amplitude[level].tanh().to(x.dtype) * correction)
        return outputs


class EvidenceSegment(Segment):
    def forward_head(self, x, box_head, cls_head, mask_head):
        if box_head is None or cls_head is None:
            raise RuntimeError('End-to-end/fused-head removal is not supported for this YOLO11 experiment.')
        calibrated = self.ua(x)
        bs = x[0].shape[0]
        return dict(
            boxes=torch.cat([box_head[i](x[i]).view(bs, 4*self.reg_max, -1) for i in range(self.nl)], -1),
            scores=torch.cat([cls_head[i](calibrated[i]).view(bs, self.nc, -1) for i in range(self.nl)], -1),
            mask_coefficient=torch.cat([mask_head[i](x[i]).view(bs, self.nm, -1) for i in range(self.nl)], -1),
            feats=x,
        )


class EvidenceSegmentationModel(SegmentationModel):
    def __init__(self, cfg, ch=3, nc=None, verbose=False, width=None):
        check_runtime()
        cfg = deepcopy(cfg)
        if not isinstance(cfg, dict):
            raise ValueError('Build from the existing model YAML dictionary, not a generic model name.')
        saved = cfg.get('wastekg_ua', {})
        width = int(width if width is not None else saved.get('width', 32))
        super().__init__(cfg=cfg, ch=ch, nc=nc, verbose=False)
        old = self.model[-1]
        if type(old) is not Segment or old.end2end or old.nl != 3 or old.nc != 11:
            raise ValueError('Expected a non-end2end, three-scale, 11-class Segment head.')
        channels = tuple(branch[0].conv.in_channels for branch in old.cv4)
        new = EvidenceSegment(old.nc, old.nm, old.npr, old.reg_max, False, channels)
        new.load_state_dict(old.state_dict(), strict=True)
        # Constructor defaults differ from Ultralytics initialize_weights().
        # These non-state-dict settings must also match the original head.
        original_modules = dict(old.named_modules())
        for name, module in new.named_modules():
            original = original_modules[name]
            if isinstance(module, nn.BatchNorm2d):
                module.eps, module.momentum = original.eps, original.momentum
            if hasattr(module, 'inplace'):
                module.inplace = original.inplace
        new.ua = EvidenceCalibration(channels, width)
        new.stride = old.stride.clone()
        new.i, new.f = old.i, old.f
        new.type = 'wastekg.yolo.uncertainty_seg.EvidenceSegment'
        new.np = sum(p.numel() for p in new.parameters())
        self.model[-1] = new
        self.yaml['wastekg_ua'] = dict(version=1, width=width, scope='classification_only')
        if verbose:
            self.info()

    def load(self, weights, verbose=True):
        """Refuse partial or shape-mismatched transfer of any pre-existing tensor."""
        source = weights['model'] if isinstance(weights, dict) else weights
        state = source.float().state_dict()
        target = self.state_dict()
        bad = [k for k, v in target.items() if '.ua.' not in k and (k not in state or state[k].shape != v.shape)]
        unexpected = [k for k in state if k not in target]
        if bad or unexpected:
            raise ValueError(f'Incompatible checkpoint: missing/mismatched={bad[:5]}, unexpected={unexpected[:5]}')
        result = self.load_state_dict(state, strict=False)
        if any('.ua.' not in k for k in result.missing_keys):
            raise ValueError('Unexpected missing baseline weights.')
        if verbose:
            print(f'Loaded {len(state)} tensors; initialized {len(result.missing_keys)} new calibration tensors.')


class EvidenceSegmentationTrainer(SegmentationTrainer):
    def get_model(self, cfg=None, weights=None, verbose=True):
        model = EvidenceSegmentationModel(cfg, ch=self.data['channels'], nc=self.data['nc'], verbose=verbose)
        if weights is not None:
            model.load(weights, verbose=verbose)
        return model
