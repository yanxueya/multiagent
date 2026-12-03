"""Public-only classification distillation; student/checkpoints stay native YOLO11.

The trainer installs the loss after EMA creation; the frozen teacher lives only
in this training criterion, not in student parameters or EMA checkpoints.
"""
from dataclasses import dataclass
from pathlib import Path
import csv
import torch
from torch.nn import functional as F
import ultralytics
from ultralytics import YOLO
from ultralytics.models.yolo.segment.train import SegmentationTrainer
from ultralytics.utils.torch_utils import unwrap_model


@dataclass(frozen=True)
class ReplayKDConfig:
    teacher_path: str
    public_images: frozenset[str]
    lab_images: frozenset[str]
    weight: float = .25
    temperature: float = 2.


def canonical(path):
    return str(Path(path).resolve()).casefold()


def foreground_anchor_mask(preds, batch, strides):
    """Anchor centres inside the union of transformed GT boxes; no teacher threshold."""
    height, width = batch['img'].shape[-2:]
    device = preds['scores'].device
    centres = []
    for feature, stride in zip(preds['feats'], strides):
        h, w = feature.shape[-2:]
        y, x = torch.meshgrid(torch.arange(h, device=device), torch.arange(w, device=device), indexing='ij')
        centres.append(torch.stack(((x.flatten() + .5) * stride / width,
                                    (y.flatten() + .5) * stride / height), dim=-1))
    centres = torch.cat(centres)
    if centres.shape[0] != preds['scores'].shape[-1]:
        raise ValueError('Feature grid and class logits disagree')
    boxes = batch['bboxes']
    xy1, xy2 = boxes[:, :2] - boxes[:, 2:] / 2, boxes[:, :2] + boxes[:, 2:] / 2
    mask = torch.zeros((batch['img'].shape[0], len(centres)), dtype=torch.bool, device=device)
    for i in range(len(mask)):
        selected = batch['batch_idx'].reshape(-1).long() == i
        if selected.any():
            inside = ((centres[:, None, :] >= xy1[selected]) & (centres[:, None, :] <= xy2[selected])).all(-1)
            mask[i] = inside.any(-1)
    return mask


def bernoulli_kd(student, teacher, foreground, temperature=2.):
    """Per-image mean Bernoulli KL over foreground anchors and all classes.

    Tensor layout B,C,A. Empty images contribute zero, not NaN. Teacher is detached.
    No softmax is applied across independent sigmoid classes.
    """
    if temperature <= 0 or student.shape != teacher.shape or foreground.shape != (student.shape[0], student.shape[2]):
        raise ValueError('Invalid temperature or unaligned KD tensors')
    s, t = student.float() / temperature, teacher.detach().float() / temperature
    p = t.sigmoid()
    divergence = p * (F.logsigmoid(t) - F.logsigmoid(s)) + (1 - p) * (F.logsigmoid(-t) - F.logsigmoid(-s))
    per_anchor = divergence.mean(1) * foreground
    return temperature**2 * per_anchor.sum(1) / foreground.sum(1).clamp_min(1)


class PublicReplayKDLoss:
    def __init__(self, supervised, teacher, config, strides):
        self.supervised, self.teacher, self.config, self.strides = supervised, teacher, config, strides
        self.rows = []

    def __call__(self, preds, batch):
        native_loss, native_items = self.supervised(preds, batch)
        raw = preds[1] if isinstance(preds, tuple) else preds
        batch_size = batch['img'].shape[0]
        paths = [canonical(p) for p in batch['im_file']]
        if any(p not in self.config.public_images | self.config.lab_images for p in paths):
            raise ValueError('Training image outside the frozen public/lab membership lists')
        indices = [i for i, path in enumerate(paths) if path in self.config.public_images]
        kd = raw['scores'].sum() * 0.
        anchor_count = 0
        if self.config.weight > 0 and indices:
            mask = foreground_anchor_mask(raw, batch, self.strides)[indices]
            anchor_count = int(mask.sum().item())
            # Both networks see the exact same augmented, normalized pixels.
            with torch.no_grad(), torch.autocast(device_type=batch['img'].device.type, enabled=False):
                teacher_raw = self.teacher(batch['img'][indices].float())[1]
            if [x.shape[-2:] for x in teacher_raw['feats']] != [x.shape[-2:] for x in raw['feats']]:
                raise ValueError('Teacher/student feature grids differ')
            kd = bernoulli_kd(raw['scores'][indices], teacher_raw['scores'], mask, self.config.temperature).sum() / batch_size
        # Native Ultralytics returns its supervised loss vector multiplied by B.
        total = native_loss.clone()
        total[2] = total[2] + batch_size * self.config.weight * kd
        self.rows.append((float(kd.detach()), float(self.config.weight * kd.detach()),
                          float(native_loss.detach().sum() / batch_size), len(indices), anchor_count))
        # Keep the native five logged components purely supervised; KD gets a sidecar CSV.
        return total, native_items


