"""Check provenance through NMS, empty images and empty-mask filtering."""
from pathlib import Path
from types import SimpleNamespace
import unittest
import numpy as np
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime

prepare_ultralytics_runtime(Path(__file__).resolve().parents[1])
import torch
from ultralytics.models.yolo.segment.predict import SegmentationPredictor
from wastekg.yolo.candidate_scores import CandidateScorePredictor
from wastekg.yolo.image_pipeline import records_from_yolo_result


class CandidateScoresTests(unittest.TestCase):
    def predictor(self, cls, retina):
        predictor = cls.__new__(cls)
        predictor.args = SimpleNamespace(conf=.05, iou=.7, classes=None, agnostic_nms=False,
                                        max_det=300, task='segment', retina_masks=retina, augment=False)
        predictor.model = SimpleNamespace(names={0: 'a', 1: 'b', 2: 'c'}, end2end=False)
        predictor.batch = (['objects.png', 'empty.png'],)
        return predictor

    def test_same_native_predictions_and_scores_after_all_filters(self):
        for retina in (False, True):
            with self.subTest(retina=retina):
                raw = torch.zeros(2, 8, 7)
                raw[0, :4, :4] = torch.tensor([[16, 16, 25, 16], [16, 16, 25, 16],
                                             [10, 10, 8, 10], [10, 10, 8, 10]])
                raw[0, 4:7, :4] = torch.tensor([[.9, .8, .1, .2], [.1, .1, .95, .1], [.2, .3, .2, .85]])
                raw[0, 7, :4] = torch.tensor([1., 1., -1., 1.])
                proto = torch.ones(2, 1, 8, 8)
                image = torch.zeros(2, 3, 32, 32)
                originals = [np.zeros((32, 32, 3), dtype=np.uint8) for _ in range(2)]
                native = self.predictor(SegmentationPredictor, retina).postprocess((raw.clone(), proto), image, originals)
                enriched = self.predictor(CandidateScorePredictor, retina).postprocess((raw.clone(), proto), image, originals)
                self.assertEqual(enriched[0].candidate_anchor_indices, [0, 3])
                self.assertEqual(enriched[1].candidate_anchor_indices, [])
                for old, new in zip(native, enriched):
                    torch.testing.assert_close(old.boxes.data, new.boxes.data, rtol=0, atol=0)
                    if old.masks is not None:
                        torch.testing.assert_close(old.masks.data, new.masks.data, rtol=0, atol=0)
                for row, anchor in zip(enriched[0].candidate_class_scores, [0, 3]):
                    torch.testing.assert_close(torch.tensor(row), raw[0, 4:7, anchor])
                records = records_from_yolo_result(enriched[0])
                self.assertEqual(records[0]['metadata']['anchor_index'], 0)
                self.assertEqual(records[1]['metadata']['top3'][0]['class_name'], 'c')
                # Conversion reorders by confidence; metadata must follow that same ordering.
                enriched[0].boxes.data = enriched[0].boxes.data.flip(0)
                enriched[0].masks.data = enriched[0].masks.data.flip(0)
                enriched[0].candidate_class_scores.reverse()
                enriched[0].candidate_anchor_indices.reverse()
                records = records_from_yolo_result(enriched[0], max_detections=1)
                self.assertEqual(records[0]['metadata']['anchor_index'], 0)
                enriched[0].candidate_anchor_indices.pop()
                with self.assertRaises(ValueError):
                    records_from_yolo_result(enriched[0])


if __name__ == '__main__':
    unittest.main()
