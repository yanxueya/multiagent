"""Offline weighted-consistency and contrastive-margin analysis.

Consumes cached signed_attributes_v2 responses. It never calls a remote model.
"""
from __future__ import annotations

from dataclasses import asdict
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wastekg.core.signed_visual_prototypes import PROTOTYPES, VERSION  # noqa: E402
from wastekg.perception.signed_consistency import (  # noqa: E402
    derive_information_weights,
    score_contrastive_hypothesis,
)

DEFAULT_INPUT = ROOT / 'artifacts/attribute_provider_compare_20260910'
DEFAULT_OUTPUT = DEFAULT_INPUT / 'weighted_contrastive_summary.json'


def analyze(input_root: Path):
    rows = []
    for provider in ('glm', 'qwen'):
        for path in sorted((input_root / provider).glob('P??_gt*.json')):
            data = json.loads(path.read_text(encoding='utf-8'))
            if data.get('state') != 'completed':
                continue
            result = data['result']
            evidence = {
                field: [value, result['attribute_observability'][field],
                        result['attribute_evidence'][field]]
                for field, value in result['visual_attributes'].items()
            }
            comparison = score_contrastive_hypothesis(
                data['yolo_class_name'], evidence, PROTOTYPES)
            rows.append({
                'provider': provider,
                'model': data['model'],
                'id': data['id'],
                'ground_truth': data['ground_truth'],
                'yolo_class_name': data['yolo_class_name'],
                'yolo_confidence': data['yolo_confidence'],
                'yolo_hypothesis_correct': data['ground_truth'] == data['yolo_class_name'],
                'contrastive': asdict(comparison),
            })
    return {
        'mode': 'offline_no_api',
        'knowledge_version': VERSION,
        'weight_formula': 'log(K/n_j(v))/log(K)',
        'category_count': len(PROTOTYPES),
        'information_weights': derive_information_weights(PROTOTYPES),
        'rows': rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=DEFAULT_INPUT)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Output exists; refusing silent overwrite')
    summary = analyze(args.input.resolve())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for row in summary['rows']:
        c = row['contrastive']
        print(row['provider'], row['id'], 'correct='+str(row['yolo_hypothesis_correct']),
              'Sw='+str(round(c['target_score'], 4)),
              'alternative='+str(c['best_alternative']),
              'delta='+str(round(c['margin'], 4)))
    print('Wrote', args.output)


if __name__ == '__main__':
    main()