class ReplayKDTrainer(SegmentationTrainer):
    def __init__(self, *args, kd_config, **kwargs):
        if ultralytics.__version__ != '8.4.66':
            raise RuntimeError('ReplayKDTrainer requires the pinned Ultralytics 8.4.66')
        if kd_config.weight < 0 or kd_config.temperature <= 0 or kd_config.public_images & kd_config.lab_images:
            raise ValueError('Invalid KD configuration or overlapping domain membership')
        self.kd_config = kd_config
        self.kd_criterion = None
        self.kd_optimizer_calls = 0
        self.kd_amp_skips = 0
        super().__init__(*args, **kwargs)
        if self.world_size > 1 or self.args.resume or self.args.compile:
            raise ValueError('First protocol supports only single-GPU, uncompiled, fresh runs')
        for name in ('mosaic', 'mixup', 'copy_paste', 'cutmix'):
            if getattr(self.args, name, 0):
                raise ValueError(f'{name} must be zero to preserve per-image domain membership')
        self.add_callback('on_train_epoch_end', self.write_kd_epoch)

    def preprocess_batch(self, batch):
        batch = super().preprocess_batch(batch)
        if self.kd_criterion is None:
            student = unwrap_model(self.model)
            if getattr(student, 'end2end', False) or student.nc != 11:
                raise ValueError('Expected an 11-class non-end-to-end student')
            teacher = None
            if self.kd_config.weight > 0:
                # Loading the auxiliary network must not change the student's RNG sequence.
                devices = [self.device.index or 0] if self.device.type == 'cuda' else []
                with torch.random.fork_rng(devices=devices):
                    teacher = YOLO(self.kd_config.teacher_path).model.float().to(self.device).eval()
                teacher.requires_grad_(False)
                if teacher.names != student.names or not torch.equal(teacher.stride, student.stride):
                    raise ValueError('Teacher/student taxonomy or strides differ')
            self.kd_criterion = PublicReplayKDLoss(student.init_criterion(), teacher, self.kd_config, student.stride)
            student.criterion = self.kd_criterion
        return batch

    def write_kd_epoch(self, trainer):
        rows = self.kd_criterion.rows if self.kd_criterion else []
        if not rows:
            return
        path = self.save_dir / 'kd_diagnostics.csv'
        fields = ['epoch', 'batches', 'kd_raw_batch_mean', 'kd_weighted_batch_mean',
                  'supervised_batch_mean', 'public_image_exposures', 'foreground_anchor_exposures',
                  'cumulative_optimizer_calls', 'cumulative_amp_skips']
        row = [self.epoch + 1, len(rows)] + [sum(r[i] for r in rows) / len(rows) for i in range(3)] + [sum(r[i] for r in rows) for i in (3, 4)]
        row += [self.kd_optimizer_calls, self.kd_amp_skips]
        with path.open('a', newline='', encoding='utf-8') as handle:
            writer = csv.writer(handle)
            if path.stat().st_size == 0:
                writer.writerow(fields)
            writer.writerow(row)
        rows.clear()

    def optimizer_step(self):
        old_scale = self.scaler.get_scale()
        super().optimizer_step()
        self.kd_optimizer_calls += 1
        self.kd_amp_skips += int(self.scaler.get_scale() < old_scale)
