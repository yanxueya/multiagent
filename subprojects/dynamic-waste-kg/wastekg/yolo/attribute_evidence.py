"""Unmarked RGB + predicted external-contour PNG pair for attribute pilot."""
from pathlib import Path
import math
import hashlib

import cv2
import numpy as np
from PIL import Image


def create_attribute_evidence(image_path, bbox, mask, output_dir):
    source = Path(image_path)
    with Image.open(source) as im:
        rgb = np.asarray(im.convert('RGB')).copy()
    height, width = rgb.shape[:2]
    if len(bbox) != 4 or not all(math.isfinite(float(v)) for v in bbox):
        raise ValueError('Invalid predicted box')
    x1, y1, x2, y2 = map(float, bbox)
    if x2 <= x1 or y2 <= y1 or x2 <= 0 or y2 <= 0 or x1 >= width or y1 >= height:
        raise ValueError('Empty predicted box')
    w, h = x2 - x1, y2 - y1
    box = [max(0, math.floor(x1-.2*w)), max(0, math.floor(y1-.2*h)),
           min(width, math.ceil(x2+.2*w)), min(height, math.ceil(y2+.2*h))]
    left, top, right, bottom = box
    crop = rgb[top:bottom, left:right]
    if mask is not None and np.asarray(mask).shape != (height, width):
        raise ValueError('Mask must be aligned to original image')
    binary = np.zeros((bottom-top, right-left), dtype=np.uint8) if mask is None else (np.asarray(mask)[top:bottom, left:right] > 0).astype(np.uint8)
    scale = min(1., 1024/max(crop.shape[:2]))
    size = (max(1, round(crop.shape[1]*scale)), max(1, round(crop.shape[0]*scale)))
    if scale < 1:
        crop = cv2.resize(crop, size, interpolation=cv2.INTER_AREA)
        binary = cv2.resize(binary, size, interpolation=cv2.INTER_NEAREST)
    marked = crop.copy()
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    mode = 'mask_outline'
    if not contours:
        mode = 'bbox_fallback'
        xa, ya = max(0, round((x1-left)*scale)), max(0, round((y1-top)*scale))
        xb, yb = min(size[0]-1, round((x2-left)*scale)), min(size[1]-1, round((y2-top)*scale))
        contours = [np.array([[[xa,ya]],[[xb,ya]],[[xb,yb]],[[xa,yb]]], dtype=np.int32)]
    cv2.drawContours(marked, contours, -1, (0,0,0), 4)
    cv2.drawContours(marked, contours, -1, (255,0,255), 2)
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=False)
    paths = {'crop_image': out/'crop.png', 'mask_overlay_image': out/'marker.png'}
    Image.fromarray(crop).save(paths['crop_image'])
    Image.fromarray(marked).save(paths['mask_overlay_image'])
    return {'protocol_version': 'attribute_evidence_v1', **{k:str(v.resolve()) for k,v in paths.items()},
            'sha256': {k:hashlib.sha256(v.read_bytes()).hexdigest() for k,v in paths.items()},
            'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(), 'crop_box':box,
            'marker_mode':mode, 'contour_count':len(contours) if mode == 'mask_outline' else 0,
            'resize_scale':scale, 'send_original_image':False}
