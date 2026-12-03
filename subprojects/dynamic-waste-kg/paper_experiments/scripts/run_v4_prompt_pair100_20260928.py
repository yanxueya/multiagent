"""Frozen 100-candidate V2/V3 experiment. No API without --allow-api.

Selection is blind to GT and VLM outcomes. Response cache is keyed by the
complete request and endpoint, including failures. No automatic retries.
"""
from __future__ import annotations

import argparse
import base64
import csv
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics
import sys
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.llm.attribute_reviewer import pilot_config, normalize_transport_content
from wastekg.llm.semantic_confirmation_v4 import validate_response_v4, confirms

SOURCE = ROOT / 'artifacts/v3_eligibility_validation_sample_20260928/manifest.json'
KEY = SOURCE.with_name('evaluation_key.json')
BUNDLE = ROOT / 'paper_experiments/protocols/mineral10_semantic_confirmation_v4_review/prompt_bundle.json'
OUT = ROOT / 'artifacts/v4_prompt_pair100_20260928'
SEED = 'v4-pair100-from-frozen700-20260928'
QUOTAS = {'0.30-0.40': 15, '0.40-0.50': 15, '0.50-0.60': 14,
          '0.60-0.70': 14, '0.70-0.80': 14, '0.80-0.85': 14, '0.85-0.90': 14}


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(path)


def prepare():
    destination = OUT / 'manifest.json'
    if destination.exists():
        data = load(destination)
        if data['source_sha256'] != sha(SOURCE) or data['bundle_sha256'] != sha(BUNDLE):
            raise ValueError('Frozen inputs changed')
        print('Reusing frozen manifest', flush=True)
        return data
    source, bundle = load(SOURCE), load(BUNDLE)
    used_images, chosen = set(), []
    for band, count in QUOTAS.items():
        pool = sorted((r for r in source['items'] if r['confidence_band'] == band),
                      key=lambda r: digest([SEED, r['id'], r['image'], r['candidate']]))
        selected = []
        for row in pool:
            if row['image'] not in used_images:
                selected.append(row)
                used_images.add(row['image'])
            if len(selected) == count:
                break
        if len(selected) != count:
            raise ValueError('Insufficient globally distinct images: ' + band)
        chosen.extend(selected)
    assert len(chosen) == 100 and len(used_images) == 100
    data = {'status': 'user_approved_20260928_pair100_development_validation',
            'protocol_id': bundle['protocol_id'], 'source': str(SOURCE),
            'source_sha256': sha(SOURCE), 'bundle_sha256': sha(BUNDLE),
            'seed': SEED, 'quotas': QUOTAS, 'selection_uses_gt_or_vlm': False,
            'selection': 'Hash order within confidence bands, globally distinct images; no correctness filtering',
            'eligibility_E': source['eligibility_E'], 'size_and_border': source['size_and_border'],
            'note': 'E is observable duplicate suppression, not proof of correct localization.',
            'bundle': bundle, 'items': chosen}
    save(destination, data)
    print(json.dumps({'candidates': len(chosen), 'images': len(used_images),
                      'quotas': QUOTAS, 'sources': dict(Counter(r['source_group'] for r in chosen))}), flush=True)
    return data


