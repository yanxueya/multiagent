"""Run/reuse every VLM review required by the historical policy for P03."""
from dataclasses import asdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wastekg.llm.attribute_reviewer import AttributeReviewer, digest, pilot_config
from wastekg.paper.attribute_pilot import DEFAULT_OUTPUT, inspect_prepared, write_json
from wastekg.perception.routing import PerceptionPolicy


def main():
    prepared = inspect_prepared(DEFAULT_OUTPUT)
    policy = PerceptionPolicy()  # historical 0.05 / 0.30 / 0.85 + category exceptions
    items = [item for item in prepared['items'] if item['image_id'] == 'P03']
    if len(items) != 2:
        raise ValueError('Frozen P03 example must contain two matched candidates')
    response_dir = DEFAULT_OUTPUT / 'complete_example_P03_responses'
    response_dir.mkdir(exist_ok=True)
    pilot_response_dir = DEFAULT_OUTPUT / 'responses'
    reviewer = AttributeReviewer(pilot_config())
    for item in items:
        score = item['record']['yolo_confidence']
        class_name = item['record']['yolo_class_name']
        if not policy.needs_review(class_name, score):
            continue
        target = response_dir / (item['id'] + '.json')
        if target.exists():
            print(item['id'], 'cached', json.loads(target.read_text(encoding='utf-8'))['state'])
            continue
        # Reuse the exact earlier pilot response, including a terminal invalid JSON result.
        prior = pilot_response_dir / (item['id'] + '.json')
        if prior.exists():
            saved = json.loads(prior.read_text(encoding='utf-8'))
            record = {
                'id': item['id'], 'state': saved['state'], 'source': 'reused_pilot_response',
                'source_sha256': digest(prior), 'new_http_attempts': 0,
                'audit': saved.get('audit'), 'result': saved.get('result'),
            }
            write_json(target, record)
            print(item['id'], 'reused', record['state'])
            continue
        reviewer.last_audit = {'attempts': []}
        state = {'id': item['id'], 'state': 'pending', 'new_http_attempts': 0}
        with target.open('x', encoding='utf-8') as handle:
            json.dump(state, handle)
        reviewer.audit_sink = lambda audit: write_json(target, {**state, 'audit': audit})
        try:
            result = reviewer.review(
                item['evidence'], yolo_class_name=class_name,
                yolo_confidence=score, allowed_classes=[])
            state.update(state='completed', result=asdict(result))
        except Exception as exc:
            state.update(state='failed', error_type=type(exc).__name__)
        state['audit'] = reviewer.last_audit
        state['new_http_attempts'] = len(reviewer.last_audit.get('attempts', []))
        write_json(target, state)
        print(item['id'], state['state'], 'new HTTP attempts:', state['new_http_attempts'])


if __name__ == '__main__':
    main()
