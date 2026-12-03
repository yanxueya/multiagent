"""Audit historical size rules on the frozen V3 panel; no filtering or API calls.

Rotated-box alternatives are diagnostics, not newly adopted eligibility rules.
Uses predicted geometry only; no GT or VLM result selects a candidate.
"""
from collections import Counter
import csv
import json
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'artifacts/v3_size_elongated_audit_20261012'


def main():
    manifest = json.loads((ROOT / 'artifacts/v3_eligibility_validation_sample_20260928/manifest.json').read_text(encoding='utf-8'))
    cache = json.loads((ROOT / 'artifacts/waste10_full_C_validation_thresholds_20260923/public_cache.json').read_text(encoding='utf-8'))
    wanted = {(item['image'], int(item['candidate'])) for item in manifest['items']}
    lookup = {(record['image'], int(pred['candidate'])): (record, pred)
              for record in cache['records'] for pred in record['predictions']
              if (record['image'], int(pred['candidate'])) in wanted}
    rows = []
    for item in manifest['items']:
        record, pred = lookup[(item['image'], int(item['candidate']))]
        height, width = record['shape']
        scale = 640.0 / max(height, width)
        x1, y1, x2, y2 = map(float, pred['bbox_xyxy'])
        bs, bl = sorted(((x2-x1)*scale, (y2-y1)*scale))
        points = np.asarray(pred.get('mask_polygon') or [], dtype=np.float32).reshape(-1, 2)
        has_mask = len(points) >= 3
        if has_mask:
            rs, rl = sorted(float(v)*scale for v in cv2.minAreaRect(points)[1])
            area = abs(float(cv2.contourArea(points))) * scale**2
            margin = max(0.0, min(float(points[:, 0].min()), float(points[:, 1].min()),
                                   width-float(points[:, 0].max()), height-float(points[:, 1].max())) * scale)
        else:
            rs, rl, area = bs, bl, 0.0
            margin = max(0.0, min(x1, y1, width-x2, height-y2)*scale)
        ba, ra = bl/max(bs, 1e-9), rl/max(rs, 1e-9)
        compact = bs >= 64
        exception = bs < 64 and ba >= 3 and bl >= 128 and area >= 1024
        rotated_long = has_mask and rs < 64 and ra >= 3 and rl >= 128
        rows.append(dict(id=item['id'], image=item['image'], candidate=int(item['candidate']),
                         yolo_class=pred['class'], confidence=float(pred['confidence']),
                         bbox_short640=bs, bbox_long640=bl, bbox_aspect=ba,
                         rotated_short640=rs, rotated_long640=rl, rotated_aspect=ra,
                         mask_area640=area, edge_margin640=margin, has_mask=has_mask,
                         core_short_only_keep=rs >= 64, historical_bbox_compact=compact,
                         historical_bbox_exception=exception, historical_bbox_keep=compact or exception,
                         historical_edge2_keep=margin >= 2,
                         diagnostic_rotated_long=rotated_long,
                         diagnostic_rotated_long_below_area1024=rotated_long and area < 1024,
                         diagnostic_rotated_long_rejected_by_historical_rule=rotated_long and not (compact or exception),
                         diagnostic_rotated_long_edge2_rejected=rotated_long and margin < 2,
                         diagnostic_rotated_long_missed_by_bbox_exception=rotated_long and not (ba >= 3 and bl >= 128)))
    flags = [key for key, value in rows[0].items() if isinstance(value, bool)]

    def summarize(selected):
        return {'total': len(selected), **{key: sum(row[key] for row in selected) for key in flags}}

    result = dict(status='offline geometry audit only; no production or frozen sample change',
                  manifest_size_and_border=manifest['size_and_border'],
                  summary=summarize(rows),
                  medium040080=summarize([r for r in rows if .40 <= r['confidence'] < .80]),
                  by_predicted_class={name: summarize([r for r in rows if r['yolo_class'] == name])
                                      for name in sorted(Counter(r['yolo_class'] for r in rows))},
                  caution='Predicted metal/plastic and elongated geometry do not establish true rebar/pipe identity. Rotated alternatives not selected as final thresholds.')
    assert len(rows) == 700 and len(lookup) == 700
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / 'candidate_geometry.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (OUT / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
