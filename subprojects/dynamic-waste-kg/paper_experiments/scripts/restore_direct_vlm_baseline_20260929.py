"""Audit frozen 11-class whole-image responses offline; never call an API.

Keep all 10 source images, freeze the historical vocabulary, and report both
strict parsing and explicitly disclosed field-name compatibility. Remapping to
mineral10 is a scoring sensitivity, not a new 10-class VLM experiment.
"""
from collections import Counter
import base64
import csv
import hashlib
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.paper.attribute_pilot import match_boxes

ART = ROOT / 'artifacts'
SOURCE = ART / 'clear_semantic_probe10_v2_20260911/selection_manifest.json'
RUN = ART / 'direct_vlm10_diagnostic_1000'
OUT = ART / 'direct_vlm_baseline_restoration_20260929'
NAMES = ('concrete', 'brick', 'tile', 'wood', 'gypsum_board', 'foam',
         'metal', 'soft_plastic', 'hard_plastic', 'paperboard', 'glass')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def mapped(name):
    return 'mineral_aggregate' if name in ('concrete', 'brick') else name


def parse(raw, compatible=False):
    choice = raw['choices'][0]
    if choice['finish_reason'] != 'stop':
        raise ValueError('Incomplete response')
    text = choice['message']['content'].strip()
    if text.startswith('```json') and text.endswith('```'):
        text = text.split('\n', 1)[1][:-3].strip()
    data = json.loads(text)
    if set(data) != {'objects'} or not isinstance(data['objects'], list):
        raise ValueError('Top-level schema')
    changes = 0
    for obj in data['objects']:
        if compatible and set(obj) == {'label', 'bbox_2d'}:
            obj['class_name'] = obj.pop('label')
            obj['bbox'] = obj.pop('bbox_2d')
            changes += 1
        elif compatible and set(obj) == {'label', 'class_name', 'bbox'} and obj['label'] == obj['class_name']:
            obj.pop('label')
            changes += 1
        if set(obj) != {'class_name', 'bbox'} or obj['class_name'] not in (*NAMES, 'unknown'):
            raise ValueError('Object schema')
        box = obj['bbox']
        if not isinstance(box, list) or len(box) != 4 or any(type(v) is not int or not 0 <= v <= 1000 for v in box):
            raise ValueError('Coordinates')
        if not box[0] < box[2] or not box[1] < box[3]:
            raise ValueError('Box ordering')
    return data['objects'], changes


def score(objects, gt):
    pairs = match_boxes([x['bbox'] for x in gt], [[v/1000 for v in x['bbox']] for x in objects])
    correct = sum(gt[g]['class_name'] == objects[p]['class_name'] for g,p in pairs.items())
    merged = sum(mapped(gt[g]['class_name']) == mapped(objects[p]['class_name']) for g,p in pairs.items())
    return {'predictions':len(objects), 'matched':len(pairs), 'correct11':correct, 'correct10_remap':merged,
            'pairs':[{'gt_index':g, 'prediction_index':p, 'gt_class':gt[g]['class_name'],
                      'predicted_class':objects[p]['class_name']} for g,p in pairs.items()]}


def ratio(a, b):
    return {'numerator':a, 'denominator':b, 'value':a/b if b else None}


def aggregate(rows, mode, valid_only=False):
    selected = [r for r in rows if not valid_only or r[mode]['valid']]
    gt = sum(r['gt_count'] for r in selected)
    counts = {k:sum(r[mode][k] for r in selected) for k in ('predictions','matched','correct11','correct10_remap')}
    return {'images':len(selected), 'gt':gt, 'valid_responses':sum(r[mode]['valid'] for r in selected), **counts,
            'localization_recall':ratio(counts['matched'],gt),
            'correct_detection_recall11':ratio(counts['correct11'],gt),
            'output_precision11':ratio(counts['correct11'],counts['predictions']),
            'matched_class_accuracy11':ratio(counts['correct11'],counts['matched'])}


