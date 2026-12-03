"""Inspect and materialize an independent, traceable segmentation release."""
from __future__ import annotations

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import math
import re
import shutil

import numpy as np
from PIL import Image

from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES
from wastekg.data.audit import (
    IMAGE_EXTENSIONS, SPLITS, _audit_label_file, _read_data_yaml,
    _resolve_split_dir, _sha256,
)
from wastekg.data.grouping import _write_data_yaml


def original_group(name: str) -> str:
    stem = name.split('.rf.', 1)[0]
    stem = re.sub(r'_(jpg|jpeg|png)$', '', stem, flags=re.I)
    return stem.lower()


def inspect_dataset(root: Path, *, exclude_prefix: str = '') -> dict:
    root = root.resolve()
    config = _read_data_yaml(root / 'data.yaml')
    classes = config['class_names']
    jobs, excluded, orphans = [], [], []
    for split in SPLITS:
        if split not in config['split_paths']:
            continue
        images = _resolve_split_dir(root, config['split_paths'][split])
        if not images.is_dir():
            raise ValueError(f'Split is not an image directory: {images}')
        labels = images.parent / 'labels'
        if not labels.is_dir():
            labels = root / 'labels' / split
        paths = sorted(p for p in images.iterdir() if p.suffix.lower() in IMAGE_EXTENSIONS)
        stems = {p.stem for p in paths}
        orphans.extend(str(p) for p in labels.glob('*.txt') if p.stem not in stems)
        for image in paths:
            if exclude_prefix and image.name.lower().startswith(exclude_prefix.lower()):
                excluded.append({'split': split, 'image': str(image), 'reason':'excluded_source_prefix'})
            else:
                jobs.append((image, labels / (image.stem + '.txt'), split))

    def inspect(job):
        image, label, split = job
        record = {'image':str(image), 'label':str(label), 'split':split,
                  'group':original_group(image.name), 'issues':{}}
        try:
            record['image_sha256'] = _sha256(image)
            record['bytes'] = image.stat().st_size
            with Image.open(image) as im:
                im.load()
                rgb = im.convert('RGB')
                record['width'], record['height'] = rgb.size
                record['orientation'] = int(im.getexif().get(274, 1))
                record['pixel_sha256'] = hashlib.sha256(str(rgb.size).encode()+rgb.tobytes()).hexdigest()
                gray = np.asarray(rgb.convert('L').resize((9, 8)), dtype=np.int16)
                record['dhash'] = ''.join('1' if b else '0' for b in (gray[:,1:] > gray[:,:-1]).flat)
                thumb = np.asarray(rgb.resize((16,16)), dtype=np.uint8)
                record['thumbnail'] = thumb.flatten().tolist()
            if record['orientation'] != 1:
                record['issues']['exif_orientation_requires_review'] = 1
        except (OSError, ValueError) as exc:
            record['issues']['unreadable_image'] = type(exc).__name__
        if not label.is_file():
            record['issues']['missing_label'] = 1
            return record
        record['label_sha256'] = _sha256(label)
        audit = _audit_label_file(label, len(classes))
        record['issues'].update({k:v for k,v in audit['issues'].items() if v})
        record['empty_label'] = audit['empty']
        record['instance_counts'] = dict(Counter(classes[i] for i in audit['class_ids']))
        record['raw_instances'] = audit['raw_valid_instances']
        annotations = []
        for row in label.read_text(encoding='utf-8-sig').splitlines():
            if row.strip():
                try:
                    values = [float(x) for x in row.split()[1:]]
                    if not all(math.isfinite(x) for x in values):
                        record['issues']['nonfinite_coordinates'] = 1
                    annotations.append(' '.join(row.split()))
                except ValueError:
                    pass
        record['annotation_signature'] = hashlib.sha256('\n'.join(sorted(annotations)).encode()).hexdigest()
        return record

    with ThreadPoolExecutor(max_workers=2) as executor:
        records = list(executor.map(inspect, jobs))
    exact = defaultdict(list)
    groups = defaultdict(list)
    for i, rec in enumerate(records):
        if rec.get('pixel_sha256'):
            exact[rec['pixel_sha256']].append(i)
        groups[rec['group']].append(i)
    duplicate_groups = [v for v in exact.values() if len(v)>1]
    group_cross_split = [v for v in groups.values() if len({records[i]['split'] for i in v})>1]
    # Four 16-bit buckets capture every dHash pair at Hamming distance <=3.
    buckets = defaultdict(list)
    pairs = set()
    for i, rec in enumerate(records):
        h = rec.get('dhash')
        if not h:
            continue
        for part in range(4):
            key = (part, h[part*16:(part+1)*16])
            for j in buckets[key]:
                if records[j]['split'] != rec['split']:
                    pairs.add((j, i))
            buckets[key].append(i)
    near = []
    for i,j in sorted(pairs):
        a,b=records[i],records[j]
        if a['pixel_sha256']==b['pixel_sha256']:
            continue
        distance=(int(a['dhash'],2)^int(b['dhash'],2)).bit_count()
        if distance>3 or abs(a['width']/a['height']-b['width']/b['height'])>.02:
            continue
        mae=float(np.abs(np.array(a['thumbnail'],dtype=np.int16)-np.array(b['thumbnail'],dtype=np.int16)).mean()/255)
        if mae <= .04:
            near.append({'a':i,'b':j,'dhash_distance':distance,'thumbnail_mae':round(mae,5)})
    for record in records:
        record.pop('thumbnail', None)
    return {'source_root':str(root),'class_names':classes,'excluded':excluded,
            'records':records,'orphan_labels':orphans,'exact_duplicate_groups':duplicate_groups,
            'filename_group_cross_split':group_cross_split,'near_cross_split_candidates':near}