def payload_for(data, item, variant):
    b = data['bundle']
    content = [{'type': 'text', 'text': b['variants'][variant]['user']}]
    for path in item['paths']:
        encoded = base64.b64encode(Path(path).read_bytes()).decode()
        content.append({'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + encoded}})
    return {'model': b['model_id_from_local_records'], **b['generation'],
            'messages': [{'role': 'system', 'content': b['system']},
                         {'role': 'user', 'content': content}]}


def strict_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError('Duplicate response JSON key')
        value[key] = item
    return value


def run_one(data, item, variant, config):
    payload = payload_for(data, item, variant)
    request_sha = digest({'endpoint': config.base_url, 'payload': payload})
    path = OUT / 'responses' / variant / (item['id'] + '.json')
    if path.exists():
        record = load(path)
        if record['request_sha256'] != request_sha:
            raise ValueError('Cache request mismatch')
        return item['id'], variant, record['state'], True
    inflight = path.with_suffix('.inflight')
    inflight.parent.mkdir(parents=True, exist_ok=True)
    # A previous interrupted request might have incurred cost. Never resend silently.
    with inflight.open('x', encoding='utf-8') as handle:
        handle.write(request_sha)
    record = {'id': item['id'], 'variant': variant, 'request_sha256': request_sha,
              'model': payload['model'], 'endpoint': config.base_url,
              'started_utc': datetime.now(timezone.utc).isoformat(), 'http_attempts': 1,
              'prompt_sha256': data['bundle']['variants'][variant]['prompt_sha256'],
              'image_hashes': item['hashes']}
    started = time.perf_counter()
    try:
        req = urllib.request.Request(config.base_url.rstrip('/') + '/chat/completions',
              data=json.dumps(payload).encode(), headers={'Authorization': 'Bearer ' + config.api_key,
                                                         'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=config.timeout) as response:
            raw = json.loads(response.read())
        record['raw'] = raw
        if raw['choices'][0].get('finish_reason') != 'stop':
            raise ValueError('Incomplete response')
        text, _ = normalize_transport_content(raw['choices'][0]['message']['content'])
        text = text.strip()
        if text.startswith('```json') and text.endswith('```'):
            text = text.split('\n', 1)[1][:-3].strip()
        record['result'] = validate_response_v4(json.loads(text, object_pairs_hook=strict_object))
        record['state'] = 'completed'
    except Exception as exc:
        record.update(state='failed', error_type=type(exc).__name__)
        if isinstance(exc, urllib.error.HTTPError):
            record['http_status'] = exc.code
    record['seconds'] = time.perf_counter() - started
    save(path, record)
    inflight.unlink()
    return item['id'], variant, record['state'], False


def run(data, limit, workers):
    for row in data['items']:
        if len(row['paths']) != 2 or [sha(p) for p in row['paths']] != row['hashes']:
            raise ValueError('Image changed: ' + row['id'])
    config = pilot_config('qwen')
    if config.model != data['bundle']['model_id_from_local_records']:
        raise ValueError('Model mismatch')
    # Interleave variants and spread sample order across confidence bands.
    ordered = sorted(data['items'], key=lambda r: digest([SEED, 'execution', r['id']]))
    variants = list(data['bundle']['variants'])
    jobs = [(row, v) for index, row in enumerate(ordered)
            for v in (variants if index % 2 == 0 else variants[::-1])]
    if limit:
        jobs = jobs[:limit]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(run_one, data, row, v, config) for row, v in jobs]
        for i, future in enumerate(as_completed(futures), 1):
            identifier, variant, state, reused = future.result()
            print(f'{i}/{len(jobs)} {identifier} {variant} {state} cache={reused}', flush=True)


def fraction(a, b):
    return {'numerator': a, 'denominator': b, 'value': a / b if b else None}


def metrics(rows):
    tp = sum(r['correct'] and r['accept'] for r in rows)
    fp = sum(not r['correct'] and r['accept'] for r in rows)
    fn = sum(r['correct'] and not r['accept'] for r in rows)
    tn = sum(not r['correct'] and not r['accept'] for r in rows)
    ranked = sorted(rows, key=lambda r: (-r['confidence'], r['id']))[:tp + fp]
    return {'n': len(rows), 'correct_confirmed': tp, 'wrong_confirmed': fp,
            'correct_not_confirmed': fn, 'wrong_not_confirmed': tn,
            'yolo_baseline': fraction(tp + fn, len(rows)),
            'confirmation_precision': fraction(tp, tp + fp),
            'correct_retention': fraction(tp, tp + fn), 'error_interception': fraction(tn, tn + fp),
            'coverage': fraction(tp + fp, len(rows)),
            'same_count_yolo_precision': fraction(sum(r['correct'] for r in ranked), len(ranked))}


def show(frac):
    return (f"{frac['numerator']}/{frac['denominator']} ({100*frac['value']:.2f}%)"
            if frac['value'] is not None else f"{frac['numerator']}/{frac['denominator']} (NA)")


def summarize(data):
    # Ground truth is first loaded here, after selection/inference, never into payloads.
    key = {r['id']: r for r in load(KEY)['items']}
    rows, summaries = [], {}
    for variant in data['bundle']['variants']:
        subset, times, usages = [], [], []
        states = Counter()
        for item in data['items']:
            path = OUT / 'responses' / variant / (item['id'] + '.json')
            rec = load(path) if path.exists() else {'state': 'missing'}
            states[rec['state']] += 1
            if 'seconds' in rec:
                times.append(rec['seconds'])
            usage = rec.get('raw', {}).get('usage')
            if usage is not None:
                usages.append(usage)
            row = {'id': item['id'], 'image': item['image'], 'variant': variant,
                   'confidence': item['confidence'], 'band': item['confidence_band'],
                   'yolo_class': item['yolo_class'], 'localized': key[item['id']]['localized_iou50'],
                   'correct': key[item['id']]['yolo_class_correct'], 'state': rec['state'],
                   'accept': rec['state'] == 'completed' and confirms(item['yolo_class'], rec.get('result')),
                   'response': rec.get('result')}
            subset.append(row)
        summaries[variant] = {'states': dict(states),
            'all_candidates': metrics(subset),
            'localized_only': metrics([r for r in subset if r['localized']]),
            'review_interval_040_080_all': metrics([r for r in subset if .4 <= r['confidence'] < .8]),
            'review_interval_040_080_localized': metrics([r for r in subset if .4 <= r['confidence'] < .8 and r['localized']]),
            'per_band': {b: metrics([r for r in subset if r['band'] == b]) for b in QUOTAS},
            'usage': {'responses_with_usage': len(usages),
                      **{k: sum(u.get(k, 0) for u in usages) for k in ('prompt_tokens', 'completion_tokens', 'total_tokens')}},
            'latency': {'n': len(times), 'median_s': statistics.median(times) if times else None,
                        'p95_s_nearest_rank': sorted(times)[max(0, __import__('math').ceil(.95*len(times))-1)] if times else None}}
        rows.extend(subset)
    paired = {}
    for variant in data['bundle']['variants']:
        paired[variant] = {r['id']: r for r in rows if r['variant'] == variant}
    v2, v3 = (paired[v] for v in data['bundle']['variants'])
    common_valid = [i for i in v2 if v2[i]['state'] == v3[i]['state'] == 'completed']
    common_valid_comparison = {
        variant: metrics([lookup[i] for i in common_valid])
        for variant,lookup in paired.items()}
    disagreements = [{'id': i, 'correct': v2[i]['correct'], 'localized': v2[i]['localized'],
                      'v2_accept': v2[i]['accept'], 'v3_accept': v3[i]['accept']}
                     for i in v2 if v2[i]['accept'] != v3[i]['accept']]
    result = {'status': 'complete' if all('missing' not in s['states'] for s in summaries.values()) else 'partial',
              'evaluation_key_sha256': sha(KEY), 'manifest_sha256': sha(OUT/'manifest.json'),
              'summaries': summaries, 'common_valid_only_diagnostic': common_valid_comparison,
              'paired_acceptance_disagreements': disagreements, 'rows': rows}
    save(OUT/'summary.json', result)
    with (OUT/'candidate_comparison.csv').open('w', encoding='utf-8-sig', newline='') as handle:
        fields = ['id', 'image', 'confidence', 'band', 'yolo_class', 'localized', 'correct',
                  'v2_state', 'v3_state', 'v2_top1', 'v3_top1', 'v2_accept', 'v3_accept',
                  'v2_evidence', 'v3_evidence']
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for identifier in v2:
            a,b = v2[identifier],v3[identifier]
            entry = {k:a[k] for k in fields[:7]}
            for prefix,row in [('v2',a),('v3',b)]:
                evidence=row['response'] or {}
                entry.update({prefix+'_state':row['state'],prefix+'_top1':evidence.get('top_1_class'),
                              prefix+'_accept':row['accept'],
                              prefix+'_evidence':json.dumps(evidence.get('evidence_for_top_1'),ensure_ascii=False)})
            writer.writerow(entry)
    lines = ['# 最终三字段提示词 V2/V3 配对复核（validation开发实验）', '',
             f"完成状态：{result['status']}。100项、100幅不同图像；两版各一次首次请求，无自动重试。", '',
             '抽样：冻结700项中按置信度分层及SHA-256确定性排序，0.30–0.40和0.40–0.50各15项，其余五层各14项。全局图像不重复；未用GT或VLM输出筛选。', '',
             '入口E仅为置信度降序的类别无关预测mask NMS（IoU=0.50）；本样本没有尺寸筛选，E不是定位正确保证。原始GT和固定的一对一mask IoU≥0.50匹配仅用于离线评价。', '',
             '全部候选的“正确”指定位有效且YOLO类别正确；定位有效子集衡量条件语义表现。结果是该分层开发样本的未加权比例，不是整个val/test总体估计。', '',
             '为配对研究，这100项均调用两版VLM；实际生产仍按阈值选择性调用。0.30–0.40和0.80–0.90的研究调用不意味着修改了生产复核区间。', '']
    for scope, title in [('all_candidates','全部100候选'), ('localized_only','离线定位有效子集'),
                         ('review_interval_040_080_all','固定复核区间0.40≤C<0.80：全部候选'),
                         ('review_interval_040_080_localized','固定复核区间：定位有效子集')]:
        lines += ['## '+title, '', '|版本|YOLO原始正确|确认精度|正确保留率|错误拦截率|确认覆盖率|同输出数量YOLO|', '|---|---|---|---|---|---|---|']
        for variant,s in summaries.items():
            m=s[scope]
            lines.append('|'+variant+'|'+'|'.join(show(m[k]) for k in ['yolo_baseline','confirmation_precision','correct_retention','error_interception','coverage','same_count_yolo_precision'])+'|')
        lines += ['', '四格计数（正确确认／错误确认／正确未确认／错误未确认）：']
        for variant,s in summaries.items():
            m=s[scope]
            lines.append('- '+variant+': '+' / '.join(str(m[k]) for k in ['correct_confirmed','wrong_confirmed','correct_not_confirmed','wrong_not_confirmed']))
        lines.append('')
    lines += ['## 分层结果（全候选）', '', '|置信度区间|版本|样本数|YOLO原始正确|确认精度|覆盖率|', '|---|---|---|---|---|---|']
    for band in QUOTAS:
        for variant,s in summaries.items():
            m=s['per_band'][band]
            lines.append(f"|{band}|{variant}|{m['n']}|{show(m['yolo_baseline'])}|{show(m['confirmation_precision'])}|{show(m['coverage'])}|")
    lines += ['', '## 调用开销', '', '|版本|状态|输入tokens|输出tokens|总tokens|有usage请求数|延迟中位数/s|P95/s|', '|---|---|---|---|---|---|---|---|']
    for variant,s in summaries.items():
        u,t=s['usage'],s['latency']
        lines.append(f"|{variant}|{s['states']}|{u['prompt_tokens']}|{u['completion_tokens']}|{u['total_tokens']}|{u['responses_with_usage']}|{t['median_s']}|{t['p95_s_nearest_rank']}|")
    lines += ['', '延迟是客户端每请求耗时（并发3），不是整条YOLO流水线单图耗时；usage未返回的请求不能当作零token成本。', '',
              '## 两版均成功的配对敏感性核查', '',
              f'两版都合法返回的候选数：{len(common_valid)}。下表仅用于排查传输/格式失败对版本差异的影响，不能替代包含失败的主结果。', '',
              '|版本|确认精度|覆盖率|', '|---|---|---|']
    for variant,m in common_valid_comparison.items():
        lines.append(f"|{variant}|{show(m['confirmation_precision'])}|{show(m['coverage'])}|")
    lines += ['',
              '## 指标分子分母与解释', '',
              '- 确认精度：正确确认 / 全部确认。',
              '- 正确保留率：正确确认 / 原本YOLO正确候选。',
              '- 错误拦截率：错误未确认 / 原本YOLO错误候选。',
              '- 确认覆盖率：全部确认 / 该表的全部候选。',
              '- 同输出数量YOLO：在相同表内按YOLO置信度选取与VLM确认数量相同的候选，统计正确率。',
              '- unknown、格式失败与传输失败均不确认，不从主分析分母中剔除。缺失代表未完成，不应作为最终实验失败。',
              '- 不自动改类，因此不能增加原本正确候选总数；检验收益在于少放行错误并保留更多正确结果，且须比较覆盖率。',
              '- 本轮冻结0.02/0.40/0.80仅用于分组对照；没有用100项重新宣称最优阈值。', '',
              '本轮仅开发比较，不从结果反向挑选样本、不预设V3优于V2，也不把条件语义精度写成全图分割提升。']
    (OUT/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps({'status':result['status'],'summaries':summaries,'disagreements':len(disagreements)},ensure_ascii=False),flush=True)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('mode', choices=['prepare','run','summarize'])
    p.add_argument('--allow-api', action='store_true')
    p.add_argument('--limit', type=int, default=0)
    p.add_argument('--workers', type=int, default=3, choices=[1,2,3])
    a=p.parse_args()
    data=prepare()
    if a.mode=='run':
        if not a.allow_api:
            p.error('--allow-api required')
        run(data,a.limit,a.workers)
    if a.mode=='summarize':
        summarize(data)


if __name__=='__main__':
    main()
