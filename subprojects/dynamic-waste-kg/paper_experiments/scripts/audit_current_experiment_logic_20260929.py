"""Read-only-input audit: route controls, request identity, and GT matching scope.

No API, training, new threshold selection, GT editing, or canonical cache rewrite.
The post-E matching is a labelled sensitivity analysis, not a replacement score.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from analyze_class_agnostic_mask_nms import maximum_cardinality_matches, mask_nms_keep
from run_frozen_v3_r1_r2_20260928 import checked_manifest, measures, payload_for, request_hash, MODEL
from wastekg.perception.pure_qwen_verifier import Thresholds, decide

OUT = ROOT / 'artifacts/current_experiment_logic_audit_20260929'
RUN = ROOT / 'artifacts/frozen_v3_r1_r2_val700_20260928'
CACHE = ROOT / 'artifacts/waste10_full_C_validation_thresholds_20260923/public_cache.json'


def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def evaluate(rows, policy):
    return measures([{**r, 'accepted': r[policy]} for r in rows])


def main():
    manifest = checked_manifest()
    assert sha(CACHE) == manifest['source_cache_sha256']
    assert sha(manifest['weights']) == manifest['weights_sha256']
    rows = read(RUN / 'summary.json')['rows']
    by_id = {r['id']: r for r in rows}
    by_image = {}
    mime_counts = Counter()
    reused_mimes = Counter()
    for item in manifest['items']:
        by_image.setdefault(item['image'], []).append(item)
        rec = read(RUN / 'responses_qwen' / (item['id'] + '.json'))
        assert rec['model'] == MODEL
        kinds = [m for m in ('image/jpeg', 'image/png')
                 if request_hash(payload_for(manifest, item, MODEL, m)) == rec['request_sha256']]
        assert len(kinds) == 1, item['id']
        mime_counts[kinds[0]] += 1
        if rec.get('cache_reused_from'):
            reused_mimes[kinds[0]] += 1
        evidence = rec.get('result') if rec['state'] == 'completed' else None
        decision = decide(item['yolo_class'], item['confidence'], Thresholds(.02,.4,.8), evidence)
        assert (decision['status'] == 'accepted') == by_id[item['id']]['r2_accepted']

    shared = [r for r in rows if r['confidence'] >= .4]
    controls = {
        'R1_all_030_090': {'calls':700, 'metrics':evaluate(rows,'r1_accepted')},
        'R1_shared_lower_040_090': {'calls':600, 'metrics':evaluate(shared,'r1_accepted')},
        'R2_on_shared_pool_040_090': {'calls':400, 'metrics':evaluate(shared,'r2_accepted')},
    }
    sensitivity = []
    cache = read(CACHE)
    for ordinal, record in enumerate(cache['records'], 1):
        if record['image'] not in by_image:
            continue
        preds = record['predictions']
        keep = sorted([i for i,p in enumerate(preds) if p['confidence'] >= .02],
                      key=lambda i:(-preds[i]['confidence'], i))
        matrix = np.asarray(record['mask_iou'],dtype=np.float32)
        nms_keep = mask_nms_keep(record,.02,.5)
        owners = {}
        for name, indices in [('pre_E',keep),('post_E',nms_keep)]:
            sub = matrix[:,indices] if matrix.size and indices else np.zeros((len(record['gt_classes']),len(indices)))
            owners[name] = {indices[p]:g for g,p in maximum_cardinality_matches(sub)}
        pred_indices = {p['candidate']:i for i,p in enumerate(preds)}
        names = record.get('class_names',cache['classes'])
        for item in by_image[record['image']]:
            idx = pred_indices[item['candidate']]
            assert idx in nms_keep
            old = by_id[item['id']]
            before = owners['pre_E'].get(idx)
            after = owners['post_E'].get(idx)
            gt_before = names[str(record['gt_classes'][before])] if before is not None else None
            gt_after = names[str(record['gt_classes'][after])] if after is not None else None
            assert (before is not None) == old['localized']
            assert (gt_before is not None and gt_before == item['yolo_class']) == old['correct']
            sensitivity.append({**old,'original_localized':old['localized'], 'original_correct':old['correct'],
                'localized':after is not None,'correct':bool(gt_after is not None and gt_after==item['yolo_class']),
                'original_gt_index':before,'post_E_gt_index':after,
                'original_gt_class':gt_before,'post_E_gt_class':gt_after,
                'max_iou_any_gt':float(matrix[:,idx].max()) if matrix.size else 0.})
        if ordinal % 100 == 0:
            print(f'checked cache images {ordinal}/{len(cache["records"])}',flush=True)
    assert len(sensitivity)==700
    result={
        'scope':'audit of fixed V3 val panel; no runtime policy or original evaluation key changed',
        'source_cache_sha256':sha(CACHE), 'request_mime_counts':dict(mime_counts),
        'reused_request_mime_counts':dict(reused_mimes),'runtime_route_matches':700,
        'routing_controls':controls,
        'matching_sensitivity':{
            'before_L':sum(r['original_localized'] for r in sensitivity),
            'after_L':sum(r['localized'] for r in sensitivity),
            'before_correct':sum(r['original_correct'] for r in sensitivity),
            'after_correct':sum(r['correct'] for r in sensitivity),
            'GT_pair_changed':sum(r['original_gt_index']!=r['post_E_gt_index'] for r in sensitivity),
            'L_changed':sum(r['original_localized']!=r['localized'] for r in sensitivity),
            'correct_changed':sum(r['original_correct']!=r['correct'] for r in sensitivity),
            'R1_post_E_fixed_pool':evaluate(sensitivity,'r1_accepted'),
            'R2_post_E_fixed_pool':evaluate(sensitivity,'r2_accepted'),
            'R2_post_E_L1':evaluate([r for r in sensitivity if r['localized']],'r2_accepted'),
        }, 'sensitivity_rows':sensitivity,
    }
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='sensitivity_rows'},ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