def select_public_records(audit: dict) -> tuple[list[dict], list[dict]]:
    """Preserve historical evaluation priority; never move evaluation images into train."""
    records=audit['records']
    reasons={}
    # Ambiguous or malformed samples are kept in the source but excluded as a whole.
    tolerated={'duplicate_annotation_lines','ultralytics_duplicate_box_labels'}
    for i,rec in enumerate(records):
        if set(rec['issues'])-tolerated:
            reasons[i]='annotation_or_image_requires_review'
    priority={'test':0,'val':1,'train':2}
    for group in audit['exact_duplicate_groups']:
        if len({records[i]['annotation_signature'] for i in group})>1:
            for i in group:
                reasons[i]='identical_pixels_with_different_labels'
        else:
            available=sorted((i for i in group if i not in reasons),key=lambda i:(priority[records[i]['split']],records[i]['image']))
            for i in available[1:]:
                reasons[i]='exact_duplicate'
    # Conservative exclusion, rather than moving any validation/test image to training.
    for group in audit['filename_group_cross_split']:
        available=[i for i in group if i not in reasons]
        if not available:
            continue
        selected=min(priority[records[i]['split']] for i in available)
        for i in available:
            if priority[records[i]['split']]>selected:
                reasons[i]='filename_group_cross_split'
    # Coarse visual hashes can be dominated by a fixed background. These are
    # review candidates, not sufficient evidence to discard or regroup objects.
    kept=[r for i,r in enumerate(records) if i not in reasons]
    excluded=[{'image':records[i]['image'],'label':records[i]['label'],'split':records[i]['split'],'reason':reason} for i,reason in sorted(reasons.items())]
    return kept,excluded


