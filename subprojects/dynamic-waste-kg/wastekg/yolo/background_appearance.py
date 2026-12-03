"""Training-only original-background photometric variation, without copy-paste."""
import random
import cv2
import numpy as np
from ultralytics.data.dataset import YOLODataset
from ultralytics.models.yolo.segment.train import SegmentationTrainer
from wastekg.yolo.multiscale_seg import SharedFusionTrainer

RECIPE=dict(probability=.5,brightness=[.8,1.2],contrast=[.85,1.15],channel_gain=[.95,1.05],protect_pixels=3,transition_pixels=12)


def perturb_background(image,segments,normalized=True,rng=None):
    """Return new pixels only. Foreground and a protective band remain exact."""
    rng=rng or random
    if not len(segments):return image.copy()  # do not guess foreground without masks
    h,w=image.shape[:2];foreground=np.zeros((h,w),np.uint8)
    for segment in segments:
        poly=np.asarray(segment).copy()
        if normalized:poly*=np.array([w,h])
        cv2.fillPoly(foreground,[np.round(poly).astype(np.int32)],1)
    foreground=cv2.dilate(foreground,np.ones((7,7),np.uint8))
    distance=cv2.distanceTransform(1-foreground,cv2.DIST_L2,5)
    blend=np.clip(distance/RECIPE['transition_pixels'],0,1)[...,None]
    exposure=rng.uniform(*RECIPE['brightness']);contrast=rng.uniform(*RECIPE['contrast'])
    color=np.array([rng.uniform(*RECIPE['channel_gain']) for _ in range(3)],np.float32)
    changed=((image.astype(np.float32)-127.5)*contrast+127.5)*exposure*color
    result=np.clip(image*(1-blend)+changed*blend,0,255).astype(np.uint8)
    result[foreground.astype(bool)]=image[foreground.astype(bool)]
    return result


class BackgroundAppearanceDataset(YOLODataset):
    def get_image_and_label(self,index):
        label=super().get_image_and_label(index)
        if self.augment and random.random()<RECIPE['probability']:
            instances=label['instances']
            label['img']=perturb_background(label['img'],instances.segments,instances.normalized)
        return label


class BackgroundDatasetMixin:
    def build_dataset(self,img_path,mode='train',batch=None):
        if mode!='train':return super().build_dataset(img_path,mode,batch)
        a=self.args
        if a.task!='segment':raise ValueError('Requires polygon instance segmentation.')
        gs=max(int(self.model.stride.max()),32)
        return BackgroundAppearanceDataset(img_path=img_path,imgsz=a.imgsz,batch_size=batch,augment=True,
            hyp=a,rect=a.rect,cache=a.cache or None,single_cls=a.single_cls,stride=gs,pad=0.,
            prefix='train background: ',task=a.task,classes=a.classes,data=self.data,fraction=a.fraction)


class BackgroundOnlyTrainer(BackgroundDatasetMixin,SegmentationTrainer):pass


class FusionBackgroundTrainer(BackgroundDatasetMixin,SharedFusionTrainer):pass
