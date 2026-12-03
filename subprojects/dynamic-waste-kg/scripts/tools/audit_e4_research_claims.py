"""Read-only research diagnostics; never substitutes for independent target labels."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wastekg.paper.e4_image_sequence import detections_from_yolo_records, instance_iou
from wastekg import KnowledgeGraph, VisionPacket, seed_default_categories
from wastekg import selective_qwen_to_vision_detection, vision_packet_to_observation
from wastekg.perception.pure_qwen_verifier import Thresholds


def main():
    results = ROOT / 'artifacts/e4_windows_capture_model_c_20260926'
    rows = list(csv.DictReader((results / 'target_transition_results.csv').open(encoding='utf-8-sig')))
    diagnostics = []
    for row in rows:
        frame = 'before' if row['intended_transition'] == 'removed' else 'after'
        opposite = 'after' if frame == 'before' else 'before'
        pair = results / row['pair_id']
        def read_frame(name):
            return detections_from_yolo_records(name, json.loads((pair / f'{name}_yolo_records.json').read_text(encoding='utf-8')))
        detections, others = read_frame(frame), read_frame(opposite)
        target = next(d for d in detections if d.temp_id == row['target_detection_id'])
        overlapping = [d for d in detections if instance_iou(target, d)[0] >= .50]
        representative = max(overlapping, key=lambda d: (d.confidence, d.temp_id))
        diagnostics.append({
            'pair_id': row['pair_id'],
            'assigned_id': target.temp_id,
            'assigned_class': target.class_name,
            'max_confidence_overlap_id': representative.temp_id,
            'max_confidence_overlap_class': representative.class_name,
            'reference_class': row['expected_class'],
            'reference_is_provisional_audit': True,
            'class_scored_in_old_report': row['class_truth_confirmed'] == 'True',
            'max_confidence_class_matches_provisional_reference': representative.class_name == row['expected_class'],
            'maximum_overlap_with_any_opposite_detection': max((instance_iou(target, d)[0] for d in others), default=0.0),
        })

    # Controlled contract probe only: a frame-local det_001 is reused for a
    # physically different object. These values are fixtures, not measurements.
    graph = KnowledgeGraph(id_namespace='audit_frame_local_ids')
    seed_default_categories(graph)
    resolutions = []
    for frame, cls, conf, box in [('audit_C0', 'wood', .95, (0, 0, 100, 100)),
                                   ('audit_C1', 'metal', .81, (400, 300, 500, 400))]:
        detection = selective_qwen_to_vision_detection(temp_id='det_001', yolo_class_name=cls,
                    yolo_confidence=conf, thresholds=Thresholds(tp=.02, tr=.40, ta=.80), bbox_2d=box)
        result = graph.apply_observation(vision_packet_to_observation(VisionPacket(
            frame_id=frame, source='controlled_audit_fixture', detections=[detection])))
        resolutions.append(result['resolved_ids']['det_001'])
    scored = [d for d in diagnostics if d['class_scored_in_old_report']]
    summary = {
        'scope': 'post-hoc audit, not a new performance evaluation or proposed production deduplication',
        'same_provisional_reference_count': len(scored),
        'highest_confidence_overlap_matches': sum(d['max_confidence_class_matches_provisional_reference'] for d in scored),
        'changed_representatives': [d for d in diagnostics if d['assigned_id'] != d['max_confidence_overlap_id']],
        'old_greedy_unmatched_targets_with_direct_overlap_ge_030': [
            d for d in diagnostics if d['maximum_overlap_with_any_opposite_detection'] >= .30
        ],
        'frame_local_id_fixture': {
            'resolved_ids': resolutions,
            'different_objects_merged': resolutions[0] == resolutions[1],
            'latest_input_confidence': .81,
            'stored_confidence': graph.instances[resolutions[-1]].yolo_confidence,
            'evidence': (
                'synthetic interface regression probe after the stable-track-id fix; '
                'not observed E4 tracking performance'
            ),
        },
        'per_target': diagnostics,
    }
    out = results / 'research_claims_audit.json'
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in summary.items() if k != 'per_target'}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