def materialize_public_release(audit: dict, output: Path) -> dict:
    output=output.resolve()
    if output.exists():
        raise ValueError(f'Refusing to overwrite dataset version: {output}')
    if audit['class_names'] != list(KNOWN_VISUAL_CLASSES):
        raise ValueError('Source taxonomy differs from canonical 11-class schema')
    kept,excluded=select_public_records(audit)
    if not kept or set(r['split'] for r in kept)!=set(SPLITS):
        raise ValueError('Release must contain train, val and test')
    required=sum(r['bytes'] for r in kept)*1.1
    output.parent.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(output.parent).free < required:
        raise ValueError('Insufficient free space for independent copies')
    stats={split:{'images':0,'instances':0,'class_instances':Counter(),'class_images':Counter(),'sources':Counter()} for split in SPLITS}
    manifest=[]
    for record in kept:
        src=Path(record['image']); label=Path(record['label']); split=record['split']
        if _sha256(src)!=record['image_sha256'] or _sha256(label)!=record['label_sha256']:
            raise ValueError(f'Source changed after inspection: {src}')
        dest=output/'images'/split/src.name
        dest_label=output/'labels'/split/(src.stem+'.txt')
        dest.parent.mkdir(parents=True,exist_ok=True);dest_label.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(src,dest)
        # Byte-for-byte independent copy. Ultralytics-equivalent counts are reported separately.
        shutil.copy2(label,dest_label)
        if _sha256(dest)!=record['image_sha256'] or _sha256(dest_label)!=record['label_sha256']:
            raise IOError(f'Copy integrity failure: {dest}')
        source=src.name.split('_',1)[0]
        summary=stats[split]
        summary['images']+=1
        summary['instances']+=sum(record['instance_counts'].values())
        summary['class_instances'].update(record['instance_counts'])
        summary['class_images'].update(record['instance_counts'].keys())
        summary['sources'][source]+=1
        manifest.append({**record,'source_image':record['image'],'source_label':record['label'],
                         'image':dest.relative_to(output).as_posix(),'label':dest_label.relative_to(output).as_posix()})
    _write_data_yaml(output,KNOWN_VISUAL_CLASSES)
    result={'source_root':audit['source_root'],'output_root':str(output),'class_names':list(KNOWN_VISUAL_CLASSES),
            'materialization':'independent_copy','split_policy':'preserve original split; test > val > train for leakage exclusion',
            'stats':stats,'excluded':audit['excluded']+excluded,'records':manifest,
            'near_duplicate_policy':'review_only; fixed-background false positives observed',
            'limitations':['Automatic checks do not establish semantic mask accuracy or independent capture sessions.',
                          'Near-duplicate screening uses dHash <=3, thumbnail MAE <=0.04 and aspect ratio difference <=0.02.']}
    (output/'manifest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return result


def materialize_lab_pool(audit: dict, output: Path) -> dict:
    """Normalize IDs without presenting augmented source splits as independent evaluation."""
    output=output.resolve()
    if output.exists():
        raise ValueError(f'Refusing to overwrite candidate pool: {output}')
    classes=audit['class_names']
    if set(classes)-set(KNOWN_VISUAL_CLASSES):
        raise ValueError('Unsupported laboratory class')
    if any(r['issues'] for r in audit['records']):
        raise ValueError('Resolve laboratory image/annotation issues before import')
    mapping={i:KNOWN_VISUAL_CLASSES.index(name) for i,name in enumerate(classes)}
    records=[]
    for rec in audit['records']:
        src=Path(rec['image']); label=Path(rec['label'])
        if _sha256(src)!=rec['image_sha256'] or _sha256(label)!=rec['label_sha256']:
            raise ValueError(f'Source changed: {src}')
        name=f"{rec['split']}__{src.name}"
        dest=output/'images'/name
        dest_label=output/'labels'/(Path(name).stem+'.txt')
        dest.parent.mkdir(parents=True,exist_ok=True);dest_label.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(src,dest)
        lines=[]
        for row in label.read_text(encoding='utf-8-sig').splitlines():
            if row.strip():
                tokens=row.split();tokens[0]=str(mapping[int(tokens[0])]);lines.append(' '.join(tokens))
        dest_label.write_text('\n'.join(lines)+ ('\n' if lines else ''),encoding='utf-8')
        if _sha256(dest)!=rec['image_sha256']:
            raise IOError('Laboratory copy integrity failure')
        counts=_audit_label_file(dest_label,len(KNOWN_VISUAL_CLASSES))
        if any(counts['issues'].values()):
            raise ValueError(f'Remapped label failed validation: {dest_label}')
        records.append({**rec,'original_split':rec['split'],'split':'unassigned',
                        'source_image':str(src),'source_label':str(label),
                        'image':dest.relative_to(output).as_posix(),'label':dest_label.relative_to(output).as_posix(),
                        'label_sha256':_sha256(dest_label)})
    result={'status':'candidate_pool_not_training_release','class_names':list(KNOWN_VISUAL_CLASSES),
            'source_class_names':classes,'class_id_map':mapping,'records':records,
            'group_count':len({r['group'] for r in records}),
            'source_filename_groups_cross_split':len(audit['filename_group_cross_split']),
            'source_near_duplicate_cross_split_pairs':len(audit['near_cross_split_candidates'])}
    (output/'manifest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    schema='nc: 11\nnames:\n'+'\n'.join(f'  {i}: {name}' for i,name in enumerate(KNOWN_VISUAL_CLASSES))+'\n'
    (output/'class_schema.yaml').write_text(schema,encoding='utf-8')
    (output/'README.md').write_text(
        '# 实验室适配候选池（尚未划分）\n\n239 张图已复制到本机，并按类别名称重映射为项目 11 类编号。原始数据实际只有 10 类，未添加石膏板实例。\n\n'
        '原始 train/valid 中有同一原始编号的多个导出版本跨集，因此不沿用原划分。本目录没有可训练 data.yaml。'
        'manifest.json 保存原图路径、原始划分、57 个文件名编号及哈希。编号不是已核实的独立拍摄会话。\n\n'
        '19 个原始编号跨原划分，37 对跨集近重复候选。导出版本可能已做离线增强；不能把所有图片当独立采集样本。'
        '下一步应补充未增强原图、物体/会话分组，核对与 E4 的关系，再确定适配训练和独立评估集合。\n',encoding='utf-8')
    return result
