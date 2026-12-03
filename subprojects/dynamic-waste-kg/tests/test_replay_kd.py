"""Loss/gradient checks only: no optimizer step and no training loop."""
from pathlib import Path
from types import SimpleNamespace
import unittest
import torch
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime

ROOT = Path(__file__).resolve().parents[1]
prepare_ultralytics_runtime(ROOT)
from wastekg.yolo.replay_kd import ReplayKDConfig, PublicReplayKDLoss, bernoulli_kd, foreground_anchor_mask, canonical


class ReplayKDTests(unittest.TestCase):
    def test_bernoulli_kl_gradient_and_empty_foreground(self):
        s = torch.tensor([[[1., 2., -100.], [0., 1., 100.]], [[0., 1., 0.], [1., 2., 3.]]], requires_grad=True)
        t = torch.zeros_like(s, requires_grad=True)
        mask = torch.tensor([[True, False, True], [False, False, False]])
        loss = bernoulli_kd(s, t, mask)
        self.assertTrue(torch.isfinite(loss).all())
        self.assertGreater(loss[0].item(), 0)
        self.assertEqual(loss[1].item(), 0)
        loss.sum().backward()
        self.assertIsNone(t.grad)
        self.assertTrue((s.grad[1] == 0).all())
        self.assertTrue((s.grad[0, :, 1] == 0).all())
        torch.testing.assert_close(bernoulli_kd(s.detach(), s.detach(), mask), torch.zeros(2), atol=1e-6, rtol=0)

    def test_anchor_geometry(self):
        preds = dict(scores=torch.zeros(2, 11, 4), feats=[torch.zeros(2, 4, 2, 2)])
        batch = dict(img=torch.zeros(2, 3, 16, 16), bboxes=torch.tensor([[.25, .25, .4, .4]]), batch_idx=torch.tensor([0.]))
        mask = foreground_anchor_mask(preds, batch, torch.tensor([8.]))
        self.assertEqual(mask.tolist(), [[True, False, False, False], [False, False, False, False]])

    def test_public_only_and_zero_lambda_exact_control(self):
        student = torch.ones(2, 11, 4, requires_grad=True)
        preds = dict(scores=student, feats=[torch.zeros(2, 4, 2, 2)])
        batch = dict(img=torch.zeros(2, 3, 16, 16), bboxes=torch.tensor([[.5, .5, 1., 1.], [.5, .5, 1., 1.]]),
                     batch_idx=torch.tensor([0., 1.]), im_file=['public.jpg', 'lab.jpg'])
        teacher_calls = []
        def teacher(images):
            teacher_calls.append(len(images))
            return None, dict(scores=torch.zeros(len(images), 11, 4), feats=[torch.zeros(len(images), 4, 2, 2)])
        native = torch.arange(5.).requires_grad_()
        supervised = lambda p, b: (native, native.detach())
        config = ReplayKDConfig('', frozenset([canonical('public.jpg')]), frozenset([canonical('lab.jpg')]))
        loss_fn = PublicReplayKDLoss(supervised, teacher, config, torch.tensor([8.]))
        total, items = loss_fn(preds, batch)
        torch.testing.assert_close(items, native.detach(), rtol=0, atol=0)
        (total.sum() - native.sum()).backward()
        self.assertEqual(teacher_calls, [1])
        self.assertTrue((student.grad[0] != 0).any())
        self.assertTrue((student.grad[1] == 0).all())
        zero = ReplayKDConfig('', config.public_images, config.lab_images, 0.)
        result, _ = PublicReplayKDLoss(supervised, None, zero, torch.tensor([8.]))(preds, batch)
        torch.testing.assert_close(result, native, rtol=0, atol=0)
        lab_batch = dict(batch, im_file=['lab.jpg', 'lab.jpg'])
        lab_loss, _ = loss_fn(preds, lab_batch)
        torch.testing.assert_close(lab_loss, native, rtol=0, atol=0)
        self.assertEqual(teacher_calls, [1])

    def test_native_model_and_ema_integration_without_updates(self):
        from copy import deepcopy
        from ultralytics import YOLO
        from ultralytics.cfg import get_cfg
        from ultralytics.utils.torch_utils import ModelEMA
        old_threads = torch.get_num_threads()
        torch.set_num_threads(2)
        try:
            model = YOLO(str(ROOT / 'artifacts/training_records/completed_baseline_20260904/weights/best.pt')).model.float()
            teacher = deepcopy(model).eval().requires_grad_(False)
            model.args = get_cfg()
            model.requires_grad_(True).train()
            ema = ModelEMA(model)
            base = model.init_criterion()
            config = ReplayKDConfig('', frozenset([canonical('public.jpg')]), frozenset([canonical('lab.jpg')]))
            wrapper = PublicReplayKDLoss(base, teacher, config, model.stride)
            model.criterion = wrapper
            batch = dict(img=torch.rand(2, 3, 64, 64), bboxes=torch.tensor([[.5, .5, .5, .5], [.5, .5, .5, .5]]),
                         batch_idx=torch.tensor([0., 1.]), cls=torch.tensor([[0.], [1.]]),
                         masks=torch.ones(2, 16, 16), im_file=['public.jpg', 'lab.jpg'])
            state = {k: v.clone() for k, v in teacher.state_dict().items()}
            loss, items = model(batch)
            self.assertEqual(loss.shape, torch.Size([5]))
            self.assertTrue(torch.isfinite(loss).all())
            loss.sum().backward()
            self.assertTrue(any(p.grad is not None for p in model.parameters()))
            self.assertTrue(all(p.grad is None for p in teacher.parameters()))
            for key, value in teacher.state_dict().items():
                torch.testing.assert_close(value, state[key], rtol=0, atol=0)
            self.assertNotIsInstance(getattr(ema.ema, 'criterion', None), PublicReplayKDLoss)
            self.assertFalse(any('teacher' in key for key in model.state_dict()))
            ema.ema.eval()
            with torch.no_grad():
                validation_loss, validation_items = ema.ema.loss(batch)
            self.assertEqual(validation_items.shape, items.shape)
            self.assertNotIsInstance(ema.ema.criterion, PublicReplayKDLoss)
        finally:
            torch.set_num_threads(old_threads)


if __name__ == '__main__':
    unittest.main()
