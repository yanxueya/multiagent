"""No-training integration check: transfer, trainer rebuild, inference, loss and gradients."""
import json
import sys
import tempfile
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
prepare_ultralytics_runtime(ROOT)

import torch
from ultralytics import YOLO
from ultralytics.cfg import DEFAULT_CFG_DICT
from wastekg.yolo.uncertainty_seg import EvidenceSegmentationModel, EvidenceSegmentationTrainer


def main():
    torch.manual_seed(0)
    torch.set_num_threads(4)
    weights = ROOT/'artifacts/model_c_mixed_evaluation_20260904/frozen/last.pt'
    base = YOLO(str(weights)).model.float().eval()
    model = EvidenceSegmentationModel(base.yaml, nc=11)
    model.load(base)
    model.names = deepcopy(base.names)
    model.args = SimpleNamespace(**{**DEFAULT_CFG_DICT, **dict(base.args)})
    for k, v in base.state_dict().items():
        assert torch.equal(v, model.state_dict()[k]), k
    # Exercise exactly the custom trainer model factory, without starting a trainer.
    trainer = object.__new__(EvidenceSegmentationTrainer)
    trainer.data = dict(nc=11, channels=3)
    rebuilt = trainer.get_model(cfg=model.yaml, weights=model, verbose=False)
    assert isinstance(rebuilt, EvidenceSegmentationModel)
    assert all(torch.equal(v, rebuilt.state_dict()[k]) for k, v in model.state_dict().items())
    del rebuilt
    device = 'cuda:0' if torch.cuda.is_available() else 'cpu'
    if device.startswith('cuda'):
        free, total = torch.cuda.mem_get_info(0)
        if free < 3*2**30:
            raise RuntimeError('Insufficient free GPU memory for the integration check.')
        torch.cuda.reset_peak_memory_stats()
    base, model = base.to(device), model.to(device).eval()
    image = torch.rand(1, 3, 640, 640, device=device)
    with torch.no_grad():
        _, raw_base = base(image)
        _, raw_new = model(image)
        for key in ('boxes', 'scores', 'mask_coefficient', 'proto'):
            torch.testing.assert_close(raw_new[key], raw_base[key], atol=0, rtol=0)
        model.model[-1].ua.amplitude.fill_(.1)
        _, raw_active = model(image)
        for key in ('boxes', 'mask_coefficient', 'proto'):
            torch.testing.assert_close(raw_active[key], raw_base[key], atol=0, rtol=0)
        assert not torch.equal(raw_active['scores'], raw_base['scores'])
    del raw_base, raw_new, raw_active, base
    # Standard segmentation criterion with a synthetic box and mask. No optimizer exists.
    model.train()
    mask = torch.zeros(4, 160, 160, device=device)
    mask[:, 48:112, 48:112] = 1
    batch = dict(img=image.repeat(4, 1, 1, 1), batch_idx=torch.arange(4, device=device).float(),
                 cls=torch.ones(4, 1, device=device), bboxes=torch.tensor([[.5,.5,.4,.4]], device=device).repeat(4,1),
                 masks=mask)
    with torch.autocast(device_type='cuda', enabled=device.startswith('cuda')):
        loss, items = model(batch)
        scalar = loss.sum()
    assert torch.isfinite(scalar)
    scalar.backward()
    head = model.model[-1].ua
    gradients = {}
    for name, group in [('context', head.context), ('evidence', head.evidence), ('refine', head.refine)]:
        assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in group.parameters())
        gradients[name] = sum(p.grad.abs().sum().item() for p in group.parameters())
        assert gradients[name] > 0
    peak = torch.cuda.max_memory_allocated()/2**30 if device.startswith('cuda') else None
    model.zero_grad(set_to_none=True)
    model.eval().cpu()
    model.criterion = None
    with tempfile.TemporaryDirectory(dir=ROOT/'tmp' if (ROOT/'tmp').exists() else None) as temp:
        path = Path(temp)/'roundtrip.pt'
        torch.save(dict(model=model, train_args={'task':'segment'}, epoch=-1), path)
        wrapper = YOLO(str(path))
        loaded = wrapper.model
        assert isinstance(loaded, EvidenceSegmentationModel)
        assert torch.equal(loaded.model[-1].ua.amplitude, head.amplitude)
        predictions = wrapper.predict(torch.zeros(1, 3, 640, 640), device=device, verbose=False)
        assert len(predictions) == 1
    report = dict(initialization=str(weights), baseline_parameters=sum(p.numel() for p in model.parameters())-sum(p.numel() for p in head.parameters()),
                  total_parameters=sum(p.numel() for p in model.parameters()), added_parameters=sum(p.numel() for p in head.parameters()),
                  checks=['all original tensors transferred', 'custom trainer factory preserves architecture and weights',
                          '640 zero-gate prediction exactly matches base', 'active gate directly changes only classification output',
                          'batch4 AMP standard segmentation loss and finite nonzero branch gradients', 'YOLO checkpoint reload and predict'],
                  device=device, peak_allocated_gib=peak, synthetic_loss=float(scalar.detach().cpu()),
                  gradients=gradients, training_started=False, optimizer_steps=0,
                  note='Synthetic capacity check; not accuracy, speed or full-training memory measurement. Temporary nonzero gate used only in checker.')
    out = ROOT/'artifacts/uncertainty_structure_check_20260904'
    out.mkdir(parents=True, exist_ok=True)
    (out/'verification.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
