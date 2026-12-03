import random
import unittest
from pathlib import Path
import numpy as np
import torch
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
prepare_ultralytics_runtime(Path(__file__).resolve().parents[1])
from wastekg.yolo.multiscale_seg import SharedFusion
from wastekg.yolo.background_appearance import perturb_background


class FusionBackgroundTests(unittest.TestCase):
    def test_foreground_and_labels_preserved(self):
        image=np.full((64,64,3),120,np.uint8)
        polygons=np.array([[[.25,.25],[.75,.25],[.75,.75],[.25,.75]]],np.float32)
        original=polygons.copy()
        result=perturb_background(image,polygons,rng=random.Random(1))
        np.testing.assert_array_equal(result[16:49,16:49],image[16:49,16:49])
        np.testing.assert_array_equal(polygons,original)
        self.assertFalse(np.array_equal(result[:5],image[:5]))
        np.testing.assert_array_equal(image,np.full((64,64,3),120,np.uint8))
        pixel=perturb_background(image,polygons*64,normalized=False,rng=random.Random(1))
        np.testing.assert_array_equal(result,pixel)
        np.testing.assert_array_equal(perturb_background(image,[]),image)

    def test_shared_fusion_learns_immediately(self):
        torch.manual_seed(0)
        fusion=SharedFusion((8,16,32),width=8)
        xs=[torch.randn(2,c,s,s) for c,s in [(8,8),(16,4),(32,2)]]
        ys=fusion(xs)
        self.assertTrue(all(not torch.equal(x,y) for x,y in zip(xs,ys)))
        sum(y.square().mean() for y in ys).backward()
        self.assertTrue(all(p.grad is not None and torch.isfinite(p.grad).all() for p in fusion.parameters()))
        self.assertGreater(fusion.logits.grad.abs().sum().item(),0)
        with torch.no_grad():fusion.amplitude.zero_()
        self.assertTrue(all(torch.equal(x,y) for x,y in zip(xs,fusion(xs))))


if __name__=='__main__':unittest.main()
