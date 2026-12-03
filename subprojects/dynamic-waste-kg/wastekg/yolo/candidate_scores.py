"""YOLO11 segmentation scores from the exact anchors retained by native NMS.

Call prepare_ultralytics_runtime before importing this optional GPU dependency.
This adapter targets the project's pinned Ultralytics 8.4.66 inference API.
Scores are independent sigmoid outputs, not calibrated categorical probabilities.
"""
import ultralytics
from ultralytics.engine.results import Results
from ultralytics.models.yolo.segment.predict import SegmentationPredictor
from ultralytics.utils import nms, ops


class CandidateScorePredictor(SegmentationPredictor):
    """Preserve native boxes/masks and attach all-class scores and anchor IDs."""

    def postprocess(self, preds, img, orig_imgs):
        if ultralytics.__version__ != '8.4.66':
            raise RuntimeError('CandidateScorePredictor requires revalidation for this Ultralytics version')
        if getattr(self.model, 'end2end', False) or self.args.augment:
            raise ValueError('Only non-end-to-end YOLO11 segmentation without TTA is supported')
        protos = preds[0][1] if isinstance(preds[0], tuple) else preds[1]
        raw = preds[0][0] if isinstance(preds[0], tuple) else preds[0]
        nc = len(self.model.names)
        # NMS mutates box coordinates only. Copy scores explicitly for provenance.
        scores = raw[:, 4:4 + nc, :].transpose(1, 2).clone()
        detections, indices = nms.non_max_suppression(
            raw, self.args.conf, self.args.iou, self.args.classes,
            self.args.agnostic_nms, max_det=self.args.max_det, nc=nc,
            return_idxs=True)
        if not isinstance(orig_imgs, list):
            orig_imgs = ops.convert_torch2numpy_batch(orig_imgs)[..., ::-1]
        results = []
        for batch_i, (pred, ids, original, path, proto) in enumerate(
            zip(detections, indices, orig_imgs, self.batch[0], protos)
        ):
            ids = ids.reshape(-1).long()
            candidate_scores = scores[batch_i, ids]
            masks = None
            if len(pred):
                if self.args.retina_masks:
                    pred[:, :4] = ops.scale_boxes(img.shape[2:], pred[:, :4], original.shape)
                    masks = ops.process_mask_native(proto, pred[:, 6:], pred[:, :4], original.shape[:2])
                else:
                    masks = ops.process_mask(proto, pred[:, 6:], pred[:, :4], img.shape[2:], upsample=True)
                    pred[:, :4] = ops.scale_boxes(img.shape[2:], pred[:, :4], original.shape)
                keep = masks.amax((-2, -1)) > 0
                pred, masks = pred[keep], masks[keep]
                candidate_scores, ids = candidate_scores[keep], ids[keep]
            result = Results(original, path=path, names=self.model.names, boxes=pred[:, :6], masks=masks)
            result.candidate_class_scores = candidate_scores.detach().cpu().tolist()
            result.candidate_anchor_indices = ids.detach().cpu().tolist()
            results.append(result)
        return results

