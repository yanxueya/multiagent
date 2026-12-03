"""Complete missing B public evaluation. Never trains or selects checkpoints on tests."""
from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime

prepare_ultralytics_runtime(ROOT)
from ultralytics import YOLO
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES
from wastekg.yolo.evaluation import build_segmentation_evaluation_summary, write_evaluation_artifacts


def main():
    dest = ROOT / 'artifacts/aei_yolo_frontend_20260908/b_public_test'
    if dest.exists():
        raise FileExistsError(f'Refusing to overwrite: {dest}')
    weights = ROOT / 'artifacts/lab_model_b_test_20260904/frozen_model_b/weights/best.pt'
    data = ROOT / 'datasets/waste11_public_nocdw_20260904_v1/data.yaml'
    digest = hashlib.sha256(weights.read_bytes()).hexdigest()
    if digest != 'f5eabf2a83b5169fc3f15ec9d39f07a395b485f824ca1966237aecc4711dbd79':
        raise ValueError('Frozen B hash mismatch')
    dest.mkdir(parents=True)
    protocol = dict(weights=str(weights), weights_sha256=digest, data_yaml=str(data),
                    split='test', imgsz=640, batch=4, device=0, workers=2,
                    purpose='Complete descriptive ABC comparison; no test-based tuning or checkpoint selection')
    (dest / 'protocol.json').write_text(json.dumps(protocol, indent=2), encoding='utf-8')
    metrics = YOLO(str(weights)).val(data=str(data), split='test', imgsz=640, batch=4,
                                   device=0, workers=2, plots=True, project=str(dest),
                                   name='ultralytics', exist_ok=False)
    summary = build_segmentation_evaluation_summary(
        class_names=KNOWN_VISUAL_CLASSES, box_metric=metrics.box, mask_metric=metrics.seg,
        class_instance_counts=metrics.nt_per_class, speed_ms=metrics.speed,
        split='test', image_count=831)
    write_evaluation_artifacts(summary, dest, metadata=protocol)
    print(json.dumps(summary['overall'], indent=2), flush=True)


if __name__ == '__main__':
    main()
