"""CPU checks for classification-only residual isolation and gradient flow."""
import unittest
from pathlib import Path
import torch
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
prepare_ultralytics_runtime(Path(__file__).resolve().parents[1])
from wastekg.yolo.uncertainty_seg import EvidenceCalibration


class EvidenceCalibrationTests(unittest.TestCase):
    def test_identity_and_gradient_wakeup(self):
        torch.manual_seed(12)
        module = EvidenceCalibration((8, 16, 32), width=4)
        xs = [torch.randn(2, c, s, s) for c, s in [(8, 8), (16, 4), (32, 2)]]
        ys = module(xs)
        for x, y in zip(xs, ys):
            self.assertTrue(torch.equal(x, y))
        sum(y.square().mean() for y in ys).backward()
        self.assertTrue(torch.isfinite(module.amplitude.grad).all())
        self.assertGreater(module.amplitude.grad.abs().sum().item(), 0)
        module.zero_grad()
        with torch.no_grad():
            module.amplitude.fill_(.1)
        sum(y.square().mean() for y in module(xs)).backward()
        for group in (module.project, module.context, module.evidence, module.refine):
            self.assertGreater(sum(p.grad.abs().sum().item() for p in group.parameters()), 0)

    def test_invalid_scales(self):
        with self.assertRaises(ValueError):
            EvidenceCalibration((8, 16))


if __name__ == '__main__':
    unittest.main()
