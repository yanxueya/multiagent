"""Prepare fixed C-60 evidence locally; separately collect bounded VLM pilot responses."""
from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
import time

from wastekg.llm.attribute_reviewer import ROOT, SignedAttributeReviewer, digest, pilot_config, signed_protocol_files

WEIGHTS = ROOT / 'artifacts/replay_bc60_evaluation_20260908/c/frozen/last.pt'
WEIGHTS_SHA = '057283cd9f2df4a13c42cb3e34c1ed55e89d311f97a0fabab520e3da17e22ac9'
SELECTION = ROOT / 'artifacts/attribute_pilot_plan_20260909/selection_manifest.json'
DEFAULT_OUTPUT = ROOT / 'artifacts/attribute_pilot_signed_v2_20260910'
OPTIONS = dict(imgsz=640, rect=False, half=False, conf=.01, iou=.7, max_det=300,
               retina_masks=False, agnostic_nms=False, augment=False, batch=1)


def write_json(path, value):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    tmp.replace(path)


def code_hashes():
    names = ['wastekg/llm/attribute_reviewer.py', 'wastekg/yolo/attribute_evidence.py',
             'wastekg/paper/attribute_pilot.py', 'wastekg/yolo/candidate_scores.py',
             'wastekg/yolo/image_pipeline.py', 'wastekg/perception/evidence.py',
             'wastekg/perception/signed_consistency.py', 'wastekg/core/signed_visual_prototypes.py',
             'wastekg/core/knowledge_base.py', 'wastekg/core/models.py', 'wastekg/core/schema.py',
             'wastekg/perception/pipeline.py',
             'scripts/llm/run_attribute_pilot.py']
    return {n: digest(ROOT/n) for n in names}


