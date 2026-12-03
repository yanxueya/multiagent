"""Run the same medium-confidence attribute cases through GLM and Qwen.

This script reuses frozen evidence images and never invokes YOLO training or
inference. Remote calls require --allow-api and are cached per provider.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wastekg.llm.attribute_reviewer import (  # noqa: E402
    SignedAttributeReviewer, digest, pilot_config, signed_protocol_files,
)
from wastekg.paper.attribute_pilot import write_json  # noqa: E402

PREPARED_ROOT = ROOT / 'artifacts/attribute_pilot_signed_v2_20260910'
DEFAULT_OUTPUT = ROOT / 'artifacts/attribute_provider_compare_20260910'
DEFAULT_IDS = ('P05_gt10', 'P09_gt12', 'P11_gt9', 'P12_gt5')


def load_selected(ids):
    manifest_path = PREPARED_ROOT / 'prepared.json'
    expected = (PREPARED_ROOT / 'prepared.sha256').read_text(encoding='ascii').strip()
    if digest(manifest_path) != expected:
        raise ValueError('Prepared manifest hash mismatch')
    prepared = json.loads(manifest_path.read_text(encoding='utf-8'))
    if prepared['prompt_hashes'] != signed_protocol_files():
        raise ValueError('Prompt changed after evidence preparation')
    by_id = {item['id']: item for item in prepared['items']}
    selected = []
    for identifier in ids:
        item = by_id.get(identifier)
        if not item or item.get('status') != 'prepared':
            raise ValueError('Unavailable prepared target: ' + identifier)
        for key in ('crop_image', 'mask_overlay_image'):
            if digest(item['evidence'][key]) != item['evidence']['sha256'][key]:
                raise ValueError('Evidence image hash mismatch: ' + identifier)
        confidence = float(item['record']['yolo_confidence'])
        if not .30 <= confidence < .85:
            raise ValueError('Comparison target is outside the primary review interval: ' + identifier)
        selected.append(item)
    return manifest_path, selected


def collect(providers, ids, output=DEFAULT_OUTPUT):
    manifest_path, selected = load_selected(ids)
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    for provider in providers:
        config = pilot_config(provider)
        reviewer = SignedAttributeReviewer(config)
        provider_dir = output / provider
        provider_dir.mkdir(exist_ok=True)
        for item in selected:
            cache = provider_dir / (item['id'] + '.json')
            if cache.exists():
                saved = json.loads(cache.read_text(encoding='utf-8'))
                if saved.get('source_prepared_sha256') != digest(manifest_path):
                    raise ValueError('Cached response belongs to different evidence')
                if saved.get('state') == 'pending':
                    raise RuntimeError('Uncertain prior request; refusing duplicate charge: ' + item['id'])
                print(provider, item['id'], 'cached', saved.get('state'), flush=True)
                continue
            state = {
                'provider': provider,
                'model': config.model,
                'id': item['id'],
                'ground_truth': item['audit_gt']['class_name'],
                'yolo_class_name': item['record']['yolo_class_name'],
                'yolo_confidence': item['record']['yolo_confidence'],
                'source_prepared_sha256': digest(manifest_path),
                'state': 'pending',
                'started_unix': time.time(),
            }
            with cache.open('x', encoding='utf-8') as handle:
                json.dump(state, handle)
            reviewer.audit_sink = lambda audit, s=state, c=cache: write_json(c, {**s, 'audit': audit})
            try:
                result = reviewer.review(
                    item['evidence'], yolo_class_name=item['record']['yolo_class_name'],
                    yolo_confidence=item['record']['yolo_confidence'], allowed_classes=[])
                state.update(state='completed', result=asdict(result))
            except Exception as exc:
                state.update(state='failed', error_type=type(exc).__name__, error=str(exc))
            state['audit'] = reviewer.last_audit
            write_json(cache, state)
            print(provider, item['id'], state['state'],
                  'HTTP attempts:', len(state['audit'].get('attempts', [])), flush=True)
            if state['state'] == 'failed':
                break


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--providers', nargs='+', choices=['glm', 'qwen'], default=['glm', 'qwen'])
    parser.add_argument('--ids', nargs='+', default=list(DEFAULT_IDS))
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument('--allow-api', action='store_true')
    args = parser.parse_args()
    if not args.allow_api:
        parser.error('remote comparison requires --allow-api')
    collect(args.providers, args.ids, args.output)


if __name__ == '__main__':
    main()
