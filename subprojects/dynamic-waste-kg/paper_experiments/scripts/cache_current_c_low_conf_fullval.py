"""Cache current model-C predictions and full-val GT matching; inference only."""
from __future__ import annotations
import argparse, hashlib, json, sys
from pathlib import Path
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
from wastekg.yolo.image_pipeline import partition_actionable_records, records_from_yolo_result

DATA = ROOT / 'datasets/waste11_public_actionable_seqsplit_20260914_v1'
WEIGHTS = ROOT / 'artifacts/replay_bc60_evaluation_20260908/c/frozen/last.pt'
CUTS = [.01, .03, .05, .075, .10, .15]
SIZE = 320


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def raster(points, width, height):
    mask = np.zeros((SIZE, SIZE), np.uint8)
    pts = np.asarray([[(round(x / width * (SIZE - 1)), round(y / height * (SIZE - 1)))
                      for x, y in points]], dtype=np.int32)
    if pts.shape[1] >= 3:
        cv2.fillPoly(mask, pts, 1)
    return mask.astype(bool)


def match(matrix, cutoff=.5):
    owners = {}
    def visit(g, seen):
        for p in np.argsort(-matrix[g], kind='stable'):
            p = int(p)
            if matrix[g, p] < cutoff or p in seen:
                continue
            seen.add(p)
            if p not in owners or visit(owners[p], seen):
                owners[p] = g
                return True
        return False
    for g in range(len(matrix)):
        visit(g, set())
    return [(g, p) for p, g in sorted(owners.items())]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--max-det', type=int, default=100)
    parser.add_argument('--out', default='artifacts/current_c_lowconf_fullval_20260916')
    args = parser.parse_args()
    out = ROOT / args.out
    if out.exists():
        raise FileExistsError(f'Cache already exists: {out}')
    out.mkdir()
    prepare_ultralytics_runtime(ROOT)
    from ultralytics import YOLO
    model = YOLO(str(WEIGHTS))
    images = sorted((DATA / 'images/val').glob('*'))
    records, totals = [], {str(t): {'gt': 0, 'candidates': 0, 'matched': 0,
                                    'class_correct': 0, 'unmatched': 0} for t in CUTS}
    max_det_hits = 0
    for ix, path in enumerate(images, 1):
        result = model.predict(str(path), imgsz=640, rect=False, batch=1, conf=.01,
                               iou=.7, max_det=args.max_det, device=0, verbose=False)[0]
        h, w = result.orig_shape
        raw_count = len(result.boxes)
        max_det_hits += raw_count >= args.max_det
        actionable, ignored = partition_actionable_records(
            records_from_yolo_result(result), image_shape=(h, w), min_short_side_at_640=64)
        gt_classes, gt_masks = [], []
        label = DATA / 'labels/val' / (path.stem + '.txt')
        for line in label.read_text(encoding='utf-8').splitlines():
            values = list(map(float, line.split()))
            points = np.asarray(values[1:], dtype=float).reshape(-1, 2) * [w, h]
            gt_classes.append(int(values[0])); gt_masks.append(raster(points, w, h))
        pred_masks = [raster(r['mask_polygon'], w, h) for r in actionable]
        matrix = np.zeros((len(gt_masks), len(pred_masks)), dtype=np.float32)
        for g, gm in enumerate(gt_masks):
            for p, pm in enumerate(pred_masks):
                union = np.logical_or(gm, pm).sum()
                matrix[g, p] = np.logical_and(gm, pm).sum() / union if union else 0
        item = {'image': path.name, 'label_sha256': sha(label), 'shape': [h, w],
                'gt_classes': gt_classes, 'raw_candidates': raw_count,
                'ignored_small_candidates': len(ignored),
                'predictions': [{'candidate': i + 1, 'class': r['yolo_class_name'],
                    'confidence': r['yolo_confidence'], 'bbox_xyxy': r['bbox_xyxy'],
                    'mask_polygon': r['mask_polygon'],
                    'short_side_at_640': r['metadata']['short_side_at_640']}
                    for i, r in enumerate(actionable)], 'mask_iou': matrix.tolist()}
        records.append(item)
        for threshold in CUTS:
            ids = [i for i, r in enumerate(actionable) if r['yolo_confidence'] >= threshold]
            pairs = match(matrix[:, ids]) if ids else []
            row = totals[str(threshold)]
            row['gt'] += len(gt_classes); row['candidates'] += len(ids); row['matched'] += len(pairs)
            row['class_correct'] += sum(gt_classes[g] == int(result.names_inv[actionable[ids[p]]['yolo_class_name']])
                                        if hasattr(result, 'names_inv') else
                                        result.names[gt_classes[g]] == actionable[ids[p]]['yolo_class_name']
                                        for g, p in pairs)
            row['unmatched'] += len(ids) - len(pairs)
        if ix % 50 == 0 or ix == len(images):
            print(f'{ix}/{len(images)} images', flush=True)
    for row in totals.values():
        row['mask_recall'] = row['matched'] / row['gt'] if row['gt'] else None
        row['candidate_match_fraction'] = row['matched'] / row['candidates'] if row['candidates'] else None
    result = {'status': 'frozen current-C low-confidence full-val cache',
              'weights': str(WEIGHTS), 'weights_sha256': sha(WEIGHTS), 'dataset': str(DATA),
              'images': len(images), 'imgsz': 640, 'conf_floor': .01, 'nms_iou': .7,
              'max_det': args.max_det, 'min_short_side_at_640': 64, 'max_det_hit_images': max_det_hits,
              'matching': 'class-agnostic maximum-cardinality mask IoU>=0.5 at 320 raster',
              'threshold_totals': totals, 'records': records}
    (out / 'cache.json').write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
    (out / 'summary.json').write_text(json.dumps({k: v for k, v in result.items() if k != 'records'},
                                                  ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result['threshold_totals'], ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