def match_boxes(gt_boxes, predicted_boxes, minimum_iou=.5):
    edges = []
    for g, a in enumerate(gt_boxes):
        for p, b in enumerate(predicted_boxes):
            intersection = max(0, min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
            union = (a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-intersection
            iou = intersection/union if union > 0 else 0
            if iou >= minimum_iou:
                edges.append((-iou, g, p))
    matched, used = {}, set()
    for _, g, p in sorted(edges):
        if g not in matched and p not in used:
            matched[g] = p
            used.add(p)
    return matched


def prepare(output=DEFAULT_OUTPUT, device='0'):
    from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
    prepare_ultralytics_runtime(ROOT)
    import cv2
    import numpy as np
    import torch
    import ultralytics
    from ultralytics import YOLO
    from ultralytics.utils.ops import scale_masks
    from wastekg.yolo.candidate_scores import CandidateScorePredictor
    from wastekg.yolo.image_pipeline import records_from_yolo_result
    from wastekg.yolo.attribute_evidence import create_attribute_evidence

    if ultralytics.__version__ != '8.4.66':
        raise ValueError('Pilot runtime must be Ultralytics 8.4.66')
    if digest(WEIGHTS) != WEIGHTS_SHA:
        raise ValueError('C-60 weight hash mismatch')
    hashes = signed_protocol_files()
    selection = json.loads(SELECTION.read_text(encoding='utf-8'))
    for row in selection['images']:
        if digest(row['path']) != row['image_sha256'] or digest(row['label_path']) != row['label_sha256']:
            raise ValueError('Selection input hash mismatch')
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    model = YOLO(str(WEIGHTS))
    prepared = {'mode':'attribute_pilot', 'thresholds_calibrated':False,
                'routing_thresholds_applied':False, 'candidate_floor':.01,
                'weights':str(WEIGHTS), 'weights_sha256':WEIGHTS_SHA, 'options':{**OPTIONS,'device':device},
                'selection_sha256':digest(SELECTION), 'prompt_hashes':hashes, 'code_hashes':code_hashes(),
                'runtime':{'torch':torch.__version__,'ultralytics':ultralytics.__version__}, 'items':[], 'images':[]}
    for row in selection['images']:
        rgb_path = Path(row['path'])
        bgr = cv2.imdecode(np.fromfile(rgb_path, dtype=np.uint8), cv2.IMREAD_COLOR)
        if bgr is None:
            raise ValueError('Cannot decode ' + str(rgb_path))
        h,w = bgr.shape[:2]
        result = model.predict(bgr, predictor=CandidateScorePredictor, device=device, save=False,
                               verbose=False, **OPTIONS)[0]
        records = records_from_yolo_result(result)
        if list(result.names.values()) != ['concrete','brick','tile','wood','gypsum_board','foam','metal','soft_plastic','hard_plastic','paperboard','glass']:
            raise ValueError('Unexpected model taxonomy')
        order = sorted(range(len(result.boxes)), key=lambda i:-float(result.boxes.conf[i]))
        gt, line_numbers = [], []
        for line_number, line in enumerate(Path(row['label_path']).read_text().splitlines(), 1):
            values = list(map(float, line.split()))
            if len(values) < 7:
                continue
            xs, ys = values[1::2], values[2::2]
            gt.append([min(xs)*w,min(ys)*h,max(xs)*w,max(ys)*h]);line_numbers.append(line_number)
        matches = match_boxes(gt, [r['bbox_xyxy'] for r in records])
        cache = output/(row['image_id']+'_candidates.json')
        write_json(cache, records)
        prepared['images'].append({'image_id':row['image_id'], 'path':str(rgb_path),
                                   'sha256':row['image_sha256'], 'candidate_count':len(records),
                                   'cap_reached':len(records)>=300, 'cache':str(cache),'cache_sha256':digest(cache)})
        for focus in [t for t in selection['focus_gt_objects'] if t['image_id']==row['image_id']]:
            item = {'id':row['image_id']+'_gt'+str(focus['label_line']), 'image_id':row['image_id'],
                    'audit_gt':focus, 'source':row['source'], 'status':'frontend_unmatched'}
            gi = line_numbers.index(focus['label_line'])
            if gi in matches:
                pi = matches[gi]
                item['record'] = records[pi]
                # Scale only selected masks, one at a time: bounded memory on 8GB GPU.
                mask = None
                if result.masks is not None:
                    mask = scale_masks(result.masks.data[order[pi]][None,None].float(), (h,w))[0,0].gt(.5).cpu().numpy()
                item['evidence'] = create_attribute_evidence(rgb_path, records[pi]['bbox_xyxy'], mask, output/item['id'])
                item['status'] = 'prepared'
            prepared['items'].append(item)
        print(row['image_id'], len(records), 'candidates', flush=True)
    # First three are the previously specified P01/P03/P05 pilot checks where matched.
    preferred = []
    for image_id in ['P01','P03','P05']:
        first = next((x for x in prepared['items'] if x['image_id']==image_id and x['status']=='prepared'), None)
        if first is not None:
            preferred.append(first['id'])
    prepared['call_order'] = preferred + [x['id'] for x in prepared['items'] if x['status']=='prepared' and x['id'] not in preferred]
    write_json(output/'prepared.json', prepared)
    (output/'prepared.sha256').write_text(digest(output/'prepared.json'), encoding='ascii')
    return prepared


def inspect_prepared(output=DEFAULT_OUTPUT):
    output = Path(output).resolve()
    if digest(output/'prepared.json') != (output/'prepared.sha256').read_text().strip():
        raise ValueError('Prepared manifest hash mismatch')
    prepared = json.loads((output/'prepared.json').read_text(encoding='utf-8'))
    if prepared['prompt_hashes'] != signed_protocol_files() or prepared['code_hashes'] != code_hashes():
        raise ValueError('Code/prompt changed after preparation; create a new preparation')
    if digest(SELECTION) != prepared['selection_sha256']:
        raise ValueError('Pilot selection changed')
    checker = SignedAttributeReviewer(pilot_config())
    for row in prepared['images']:
        if digest(row['path']) != row['sha256'] or digest(row['cache']) != row['cache_sha256']:
            raise ValueError('Source/candidate cache changed')
    for item in prepared['items']:
        if item['status']=='prepared':
            checker.build_payload(item['evidence'])
    return prepared


def collect(output=DEFAULT_OUTPUT, limit=3):
    if not 1 <= limit <= 20:
        raise ValueError('limit must be 1..20, cumulative in frozen call order')
    output = Path(output).resolve()
    prepared = inspect_prepared(output)
    reviewer = SignedAttributeReviewer(pilot_config())
    if not reviewer.config.api_key:
        raise ValueError('Missing configured API key')
    result_dir = output/'responses'
    result_dir.mkdir(exist_ok=True)
    by_id = {x['id']:x for x in prepared['items']}
    for identifier in prepared['call_order'][:limit]:
        item = by_id[identifier]
        cache = result_dir/(identifier+'.json')
        if cache.exists():
            saved = json.loads(cache.read_text(encoding='utf-8'))
            if saved.get('prepared_sha256') != digest(output/'prepared.json'):
                raise ValueError('Response cache belongs to different preparation')
            if saved['state'] == 'pending':
                raise RuntimeError('Uncertain prior request; refusing duplicate charge: '+identifier)
            print(identifier, 'cached', saved['state'], flush=True)
            continue
        state = {'id':identifier, 'prepared_sha256':digest(output/'prepared.json'), 'state':'pending',
                 'started_unix':time.time(), 'recognition_status':'review_required'}
        # Exclusive creation protects against concurrent invocation/double billing.
        with cache.open('x', encoding='utf-8') as handle:
            json.dump(state, handle)
        reviewer.audit_sink = lambda audit: write_json(cache, {**state,'audit':audit})
        try:
            result = reviewer.review(item['evidence'], yolo_class_name=item['record']['yolo_class_name'],
                                     yolo_confidence=item['record']['yolo_confidence'], allowed_classes=[])
            state.update(state='completed', result=asdict(result))
        except Exception as exc:
            state.update(state='failed', error_type=type(exc).__name__)
        state['audit'] = reviewer.last_audit
        write_json(cache, state)
        print(identifier, state['state'], 'HTTP attempts:',len(state['audit'].get('attempts',[])), flush=True)
        if state['state']=='failed':
            print('Stopped for protocol/transport inspection; completed responses remain cached.', flush=True)
            break
