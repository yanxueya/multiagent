"""Run pure three-threshold verification on an existing frozen double-image manifest.

No training, detection or crop regeneration. Existing YOLO geometry is preserved.
Cached replay is default; --allow-api explicitly enables missing Qwen requests.
"""
import argparse
import base64
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.llm.attribute_reviewer import pilot_config, normalize_transport_content
from wastekg.perception.pure_qwen_verifier import (
    Thresholds,
    route,
    decide,
    validate_response_v2_legacy,
    validate_response_v3,
)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def request_hash(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def payload_for(manifest, item, model, mime='image/jpeg'):
    # Explicit whitelist: candidate class and confidence never enter the prompt.
    content = [{'type': 'text', 'text': manifest['user']}]
    for path in item['paths']:
        data = base64.b64encode(Path(path).read_bytes()).decode()
        content.append({'type': 'image_url', 'image_url': {'url': f'data:{mime};base64,{data}'}})
    return {'model': model, 'temperature': 0, 'enable_thinking': False, 'max_tokens': 1536,
            'messages': [{'role': 'system', 'content': manifest['system']},
                         {'role': 'user', 'content': content}]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--responses', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    for name in ['tp', 'tr', 'ta']:
        parser.add_argument('--' + name, type=float, required=True)
    parser.add_argument('--allow-api', action='store_true')
    args = parser.parse_args()
    thresholds = Thresholds(args.tp, args.tr, args.ta)
    manifest = json.loads(args.manifest.read_text(encoding='utf-8'))
    schema_version = manifest.get('response_schema_version')
    if schema_version is None:
        schema_version = 'v2_legacy' if 'decision' in manifest.get('system', '') else 'v3'
    if schema_version not in {'pure_qwen_top1_v3', 'v3', 'v2_legacy'}:
        raise ValueError('Unsupported response schema version: ' + str(schema_version))
    validator = validate_response_v2_legacy if schema_version == 'v2_legacy' else validate_response_v3
    items = manifest['items']
    if len({x['id'] for x in items}) != len(items):
        raise ValueError('Duplicate manifest IDs')
    if args.out.exists():
        raise FileExistsError(args.out)
    # Validate inputs before any API calls or output creation.
    for item in items:
        if Path(item['id']).name != item['id'] or '/' in item['id'] or '\\' in item['id']:
            raise ValueError('Invalid item ID')
        route(item['confidence'], thresholds)
        if len(item['paths']) != 2 or [sha(p) for p in item['paths']] != item['hashes']:
            raise ValueError('Double-image input hash mismatch: ' + item['id'])
    config = pilot_config('qwen') if args.allow_api else None
    model = 'qwen3.8-max'
    args.out.mkdir(parents=True)
    responses_out = args.out / 'responses_qwen'
    responses_out.mkdir()
    rows = []
    for item in items:
        evidence = None
        required = route(item['confidence'], thresholds) == 'vlm_review'
        audit = {'actual_http_attempts': 0, 'cache_reused': False}
        if required:
            payload = payload_for(manifest, item, model)
            # Historical runner labeled JPEG bytes as PNG. Accept only the exact
            # old request hash or the corrected JPEG request hash, never ID alone.
            hashes = {request_hash(payload), request_hash(payload_for(manifest, item, model, 'image/png'))}
            cached = args.responses / (item['id'] + '.json')
            if cached.exists():
                rec = json.loads(cached.read_text(encoding='utf-8'))
                if rec.get('model') != model or rec.get('request_sha256') not in hashes:
                    raise ValueError('Cache model/prompt/image mismatch: ' + item['id'])
                audit.update(cache_reused=True, cache_sha256=sha(cached), cache_state=rec.get('state'))
                if rec.get('state') == 'completed':
                    evidence = validator(rec.get('result'))
            elif args.allow_api:
                start = time.perf_counter()
                rec = {'id': item['id'], 'model': model, 'request_sha256': request_hash(payload)}
                audit['actual_http_attempts'] = 1
                try:
                    req = urllib.request.Request(config.base_url + '/chat/completions',
                        data=json.dumps(payload).encode(), headers={
                            'Authorization': 'Bearer ' + config.api_key, 'Content-Type': 'application/json'})
                    with urllib.request.urlopen(req, timeout=config.timeout) as response:
                        raw = json.loads(response.read())
                    rec['raw'] = raw
                    if raw['choices'][0].get('finish_reason') != 'stop':
                        raise ValueError('Incomplete response')
                    text, _ = normalize_transport_content(raw['choices'][0]['message']['content'])
                    text = text.strip()
                    if text.startswith('```json') and text.endswith('```'):
                        text = text.split('\n', 1)[1][:-3].strip()
                    evidence = validator(json.loads(text))
                    rec.update(state='completed', result=evidence)
                except Exception as exc:
                    evidence = None
                    rec.update(state='failed', error_type=type(exc).__name__)
                rec['seconds'] = time.perf_counter() - start
                (responses_out / (item['id'] + '.json')).write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding='utf-8')
        row = decide(item['yolo_class'], item['confidence'], thresholds, evidence)
        rows.append({'id': item['id'], **row, 'input_reference': item,
                     'vlm_evidence': evidence, 'audit': audit})
    counts = {s: sum(r['status'] == s for r in rows) for s in ['discarded','review_required','accepted']}
    result = {'protocol': 'pure_qwen_top1_agreement_v3' if schema_version != 'v2_legacy' else 'pure_qwen_top1_agreement_v2_legacy_replay',
              'response_schema_version': schema_version,
              'threshold_status': 'explicit_trial_values_not_calibrated',
              'decision_rule': 'accept iff valid VLM Top-1 equals YOLO class; VLM never relabels',
              'thresholds': asdict(thresholds), 'category_exceptions': [],
              'manifest_sha256': sha(args.manifest), 'model': model, 'counts': counts,
              'vlm_required': sum(r['vlm_required'] for r in rows),
              'actual_http_attempts': sum(r['audit']['actual_http_attempts'] for r in rows), 'items': rows}
    (args.out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k != 'items'}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
