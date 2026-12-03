"""Evaluate finished C-KD-60 against frozen C-60. Does not train or tune lambda."""
from pathlib import Path
import csv
import hashlib
import json
import shutil
import sys
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
prepare_ultralytics_runtime(ROOT)
from ultralytics import YOLO
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES
from wastekg.yolo.evaluation import build_segmentation_evaluation_summary, write_evaluation_artifacts


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def rows(path):
    return list(csv.DictReader(path.open(encoding='utf-8-sig')))


def main():
    out = ROOT / 'artifacts/replay_kd60_evaluation_20260908'
    out.mkdir(exist_ok=False)
    run = ROOT / 'outputs/yolo_runs/replay_kd_20260908_v1/c_kd_e60_seed0_lambda0.25'
    control = ROOT / 'artifacts/replay_bc60_evaluation_20260908/c'
    history, diagnostics = rows(run / 'results.csv'), rows(run / 'kd_diagnostics.csv')
    assert len(history) == len(diagnostics) == 60 and int(history[-1]['epoch']) == 60
    assert all(int(r['batches']) == 251 and int(r['public_image_exposures']) == 501 for r in diagnostics)
    a = yaml.safe_load((run / 'args.yaml').read_text(encoding='utf-8'))
    b = yaml.safe_load((control / 'frozen/args.yaml').read_text(encoding='utf-8'))
    differences = {k: [a.get(k), b.get(k)] for k in set(a) | set(b) if k not in ('name', 'save_dir') and a.get(k) != b.get(k)}
    assert not differences, differences
    frozen = out / 'frozen'; frozen.mkdir()
    for name in ('args.yaml', 'results.csv', 'kd_diagnostics.csv'):
        shutil.copy2(run / name, frozen / name)
    shutil.copy2(run / 'weights/last.pt', frozen / 'last.pt')
    protocol = ROOT / 'datasets/waste11_replay_kd_20260908_v1/c_kd_e60_seed0_lambda0.25_protocol.json'
    shutil.copy2(protocol, frozen / 'training_protocol.json')
    audit = dict(epochs=60, seconds=float(history[-1]['time']), weights_sha256=sha(frozen / 'last.pt'),
                 kd_last=diagnostics[-1], kd_mean=sum(float(r['kd_raw_batch_mean']) for r in diagnostics)/60,
                 last_weighted_kd_to_supervised=float(diagnostics[-1]['kd_weighted_batch_mean'])/float(diagnostics[-1]['supervised_batch_mean']),
                 control_same_saved_parameters=True, primary_checkpoint='predeclared last.pt at epoch 60',
                 lambda_kd=.25, temperature=2, training_protocol_sha256=sha(protocol))
    dump(out / 'audit.json', audit)
    combined, class_rows = [], []
    for domain, folder, count in [('public', 'waste11_public_nocdw_20260904_v1', 831), ('lab', 'waste11_lab_20260904', 36)]:
        dest = out / (domain + '_test')
        weights = frozen / 'last.pt'
        data = ROOT / 'datasets' / folder / 'data.yaml'
        print('START KD '+domain, flush=True)
        m = YOLO(str(weights)).val(data=str(data), split='test', imgsz=640, batch=4, device=0,
                                  workers=2, plots=True, project=str(dest), name='ultralytics', exist_ok=False)
        s = build_segmentation_evaluation_summary(class_names=KNOWN_VISUAL_CLASSES, box_metric=m.box, mask_metric=m.seg,
            class_instance_counts=m.nt_per_class, speed_ms=m.speed, split='test', image_count=count)
        write_evaluation_artifacts(s, dest, metadata=dict(weights_sha256=sha(weights), data_yaml=str(data), imgsz=640, batch=4,
                                                         checkpoint_rule=audit['primary_checkpoint']))
        base = read(control / (domain + '_test/overall_metrics.json'))
        combined.append(dict(domain=domain, control=base['overall'], kd=s['overall'],
                             delta_pp={f'{kind}_{key}':100*(s['overall'][kind][key]-base['overall'][kind][key])
                                       for kind in ('box', 'mask') for key in ('precision','recall','map50','map50_95')}))
        base_classes = rows(control / (domain + '_test/per_class_metrics.csv'))
        for before, after in zip(base_classes, s['per_class']):
            assert int(before['class_id']) == after['class_id']
            class_rows.append(dict(domain=domain, class_name=after['class_name'], instances=after['instances'],
                mask_ap_control=before['mask_map50_95'], mask_ap_kd=after['mask_map50_95'],
                delta_mask_ap_pp=None if after['mask_map50_95'] is None else 100*(after['mask_map50_95']-float(before['mask_map50_95']))))
        dump(out / 'comparison.json', combined)
        print(json.dumps(combined[-1]), flush=True)
    with (out / 'per_class_changes.csv').open('w', newline='', encoding='utf-8-sig') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(class_rows[0])); writer.writeheader(); writer.writerows(class_rows)
    text = ['# C-KD-60 首轮结果：λ=0.25\n',
            '使用预先指定第60轮last.pt，与同预算C-60比较。没有根据测试改选best或修改λ；本轮只运行评价。\n',
            f'训练完整60轮，CSV记录{audit["seconds"]/60:.2f}分钟；每轮251个batch、501次公开图曝光。最终优化器调用1037次、AMP跳步6次，与C-60一致，推定实际更新1031次。保存的原生训练参数除运行名称外一致。\n',
            '## 分域总体结果\n', '|测试域|指标|C-60|C-KD-60|变化（百分点）|\n|---|---|---:|---:|---:|']
    for row in combined:
        for kind, metric, title in [('box','recall','框Recall'), ('mask','recall','掩膜Recall'), ('mask','map50_95','mask mAP50–95')]:
            text.append(f'|{row["domain"]}|{title}|{100*row["control"][kind][metric]:.2f}%|{100*row["kd"][kind][metric]:.2f}%|{row["delta_pp"][kind+"_"+metric]:+.2f}|')
    text += ['\n公开831图、实验室36图。Recall是原生含类别条件的宏平均，不等于固定conf的候选几何召回；实验室无石膏板，只有10类可评价。\n',
             '## 蒸馏是否实际发生\n',
             f'第60轮未加权KD均值{float(diagnostics[-1]["kd_raw_batch_mean"]):.6f}，乘λ后{float(diagnostics[-1]["kd_weighted_batch_mean"]):.6f}；监督损失均值{float(diagnostics[-1]["supervised_batch_mean"]):.6f}，两者数值比约{audit["last_weighted_kd_to_supervised"]*100:.4f}%。末轮参与蒸馏的前景anchor累计{diagnostics[-1]["foreground_anchor_exposures"]}个。\n',
             'KD并非恒零，教师约束被计算；但损失数值比不等于梯度贡献比，不能仅凭它断言约束无效或一定需要增大λ。\n',
             '## 逐类mask AP变化\n', '|域|类别|GT实例|C mask AP|KD mask AP|变化（百分点）|\n|---|---|---:|---:|---:|---:|']
    for row in class_rows:
        if row['delta_mask_ap_pp'] is not None:
            text.append(f'|{row["domain"]}|{row["class_name"]}|{row["instances"]}|{100*float(row["mask_ap_control"]):.2f}%|{100*row["mask_ap_kd"]:.2f}%|{row["delta_mask_ap_pp"]:+.2f}|')
    text += ['\n## 解释边界\n', '这是单种子首轮，不足以证明稳定改善。正确比较对象是新C-60，不是旧C；后续是否保留KD应同时考虑公开与实验室Recall/mask AP。不得仅从个别类别或某个test指标选出“有效”结论。若试其他λ或种子，使用预先约定的验证规则；测试已被查看，不作为超参数搜索集。\n',
             '原始证据：`artifacts/replay_kd60_evaluation_20260908/`，含冻结checkpoint、训练配置、审计、分域JSON、逐类变化CSV。原C对照：`artifacts/replay_bc60_evaluation_20260908/c/`。']
    (ROOT / 'paper_experiments/docs/replay_kd60_results_20260908_zh.md').write_text('\n'.join(text), encoding='utf-8')


if __name__ == '__main__':
    main()
