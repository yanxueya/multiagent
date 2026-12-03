"""Measure single-image ABC latency and verify/cache same-anchor C scores. No training."""
from pathlib import Path
import csv
import hashlib
import json
import platform
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
prepare_ultralytics_runtime(ROOT)
import cv2
import numpy as np
import torch
import ultralytics
from ultralytics import YOLO
from wastekg.yolo.candidate_scores import CandidateScorePredictor
from wastekg.yolo.image_pipeline import records_from_yolo_result

WEIGHTS = {
    'A': ('artifacts/training_records/completed_baseline_20260904/weights/best.pt', '5595b834388fa05ff2cf9a15f5913d043f1ad97db64af2a760b1647922f9a5bb'),
    'B': ('artifacts/lab_model_b_test_20260904/frozen_model_b/weights/best.pt', 'f5eabf2a83b5169fc3f15ec9d39f07a395b485f824ca1966237aecc4711dbd79'),
    'C': ('artifacts/model_c_mixed_evaluation_20260904/frozen/last.pt', '3fc8baa299d295735b3e8ea2b2d124523ca8dcd86ef272570ca2a8b2a8f058a9'),
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    out = ROOT / 'artifacts/aei_yolo_frontend_20260908/candidate_cache'
    out.mkdir(parents=True, exist_ok=False)
    for path, expected in WEIGHTS.values():
        if digest(ROOT / path) != expected:
            raise ValueError(f'Frozen weight hash mismatch: {path}')
    free, total = torch.cuda.mem_get_info(0)
    if free < 2 * 1024**3:
        raise RuntimeError('Less than 2 GiB free GPU memory; stop other GPU work first')
    lab_paths = sorted((ROOT / 'datasets/waste11_lab_20260904/images/val').glob('*'))
    lab_paths = [p for p in lab_paths if p.suffix.lower() in ('.jpg', '.jpeg', '.png')]
    mixed = ROOT / 'datasets/waste11_mixed_ft_20260904_v1/val.txt'
    mixed_paths = [Path(s.strip()) for s in mixed.read_text(encoding='utf-8-sig').splitlines() if s.strip()]
    assert len(lab_paths) == 36 and len(mixed_paths) == 72
    opts = dict(imgsz=640, rect=False, batch=1, device=0, half=False, conf=.05,
                iou=.7, max_det=300, agnostic_nms=False, retina_masks=False,
                augment=False, verbose=False, save=False)
    protocol = dict(weights=WEIGHTS, inference_options=opts, python=platform.python_version(),
                    torch=torch.__version__, torch_cuda=torch.version.cuda, ultralytics=ultralytics.__version__,
                    gpu=torch.cuda.get_device_name(0), free_gpu_bytes=free, total_gpu_bytes=total,
                    timing='36 predecoded lab validation images, 3 passes, cyclic ABC order, 10 warmups/model; CUDA synchronized wall time',
                    primary_time='Ultralytics profiled network inference ms/image; excludes decode, preprocess, NMS, serialization and VLM',
                    conf_note='0.05 is a cache floor, not validated proposal/routing threshold',
                    mixed_val_list_sha256=digest(mixed), candidate_images=72)
    dump(out / 'protocol.json', protocol)
    models = {name: YOLO(str(ROOT / value[0])) for name, value in WEIGHTS.items()}
    images = {p: cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR) for p in set(lab_paths + mixed_paths)}
    if any(im is None for im in images.values()):
        raise ValueError('Image decode failure')
    for model in models.values():
        for _ in range(10):
            model.predict(images[lab_paths[0]], **opts)
    timing_rows = []
    for repeat in range(3):
        order = list(models)[repeat:] + list(models)[:repeat]
        for path in lab_paths:
            for name in order:
                torch.cuda.synchronize()
                start = time.perf_counter()
                result = models[name].predict(images[path], **opts)[0]
                torch.cuda.synchronize()
                wall = (time.perf_counter() - start) * 1000
                timing_rows.append(dict(model=name, image=str(path.relative_to(ROOT)), repeat=repeat,
                                        inference_ms=result.speed['inference'], predict_wall_ms=wall))
    with (out / 'timing_rows.csv').open('w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(timing_rows[0]))
        writer.writeheader()
        writer.writerows(timing_rows)
    timing = {name: {key: float(np.mean([row[key] for row in timing_rows if row['model'] == name]))
                     for key in ('inference_ms', 'predict_wall_ms')} for name in models}
    dump(out / 'timing_summary.json', timing)
    print('TIMING ' + json.dumps(timing), flush=True)
    enriched = YOLO(str(ROOT / WEIGHTS['C'][0]))
    total_candidates = 0
    with (out / 'c_validation_candidates.jsonl').open('w', encoding='utf-8') as handle:
        for number, path in enumerate(mixed_paths):
            native = models['C'].predict(images[path], **opts)[0]
            result = enriched.predict(images[path], predictor=CandidateScorePredictor, **opts)[0]
            torch.testing.assert_close(native.boxes.data, result.boxes.data, rtol=0, atol=0)
            if native.masks is not None:
                torch.testing.assert_close(native.masks.data, result.masks.data, rtol=0, atol=0)
            records = records_from_yolo_result(result)
            for record in records:
                top = record['metadata']['top3'][0]
                assert top['class_name'] == record['yolo_class_name']
                assert abs(top['score'] - record['yolo_confidence']) < 1e-7
            total_candidates += len(records)
            handle.write(json.dumps(dict(image=str(path.relative_to(ROOT)), image_sha256=digest(path),
                                         shape=list(images[path].shape), records=records), ensure_ascii=False) + '\n')
            if (number + 1) % 12 == 0:
                print(f'CACHE/EQUIVALENCE {number + 1}/72', flush=True)
    assert all(digest(ROOT / path) == expected for path, expected in WEIGHTS.values())
    dump(out / 'verification.json', dict(images=72, candidates=total_candidates,
         native_boxes_bitwise_equal=True, native_masks_bitwise_equal=True,
         top1_matches_native=True, weights_unchanged=True,
         limitation='No VLM call, no threshold calibration, no classification improvement claimed'))


if __name__ == '__main__':
    main()