def main():
    manifest = read(SOURCE)
    frozen_names = ', '.join((*NAMES,'unknown'))+'.'
    prior = {r['id']:r for r in read(RUN/'compatible_summary.json')['rows']}
    rows = []
    for item in manifest['items']:
        rec_path = RUN/(item['id']+'.json'); rec = read(rec_path)
        assert sha(item['image_path']) == item['image_sha256'] == rec['image_sha256']
        assert sha(item['label_path']) == item['label_sha256'], item['id']
        assert rec['prompt'].endswith(frozen_names)
        payload = {'model':rec['model'],'temperature':0,'enable_thinking':False,'max_tokens':6000,
                   'messages':[{'role':'user','content':[{'type':'text','text':rec['prompt']},
                   {'type':'image_url','image_url':{'url':'data:image/jpeg;base64,'+base64.b64encode(Path(item['image_path']).read_bytes()).decode()}}]}]}
        assert hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest() == rec['request_sha256']
        gt=[]
        for line in Path(item['label_path']).read_text(encoding='utf-8').splitlines():
            values=list(map(float,line.split()))
            assert len(values)>=7 and len(values)%2==1
            gt.append({'class_name':NAMES[int(values[0])],
                       'bbox':[min(values[1::2]),min(values[2::2]),max(values[1::2]),max(values[2::2])]})
        row={'id':item['id'],'image':item['image_path'], 'image_sha256':item['image_sha256'],
             'label_sha256':item['label_sha256'],'response_sha256':sha(rec_path),
             'source':'CODD' if Path(item['image_path']).name.startswith('codd_') else 'InstSeg',
             'gt_count':len(gt), 'model':rec['model'], 'seconds':rec['seconds'],
             'tokens':rec.get('raw',{}).get('usage',{}), 'strict_original_state':rec['state']}
        for mode in ('strict','compatible'):
            try:
                objects,changes=parse(rec['raw'], mode=='compatible')
                row[mode]={'valid':True,'field_changes':changes,**score(objects,gt)}
            except (ValueError,KeyError,TypeError) as exc:
                row[mode]={'valid':False,'error_type':type(exc).__name__,**score([],gt)}
        assert row['strict']['valid'] == (rec['state']=='completed')
        historical=prior[item['id']]
        assert row['compatible']['valid'] == (historical['state']=='completed')
        if row['compatible']['valid']:
            assert len(gt)==historical['gt']
            for key,old in [('predictions','pred'),('matched','geometric_matches_iou50'),('correct11','correct_class_among_matches')]:
                assert row['compatible'][key]==historical[old], (item['id'],key)
        rows.append(row)
    hist_path=ART/'semantic10_target_audit/summary.json'
    hist=read(hist_path)
    assert {r['id'] for r in hist}=={r['id'] for r in rows}
    assert all(r['gt_count']==next(x['gt_count'] for x in rows if x['id']==r['id']) for r in hist)
    known_tokens=[r['tokens']['total_tokens'] for r in rows if 'total_tokens' in r['tokens']]
    result={'scope':'offline restoration; historical 11-class, GT-balanced development images, no new API calls',
            'selection':manifest['sampling'],'source_counts':dict(Counter(r['source'] for r in rows)),
            'verified_image_label_request_hashes':len(rows),'frozen_classes11':NAMES,
            'strict_all10':aggregate(rows,'strict'), 'compatible_all10':aggregate(rows,'compatible'),
            'compatible_valid_only':aggregate(rows,'compatible',True),
            'historical_yolo11_summary':{k:sum(r[k] for r in hist) for k in ('gt_count','prediction_count','box_matches_iou50','box_matches_correct_class')},
            'historical_yolo_provenance':{'file':str(hist_path),'sha256':sha(hist_path),'weights_sha256':manifest['weights_sha256'],
                'inference':manifest['inference'],'raw_full_predictions_available_here':False,
                'note':'archived summary verified for image IDs and GT counts; not new model-C inference; no 10-class remap claimed'},
            'cost_all10':{'usage_records':len(known_tokens),'total_tokens':sum(known_tokens),
                'seconds_sum':sum(r['seconds'] for r in rows),'seconds_mean':statistics.mean(r['seconds'] for r in rows),
                'seconds_median':statistics.median(r['seconds'] for r in rows)},
            'rows':rows}
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    with (OUT/'per_image.csv').open('w',newline='',encoding='utf-8-sig') as handle:
        writer=csv.writer(handle); writer.writerow(['id','source','gt','strict_valid','compatible_valid','predictions','matched','correct11','correct10_remap'])
        for r in rows: writer.writerow([r['id'],r['source'],r['gt_count'],r['strict']['valid'],r['compatible']['valid'],*[r['compatible'][k] for k in ('predictions','matched','correct11','correct10_remap')]])
    print(json.dumps({k:v for k,v in result.items() if k!='rows'},ensure_ascii=False,indent=2))


if __name__=='__main__': main()
