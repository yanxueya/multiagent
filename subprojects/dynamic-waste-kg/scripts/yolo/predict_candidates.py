"""Export a single image's frozen-C boxes, masks and same-anchor class scores."""
from pathlib import Path
import argparse
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--device', default='0')
    parser.add_argument('--conf', type=float, default=.01, help='Candidate cache floor; not a calibrated routing threshold')
    parser.add_argument('--min-short-side-640', type=float, default=64.0,
                        help='Do not route smaller candidates to VLM/action; retain them in ignored_records')
    args = parser.parse_args()
    if not 0 <= args.conf <= 1:
        parser.error('--conf must be between 0 and 1')
    if args.min_short_side_640 <= 0:
        parser.error('--min-short-side-640 must be positive')
    if not args.source.is_file():
        parser.error('--source must be an existing image file')
    prepare_ultralytics_runtime(ROOT)
    import cv2
    import numpy as np
    from ultralytics import YOLO
    from wastekg.yolo.candidate_scores import CandidateScorePredictor
    from wastekg.yolo.image_pipeline import partition_actionable_records, records_from_yolo_result

    weights = ROOT / 'artifacts/replay_bc60_evaluation_20260908/c/frozen/last.pt'
    digest = hashlib.sha256(weights.read_bytes()).hexdigest()
    if digest != '057283cd9f2df4a13c42cb3e34c1ed55e89d311f97a0fabab520e3da17e22ac9':
        raise ValueError('Frozen C hash mismatch')
    image = cv2.imdecode(np.fromfile(args.source, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError('Cannot decode input image')
    args.output.mkdir(parents=True, exist_ok=False)
    options = dict(imgsz=640, rect=False, device=args.device, half=False, conf=args.conf,
                   iou=.7, max_det=300, retina_masks=False, agnostic_nms=False, augment=False)
    result = YOLO(str(weights)).predict(image, predictor=CandidateScorePredictor, save=False,
                                        verbose=False, **options)[0]
    all_records = records_from_yolo_result(result)
    records, ignored_records = partition_actionable_records(
        all_records, image_shape=image.shape[:2], min_short_side_at_640=args.min_short_side_640)
    payload = dict(model='C-60', weights=str(weights), weights_sha256=digest,
                   source=str(args.source.resolve()), source_sha256=hashlib.sha256(args.source.read_bytes()).hexdigest(),
                   inference_options=options,
                   actionability_policy={
                       'min_short_side_at_640': args.min_short_side_640,
                       'meaning': 'visual actionability proxy; not physical graspability',
                       'routing': 'records may enter VLM/action; ignored_records may not',
                   },
                   records=records, ignored_records=ignored_records)
    (args.output / 'candidates.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    ok, encoded = cv2.imencode('.jpg', result.plot())
    if not ok:
        raise RuntimeError('Cannot encode prediction preview')
    encoded.tofile(args.output / 'prediction.jpg')
    print(f'{len(records)} actionable and {len(ignored_records)} ignored candidates saved to {args.output.resolve()}')


if __name__ == '__main__':
    main()
