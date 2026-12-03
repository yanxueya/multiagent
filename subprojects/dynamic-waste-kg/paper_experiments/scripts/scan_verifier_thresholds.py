"""Offline, descriptive threshold scans. No API calls or deployment changes."""
import json
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def acceptance_bounds(correct, accepted, unresolved):
    """Identification bounds, NOT statistical confidence intervals."""
    if not 0 <= correct <= accepted or not 0 <= unresolved <= accepted - correct:
        raise ValueError('Inconsistent acceptance counts')
    if not accepted:
        return None, None
    return correct / accepted, (correct + unresolved) / accepted


def matching(matrix, cutoff=0.5):
    owners = {}
    def visit(g, seen):
        for p in sorted(range(len(matrix[g])), key=lambda p: (-matrix[g][p], p)):
            if matrix[g][p] < cutoff or p in seen:
                continue
            seen.add(p)
            if p not in owners or visit(owners[p], seen):
                owners[p] = g
                return True
        return False
    for g in range(len(matrix)):
        visit(g, set())
    return len(owners)


def main():
    base = ROOT / 'artifacts/medium_confidence_full268_pipeline_20260915'
    manifest = json.loads((base / 'manifest.json').read_text(encoding='utf-8'))
    reviewed = json.loads((base / 'reviewed176_pipeline_summary.json').read_text(encoding='utf-8'))['items']
    confidence = {r['id']: r['confidence'] for r in manifest['items']}
    assert len(confidence) == len(manifest['items'])
    assert all(r['id'] in confidence for r in reviewed)
    rows = []
    for origin in ['development100', 'final76', 'pooled_descriptive']:
        subset = [r for r in reviewed if origin == 'pooled_descriptive' or r['origin'] == origin]
        if not subset:
            continue
        for tr in [.30, .35, .40, .45, .50, .55, .60, .65, .70]:
            for ta in [.80, .85]:
                accepted, calls = [], 0
                for r in subset:
                    c = confidence[r['id']]
                    call = tr <= c < ta
                    calls += call
                    if c >= ta or (call and r['decision'] == 'supported' and r['qwen'] == r['yolo']):
                        accepted.append(r)
                eligible = [r for r in accepted if r['eligible']]
                correct = sum(r['yolo'] == r['human'] for r in eligible)
                lower, upper = acceptance_bounds(correct, len(accepted), len(accepted)-len(eligible))
                rows.append(dict(origin=origin, tr=tr, ta=ta, audited=len(subset),
                    eligible_total=sum(r['eligible'] for r in subset), accepted=len(accepted),
                    accepted_eligible=len(eligible), accepted_ineligible=len(accepted)-len(eligible),
                    correct=correct, accuracy_eligible=correct/len(eligible) if eligible else None,
                    confirmed_acceptance_lower=lower, optimistic_acceptance_upper=upper,
                    descriptive_95pct_status=('no_acceptances' if lower is None else
                        'confirmed_on_audited_subset' if lower >= .95 else
                        'impossible_even_if_all_unresolved_correct' if upper < .95 else 'unresolved'),
                    confirmed_correct_per_audited=correct/len(subset), vlm_calls=calls,
                    review_required=len(subset)-len(accepted)))
    loc = json.loads((ROOT / 'artifacts/model_c_background_localization_20260904/results.json').read_text(encoding='utf-8'))
    tp_rows = []
    for tp in [.05, .075, .10, .15, .20, .25]:
        assert tp >= loc['min_conf']
        for kind in ['box', 'mask']:
            gt = candidates = matched = 0
            for r in loc['records']:
                ids = [i for i, c in enumerate(r['confidence']) if c >= tp]
                matrix = [[v[i] for i in ids] for v in r[kind + '_iou']]
                gt += len(r['gt_classes'])
                candidates += len(ids)
                matched += matching(matrix)
            tp_rows.append(dict(tp=tp, kind=kind, gt=gt, candidates=candidates, matched=matched,
                recall=matched/gt, unmatched=candidates-matched))
    out = ROOT / 'artifacts/three_threshold_cache_scan_20260915'
    out.mkdir(exist_ok=True)
    result = dict(status='partial descriptive scan; thresholds NOT frozen',
        input_sha256={str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in [base/'manifest.json', base/'reviewed176_pipeline_summary.json',
                ROOT/'artifacts/model_c_background_localization_20260904/results.json']},
        selection=dict(selected_thresholds=None, target_precision=.95,
            reason='Incomplete full-image ground truth and VLM confidence coverage; Tp is not identifiable from acceptance objective alone.'),
        limitations=['VLM cache covers only 0.30 <= confidence < 0.85.',
            'Localization cache is historical changed-background test data, not a threshold fitting set.',
            'Localization weights must be compared with current frontend before combining results.',
            'Audited candidates do not provide whole-image recall; ineligible acceptance is reported separately.',
            'Repeated observations retained; no independent-sample confidence claims.'],
        localization_weights_sha256=loc['weights_sha256'], tp_diagnostic=tp_rows, routing_scan=rows)
    (out / 'scan.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
